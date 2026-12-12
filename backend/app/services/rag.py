"""Simple hybrid search (keyword + vector similarity) for retrieving source passages."""

import hashlib
import math
import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import EvidencePassage, SourceDocument

settings = get_settings()
_embedding_model = None


def _get_embedding_model():
    global _embedding_model
    if _embedding_model is not None:
        return _embedding_model
    if settings.VECTOR_BACKEND in ("faiss", "qdrant"):
        try:
            from sentence_transformers import SentenceTransformer

            _embedding_model = SentenceTransformer(settings.EMBEDDING_MODEL)
            return _embedding_model
        except Exception:
            return None
    return None


def compute_embedding(text: str, dim: int = 96) -> List[float]:
    """Turn text into a small numeric vector for similarity search."""
    model = _get_embedding_model()
    if model is not None:
        try:
            vec = model.encode(text, normalize_embeddings=True)
            return [float(x) for x in vec.tolist()]
        except Exception:
            pass

    # Lightweight local fallback using word hashing (no GPU or large ML model needed)
    vector = [0.0] * dim
    words = re.findall(r"\b[a-zA-Z0-9]{2,}\b", text.lower())
    if not words:
        return vector

    for word in words:
        digest = hashlib.md5(word.encode("utf-8")).digest()
        index = int.from_bytes(digest[:2], "big") % dim
        sign = 1.0 if (digest[2] % 2 == 0) else -1.0
        vector[index] += sign

    length = math.sqrt(sum(v * v for v in vector)) or 1.0
    return [round(v / length, 5) for v in vector]


def cosine_similarity(vec_a: List[float], vec_b: List[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(x * y for x, y in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(x * x for x in vec_a)) or 1.0
    norm_b = math.sqrt(sum(y * y for y in vec_b)) or 1.0
    return dot / (norm_a * norm_b)


def lexical_overlap_score(query: str, text: str) -> float:
    query_words = set(re.findall(r"\b[a-zA-Z0-9]{3,}\b", query.lower()))
    text_words = set(re.findall(r"\b[a-zA-Z0-9]{3,}\b", text.lower()))
    if not query_words or not text_words:
        return 0.0
    return len(query_words & text_words) / len(query_words)


def retrieve_passages(
    db: Session,
    query: str,
    source_ids: Optional[List[int]] = None,
    top_k: int = 8,
) -> List[Dict[str, Any]]:
    """Find the top matching passages for a query using vector + keyword + trust score."""
    query_vec = compute_embedding(query)
    rows_query = db.query(EvidencePassage, SourceDocument).join(
        SourceDocument, EvidencePassage.source_id == SourceDocument.id
    )
    if source_ids:
        rows_query = rows_query.filter(EvidencePassage.source_id.in_(source_ids))

    results: List[Dict[str, Any]] = []
    for passage, source in rows_query.all():
        emb = passage.embedding if passage.embedding else compute_embedding(passage.text)
        vec_score = cosine_similarity(query_vec, emb)
        word_score = lexical_overlap_score(query, passage.text)
        trust = source.reliability_score or 0.7
        final_score = (0.55 * vec_score) + (0.35 * word_score) + (0.10 * trust)

        results.append(
            {
                "passage_id": passage.id,
                "source_id": source.id,
                "source_title": source.title,
                "source_type": source.source_type,
                "origin_url": source.origin_url,
                "published_at": source.published_at,
                "reliability_score": source.reliability_score,
                "section_label": passage.section_label,
                "page_or_timestamp": passage.page_or_timestamp,
                "text": passage.text,
                "score": round(final_score, 4),
            }
        )

    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:top_k]
