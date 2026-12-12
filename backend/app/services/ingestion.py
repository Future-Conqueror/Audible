"""Multi-source content ingestion: URLs, PDFs, YouTube transcripts, RSS feeds, tables, and deduplication."""

from collections import Counter
from datetime import datetime
import hashlib
import io
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup
import httpx
from sqlalchemy.orm import Session

from app.core.logging_config import logger
from app.core.security import sanitize_text
from app.db.models import EvidencePassage, SourceDocument

try:
    import feedparser
except Exception:
    feedparser = None

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None

try:
    from youtube_transcript_api import YouTubeTranscriptApi
except Exception:
    YouTubeTranscriptApi = None


STOPWORDS = {
    "the", "and", "for", "that", "with", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "what", "which", "when", "where", "who",
    "how", "why", "can", "could", "should", "would", "into", "about", "than",
    "then", "there", "their", "they", "them", "these", "those", "such", "more",
    "most", "some", "also", "been", "being", "over", "under", "between", "using",
}


def compute_content_hash(text: str) -> str:
    normalized = re.sub(r"\s+", " ", text.strip().lower())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()


def extract_keywords(text: str, top_k: int = 8) -> List[str]:
    words = re.findall(r"\b[a-zA-Z][a-zA-Z0-9\-]{2,}\b", text.lower())
    filtered = [w for w in words if w not in STOPWORDS]
    return [word for word, _ in Counter(filtered).most_common(top_k)]


def extract_youtube_id(url: str) -> Optional[str]:
    parsed = urlparse(url)
    if "youtu.be" in parsed.netloc:
        return parsed.path.lstrip("/").split("/")[0] or None
    if "youtube.com" in parsed.netloc:
        if parsed.path == "/watch":
            return parse_qs(parsed.query).get("v", [None])[0]
        parts = [p for p in parsed.path.split("/") if p]
        if len(parts) >= 2 and parts[0] in {"embed", "shorts", "live"}:
            return parts[1]
    return None


def evaluate_source_reliability(
    origin_url: str,
    raw_text: str,
    author: str,
    published_at: str,
    source_type: str,
) -> Tuple[float, Dict[str, Any]]:
    """Deterministic source credibility scoring (avoids unnecessary LLM calls)."""
    score = 0.55
    notes: Dict[str, Any] = {"checks": []}

    domain = urlparse(origin_url).netloc.lower() if origin_url else ""
    high_trust = (".edu", ".gov", "arxiv.org", "nature.com", "acm.org", "ieee.org", "nih.gov", "who.int")
    med_trust = ("github.com", "medium.com", "substack.com", "wikipedia.org", "huggingface.co")

    if any(t in domain for t in high_trust) or source_type in {"pdf", "research"}:
        score += 0.22
        notes["domain_tier"] = "academic_or_primary"
    elif any(t in domain for t in med_trust):
        score += 0.12
        notes["domain_tier"] = "technical_community"
    elif domain:
        score += 0.05
        notes["domain_tier"] = "general_web"
    else:
        notes["domain_tier"] = "user_provided"

    if author and author.lower() not in {"unknown", ""}:
        score += 0.05
        notes["has_author"] = True

    if published_at:
        year_match = re.search(r"(202[0-9]|201[89])", published_at)
        if year_match:
            yr = int(year_match.group(1))
            if yr >= datetime.now().year - 2:
                score += 0.06
                notes["recency"] = "recent"
            else:
                notes["recency"] = "older"

    has_numbers = bool(re.search(r"\b\d+(\.\d+)?%|\b\d+x\b", raw_text))
    has_citations = bool(re.search(r"https?://|\[\d+\]|et al\.|doi:", raw_text, re.IGNORECASE))
    if has_numbers:
        score += 0.06
        notes["has_quantitative_metrics"] = True
    if has_citations:
        score += 0.06
        notes["has_references"] = True

    word_count = len(raw_text.split())
    notes["word_count"] = word_count
    if word_count < 80:
        score -= 0.12
        notes["length_warning"] = "short_excerpt"

    return round(max(0.15, min(0.98, score)), 2), notes


def chunk_text(text: str, chunk_words: int = 130, overlap_words: int = 25) -> List[Dict[str, Any]]:
    """Split text into sentence-aware overlapping passages without cutting sentences mid-way."""
    paragraphs = [p.strip() for p in re.split(r"\n{2,}", text) if p.strip()]
    chunks: List[Dict[str, Any]] = []
    idx = 0

    for p_idx, para in enumerate(paragraphs):
        words = para.split()
        if len(words) <= chunk_words:
            chunks.append(
                {
                    "chunk_index": idx,
                    "text": para,
                    "section_label": f"Section {p_idx + 1}",
                    "page_or_timestamp": f"para. {p_idx + 1}",
                    "keywords": extract_keywords(para),
                }
            )
            idx += 1
            continue

        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", para) if s.strip()]
        if len(sentences) <= 1:
            start = 0
            while start < len(words):
                end = min(len(words), start + chunk_words)
                segment = " ".join(words[start:end])
                chunks.append(
                    {
                        "chunk_index": idx,
                        "text": segment,
                        "section_label": f"Section {p_idx + 1}",
                        "page_or_timestamp": f"para. {p_idx + 1}",
                        "keywords": extract_keywords(segment),
                    }
                )
                idx += 1
                if end == len(words):
                    break
                start = max(0, end - overlap_words)
            continue

        cur_sents: List[str] = []
        cur_wc = 0
        for sent in sentences:
            s_wc = len(sent.split())
            if cur_sents and cur_wc + s_wc > chunk_words:
                segment = " ".join(cur_sents)
                chunks.append(
                    {
                        "chunk_index": idx,
                        "text": segment,
                        "section_label": f"Section {p_idx + 1}",
                        "page_or_timestamp": f"para. {p_idx + 1}",
                        "keywords": extract_keywords(segment),
                    }
                )
                idx += 1
                # Keep trailing sentence(s) up to overlap_words for cross-chunk context
                overlap_sents: List[str] = []
                owc = 0
                for prev in reversed(cur_sents):
                    pwc = len(prev.split())
                    if overlap_sents and owc + pwc > overlap_words:
                        break
                    overlap_sents.insert(0, prev)
                    owc += pwc
                cur_sents = overlap_sents
                cur_wc = owc
            cur_sents.append(sent)
            cur_wc += s_wc

        if cur_sents:
            segment = " ".join(cur_sents)
            chunks.append(
                {
                    "chunk_index": idx,
                    "text": segment,
                    "section_label": f"Section {p_idx + 1}",
                    "page_or_timestamp": f"para. {p_idx + 1}",
                    "keywords": extract_keywords(segment),
                }
            )
            idx += 1

    return chunks


def _fetch_wikipedia_page(url: str) -> Optional[Dict[str, Any]]:
    """Fetch full plain-text extract of a Wikipedia article via Wikimedia's official API."""
    parsed = urlparse(url)
    if "wikipedia.org" not in parsed.netloc.lower() or "/wiki/" not in parsed.path:
        return None
    slug = unquote(parsed.path.split("/wiki/", 1)[1].split("#")[0]).replace("_", " ").strip()
    if not slug:
        return None
    api_url = f"https://{parsed.netloc}/w/api.php"
    params = {
        "action": "query",
        "prop": "extracts|info",
        "explaintext": 1,
        "inprop": "url",
        "redirects": 1,
        "titles": slug,
        "format": "json",
    }
    headers = {"User-Agent": "Audible/1.0 (mailto:dev@audible.local)"}
    with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
        resp = client.get(api_url, params=params)
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
    for page in pages.values():
        extract = (page.get("extract") or "").strip()
        if extract:
            # Normalize MediaWiki "== Heading ==" markers into readable paragraphs
            cleaned = re.sub(r"\n{3,}", "\n\n", re.sub(r"==+\s*([^=]+?)\s*==+", r"\1.", extract))
            return {
                "title": sanitize_text(page.get("title") or slug, 350),
                "raw_text": sanitize_text(cleaned, 30000),
                "author": "Wikipedia Contributors",
                "published_at": datetime.now().strftime("%Y-%m-%d"),
                "extracted_tables": [],
                "metadata_json": {"images": [], "source_api": "mediawiki"},
            }
    return None


def fetch_url_content(url: str) -> Dict[str, Any]:
    """Extract clean article text, title, metadata, images, and tables from a webpage."""
    wiki_doc = _fetch_wikipedia_page(url)
    if wiki_doc is not None:
        return wiki_doc

    browser_headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }
    bot_headers = {"User-Agent": "Audible/1.0 (mailto:dev@audible.local)"}

    with httpx.Client(timeout=15.0, follow_redirects=True, headers=browser_headers) as client:
        resp = client.get(url)
        if resp.status_code in (403, 429):
            resp = client.get(url, headers=bot_headers)
        if resp.status_code == 403:
            raise ValueError(
                f"Target site blocked automated fetching (403 Forbidden) for {url}. "
                "Paste the article text in the fallback text box or upload a PDF/TXT file."
            )
        resp.raise_for_status()
        html_text = resp.text

    soup = BeautifulSoup(html_text, "html.parser")
    for tag in soup(["script", "style", "nav", "footer", "header", "menu", "noscript", "aside", "form", "svg"]):
        tag.decompose()
    for bad_sel in ('[role="navigation"]', '[role="banner"]', '[role="search"]', '[role="menu"]', '[aria-label*="breadcrumb" i]'):
        for tag in soup.select(bad_sel):
            tag.decompose()

    title = (soup.title.string.strip() if soup.title and soup.title.string else "") or url
    meta_author = ""
    meta_date = ""
    for meta in soup.find_all("meta"):
        name = (meta.get("name") or meta.get("property") or "").lower()
        content = meta.get("content") or ""
        if name in {"author", "article:author"} and not meta_author:
            meta_author = content
        if name in {"article:published_time", "pubdate", "date"} and not meta_date:
            meta_date = content[:10]

    # Prefer semantic main/article container when it contains substantial text
    content_root = soup.find("main") or soup.find("article") or soup
    if len(content_root.get_text(" ", strip=True).split()) < 60:
        content_root = soup

    tables: List[Dict[str, Any]] = []
    for t_idx, table in enumerate(content_root.find_all("table")[:5]):
        rows = []
        for tr in table.find_all("tr")[:20]:
            cells = [sanitize_text(c.get_text(" ", strip=True), 300) for c in tr.find_all(["th", "td"])]
            if cells:
                rows.append(cells)
        if rows:
            tables.append({"table_index": t_idx, "rows": rows})

    images = [
        {"alt": sanitize_text(img.get("alt", ""), 200), "src": img.get("src", "")}
        for img in content_root.find_all("img")[:10]
        if img.get("alt")
    ]

    ui_noise_re = re.compile(
        r"(an official website of the united states|here['’]s how you know|secure \.gov websites use https|"
        r"the feed below is a mix|select that filter check box|image detail pages were removed|"
        r"the image below is a slideshow|hover over the image to see|click the image to go to|"
        r"search help\s*:|filter definitions|cookie policy|accept all cookies|skip to main content|"
        r"discover more topics|view all topics|search all .* missions|a to z list of|"
        r"doe explains offers straightforward explanations|offers straightforward explanations of key words)",
        re.IGNORECASE,
    )

    seen_paras: set[str] = set()
    clean_paras: List[str] = []
    for el in content_root.find_all(["p", "h1", "h2", "h3", "li"]):
        txt = sanitize_text(el.get_text(" ", strip=True), 5000)
        words = txt.split()
        if len(words) < 6:
            continue
        # Skip short nav/card link items inside lists that lack sentence punctuation
        if el.name == "li" and len(words) < 12 and txt[-1] not in ".!?":
            continue
        if ui_noise_re.search(txt):
            continue
        key = txt.lower()[:90]
        if key in seen_paras:
            continue
        seen_paras.add(key)
        clean_paras.append(txt)

    body = "\n\n".join(clean_paras)
    if not body:
        body = sanitize_text(content_root.get_text(" ", strip=True), 30000)

    return {
        "title": sanitize_text(title, 350),
        "raw_text": body,
        "author": sanitize_text(meta_author, 150) or "Web Author",
        "published_at": meta_date,
        "extracted_tables": tables,
        "metadata_json": {"images": images},
    }


def _fetch_youtube_oembed(vid: str) -> Tuple[str, str]:
    """Fetch public YouTube video title and channel name via YouTube's official oEmbed endpoint."""
    video_title = f"YouTube Video ({vid})"
    author = "YouTube Creator"
    try:
        oembed = httpx.get(
            "https://www.youtube.com/oembed",
            params={"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"},
            timeout=5.0,
        )
        if oembed.status_code == 200:
            oj = oembed.json()
            video_title = sanitize_text(oj.get("title") or video_title, 350)
            author = sanitize_text(oj.get("author_name") or author, 150)
    except Exception:
        pass
    return video_title, author


def fetch_youtube_transcript(url: str) -> Dict[str, Any]:
    """Extract transcript from a YouTube video when available (supports youtube-transcript-api v0.6 and v1.x)."""
    vid = extract_youtube_id(url)
    if not vid:
        raise ValueError("Invalid YouTube URL")
    if YouTubeTranscriptApi is None:
        raise RuntimeError("youtube-transcript-api is not installed")

    transcript_items: Any = None
    try:
        if hasattr(YouTubeTranscriptApi, "get_transcript"):
            transcript_items = YouTubeTranscriptApi.get_transcript(vid, languages=["en", "hi", "gu"])
        else:
            yt_api = YouTubeTranscriptApi()
            try:
                transcript_items = yt_api.fetch(vid, languages=["en", "hi", "gu"])
            except Exception as inner_exc:
                err_name = type(inner_exc).__name__.lower()
                err_msg = str(inner_exc).lower()
                if "ipblocked" in err_name or "requestblocked" in err_name or "blocking requests from your ip" in err_msg:
                    raise ValueError(
                        "YouTube blocks transcript downloads from cloud hosting IPs (such as Render). "
                        "Paste the video transcript or notes in the fallback text box below and click 'Ingest & Chunk', "
                        "or run automatic YouTube extraction on localhost."
                    ) from inner_exc
                transcript_list = yt_api.list(vid)
                first_transcript = next(iter(transcript_list), None)
                if first_transcript is None:
                    raise ValueError("No captions/transcript available for this YouTube video.")
                transcript_items = first_transcript.fetch()
    except ValueError:
        raise
    except Exception as exc:
        err_name = type(exc).__name__.lower()
        err_msg = str(exc).lower()
        if "ipblocked" in err_name or "requestblocked" in err_name or "blocking requests from your ip" in err_msg:
            raise ValueError(
                "YouTube blocks transcript downloads from cloud hosting IPs (such as Render). "
                "Paste the video transcript or notes in the fallback text box below and click 'Ingest & Chunk', "
                "or run automatic YouTube extraction on localhost."
            ) from exc
        raise ValueError(f"Could not extract YouTube transcript: {exc}") from exc

    lines = []
    for item in transcript_items:
        start_val = item.get("start", 0) if isinstance(item, dict) else getattr(item, "start", 0)
        text_val = item.get("text", "") if isinstance(item, dict) else getattr(item, "text", "")
        ts = int(start_val or 0)
        mm, ss = divmod(ts, 60)
        if str(text_val).strip():
            lines.append(f"[{mm:02d}:{ss:02d}] {str(text_val).strip()}")

    video_title, author = _fetch_youtube_oembed(vid)

    return {
        "title": video_title,
        "raw_text": "\n".join(lines),
        "author": author,
        "published_at": "",
        "extracted_tables": [],
        "metadata_json": {"video_id": vid},
    }


def parse_pdf_bytes(data: bytes, filename: str) -> Dict[str, Any]:
    """Extract text page-by-page from an uploaded PDF file, or decode plain text files cleanly."""
    is_pdf_bytes = data.lstrip().startswith(b"%PDF")
    if PdfReader is None or (not filename.lower().endswith(".pdf") and not is_pdf_bytes):
        text = data.decode("utf-8", errors="ignore")
        return {
            "title": filename,
            "raw_text": sanitize_text(text, 80000),
            "author": "Document Author",
            "published_at": "",
            "extracted_tables": [],
            "metadata_json": {"filename": filename, "parser": "text_fallback"},
        }

    reader = PdfReader(io.BytesIO(data))
    pages = []
    for i, page in enumerate(reader.pages):
        extracted = sanitize_text(page.extract_text() or "", 15000)
        if extracted:
            pages.append(f"[Page {i + 1}]\n{extracted}")
    meta = reader.metadata or {}
    return {
        "title": sanitize_text(str(meta.get("/Title") or filename), 350),
        "raw_text": "\n\n".join(pages),
        "author": sanitize_text(str(meta.get("/Author") or "PDF Author"), 150),
        "published_at": "",
        "extracted_tables": [],
        "metadata_json": {"filename": filename, "page_count": len(reader.pages)},
    }


def search_open_web_sources(topic: str, max_results: int = 2) -> List[Dict[str, Any]]:
    """Fetch real, dated primary research/encyclopedic sources for a topic via free Wikipedia & arXiv APIs."""
    results: List[Dict[str, Any]] = []
    clean_topic = re.sub(r"[^a-zA-Z0-9\s\-]", " ", topic).strip()
    if not clean_topic:
        return results

    # 1. Wikipedia Search + Summary API
    try:
        with httpx.Client(timeout=8.0, headers={"User-Agent": "Audible/1.0"}) as client:
            search_resp = client.get(
                "https://en.wikipedia.org/w/api.php",
                params={"action": "query", "list": "search", "srsearch": clean_topic, "format": "json", "srlimit": 2},
            )
            if search_resp.status_code == 200:
                hits = search_resp.json().get("query", {}).get("search", [])
                for hit in hits[:1]:
                    page_title = hit.get("title", "")
                    if not page_title:
                        continue
                    ext_resp = client.get(
                        "https://en.wikipedia.org/w/api.php",
                        params={
                            "action": "query",
                            "prop": "extracts|info",
                            "exintro": False,
                            "explaintext": True,
                            "exchars": 3500,
                            "inprop": "url",
                            "titles": page_title,
                            "format": "json",
                        },
                    )
                    if ext_resp.status_code == 200:
                        pages = ext_resp.json().get("query", {}).get("pages", {})
                        for page in pages.values():
                            extract = sanitize_text(page.get("extract", ""), 8000)
                            if len(extract.split()) >= 40:
                                results.append(
                                    {
                                        "title": f"{page.get('title', clean_topic)} — Wikipedia Overview",
                                        "source_type": "url",
                                        "origin_url": page.get("fullurl", f"https://en.wikipedia.org/wiki/{page_title.replace(' ', '_')}"),
                                        "author": "Wikipedia Contributors",
                                        "published_at": datetime.now().strftime("%Y-%m-%d"),
                                        "raw_text": extract,
                                    }
                                )
    except Exception as exc:
        logger.debug("Wikipedia open-research lookup skipped: %s", exc)

    # 2. arXiv Atom API
    try:
        with httpx.Client(timeout=8.0, headers={"User-Agent": "Audible/1.0"}) as client:
            arxiv_resp = client.get(
                "https://export.arxiv.org/api/query",
                params={"search_query": f"all:{clean_topic}", "start": 0, "max_results": max_results},
            )
            if arxiv_resp.status_code == 200 and "<entry>" in arxiv_resp.text:
                soup = BeautifulSoup(arxiv_resp.text, "html.parser")
                for entry in soup.find_all("entry")[:max_results]:
                    title_tag = entry.find("title")
                    summary_tag = entry.find("summary")
                    id_tag = entry.find("id")
                    pub_tag = entry.find("published")
                    author_tag = entry.find("name")
                    summary_txt = sanitize_text(summary_tag.get_text(" ", strip=True) if summary_tag else "", 4000)
                    if len(summary_txt.split()) >= 25:
                        results.append(
                            {
                                "title": sanitize_text(title_tag.get_text(" ", strip=True) if title_tag else clean_topic, 300),
                                "source_type": "research",
                                "origin_url": (id_tag.get_text(strip=True) if id_tag else ""),
                                "author": sanitize_text(author_tag.get_text(strip=True) if author_tag else "arXiv Researcher", 150),
                                "published_at": (pub_tag.get_text(strip=True)[:10] if pub_tag else ""),
                                "raw_text": summary_txt,
                            }
                        )
    except Exception as exc:
        logger.debug("arXiv open-research lookup skipped: %s", exc)

    return results


def fetch_rss_entries(feed_url: str, limit: int = 8) -> List[Dict[str, Any]]:
    """Fetch entries from an RSS/Atom feed."""
    if feedparser is None:
        return []
    parsed = feedparser.parse(feed_url)
    items = []
    for entry in parsed.entries[:limit]:
        items.append(
            {
                "title": sanitize_text(entry.get("title", "Untitled Feed Entry"), 300),
                "link": entry.get("link", ""),
                "published": entry.get("published", "")[:25],
                "summary": sanitize_text(entry.get("summary", ""), 2000),
            }
        )
    return items


def ingest_source_record(
    db: Session,
    *,
    title: Optional[str],
    source_type: str,
    origin_url: str = "",
    raw_text: str = "",
    author: str = "",
    published_at: str = "",
    extracted_tables: Optional[List[Any]] = None,
    metadata_json: Optional[Dict[str, Any]] = None,
    owner_id: Optional[int] = None,
) -> Tuple[SourceDocument, bool]:
    """Ingest content with hash-based deduplication, reliability scoring, and passage chunking."""
    clean_text = sanitize_text(raw_text, 100000)

    if not clean_text and origin_url:
        if source_type == "youtube" or extract_youtube_id(origin_url):
            data = fetch_youtube_transcript(origin_url)
            source_type = "youtube"
        else:
            data = fetch_url_content(origin_url)
        title = title or data["title"]
        clean_text = data["raw_text"]
        author = author or data["author"]
        published_at = published_at or data["published_at"]
        extracted_tables = extracted_tables or data["extracted_tables"]
        metadata_json = metadata_json or data["metadata_json"]

    if not clean_text:
        raise ValueError("No extractable text found in source.")

    # If fallback text was supplied alongside a YouTube URL, auto-fill real video title/channel
    if clean_text and origin_url and (source_type == "youtube" or extract_youtube_id(origin_url)):
        vid = extract_youtube_id(origin_url)
        if vid and (not title or not author):
            yt_title, yt_author = _fetch_youtube_oembed(vid)
            title = title or yt_title
            author = author or yt_author

    # Auto-resolve real title for URL sources if none provided
    if not title and origin_url:
        title = origin_url

    content_hash = compute_content_hash(clean_text)
    dup_query = db.query(SourceDocument).filter(SourceDocument.content_hash == content_hash)
    if owner_id is not None:
        dup_query = dup_query.filter(
            (SourceDocument.owner_id == owner_id) | (SourceDocument.owner_id.is_(None))
        )
    existing = dup_query.first()
    if existing:
        logger.info("Duplicate source detected via SHA-256 hash: %s", content_hash[:12])
        return existing, True

    reliability, rel_notes = evaluate_source_reliability(
        origin_url=origin_url,
        raw_text=clean_text,
        author=author,
        published_at=published_at,
        source_type=source_type,
    )

    sentences = re.split(r"(?<=[.!?])\s+", clean_text)
    summary = " ".join(sentences[:3])[:600]

    doc = SourceDocument(
        title=sanitize_text(title or "Untitled Source", 380),
        source_type=source_type,
        origin_url=origin_url[:1000],
        author=sanitize_text(author or "Unknown", 180),
        published_at=published_at[:64],
        content_hash=content_hash,
        raw_text=clean_text,
        summary=summary,
        reliability_score=reliability,
        reliability_notes=rel_notes,
        extracted_tables=extracted_tables or [],
        metadata_json=metadata_json or {},
        owner_id=owner_id,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)

    from app.services.rag import compute_embedding

    for chunk in chunk_text(clean_text):
        passage = EvidencePassage(
            source_id=doc.id,
            chunk_index=chunk["chunk_index"],
            text=chunk["text"],
            section_label=chunk["section_label"],
            page_or_timestamp=chunk["page_or_timestamp"],
            keywords=chunk["keywords"],
            embedding=compute_embedding(chunk["text"]),
        )
        db.add(passage)
    db.commit()
    return doc, False
