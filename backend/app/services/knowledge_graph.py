"""Extract meaningful domain entities and relationships for the cross-episode knowledge graph."""

import re
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging_config import logger
from app.db.models import Episode, EvidencePassage, KnowledgeEdge, KnowledgeNode

settings = get_settings()

RELATION_RULES = [
    (r"\b(reduces|decreases|cuts|lowers|prevents|eliminates)\b", "reduces"),
    (r"\b(improves|boosts|increases|enhances|enables|accelerates)\b", "improves"),
    (r"\b(contradicts|conflicts|opposes|challenges|limits|hinders)\b", "contradicts"),
    (r"\b(supports|confirms|validates|demonstrates|proves)\b", "supports"),
    (r"\b(requires|depends on|uses|replaces|conducts)\b", "uses"),
]

# Non-entity sentence starters, pronouns, transition adverbs, and generic section headings
KG_STOPWORDS = {
    "a", "an", "and", "or", "if", "in", "on", "at", "by", "as", "is", "it", "of", "to",
    "we", "us", "my", "our", "you", "your", "he", "she", "no", "so", "be", "do",
    "the", "this", "that", "these", "those", "there", "their", "they", "them", "its",
    "however", "moreover", "furthermore", "additionally", "meanwhile", "conversely",
    "theoretically", "practically", "typically", "generally", "specifically", "notably",
    "importantly", "similarly", "instead", "therefore", "consequently", "accordingly",
    "because", "although", "though", "despite", "whereas", "while", "when", "where",
    "since", "before", "after", "during", "under", "over", "between", "among",
    "other", "another", "many", "most", "some", "several", "such", "each", "every",
    "both", "neither", "either", "first", "second", "third", "finally", "overall",
    "compared", "comparing", "contrast", "advantages", "disadvantages", "benefits",
    "drawbacks", "challenges", "limitations", "developments", "applications", "history",
    "overview", "summary", "introduction", "conclusion", "background", "section", "page",
    "welcome", "today", "research", "studies", "study", "paper", "article", "report",
    "according", "scientists", "researchers", "engineers", "analysts", "critics",
    "proponents", "experts", "authors", "companies", "manufacturers", "prototype",
    "prototypes", "real", "convo", "beginner", "intermediate", "expert", "for",
    "january", "february", "march", "april", "may", "june", "july", "august",
    "september", "october", "november", "december",
}

# Known technical compound terms (lowercase phrases -> clean display label)
TECHNICAL_PHRASES = [
    ("solid-state battery", "Solid-State Battery"),
    ("solid-state batteries", "Solid-State Battery"),
    ("solid electrolyte", "Solid Electrolyte"),
    ("solid electrolytes", "Solid Electrolyte"),
    ("liquid electrolyte", "Liquid Electrolyte"),
    ("liquid electrolytes", "Liquid Electrolyte"),
    ("lithium-ion battery", "Lithium-Ion Battery"),
    ("lithium-ion batteries", "Lithium-Ion Battery"),
    ("lithium metal anode", "Lithium Metal Anode"),
    ("ionic conductivity", "Ionic Conductivity"),
    ("thermal runaway", "Thermal Runaway"),
    ("energy density", "Energy Density"),
    ("fast charging", "Fast Charging"),
    ("electrode-electrolyte interface", "Electrode-Electrolyte Interface"),
    ("electrode-electrolyte interfaces", "Electrode-Electrolyte Interface"),
    ("interfacial resistance", "Interfacial Resistance"),
    ("multi-agent debate", "Multi-Agent Debate"),
    ("hybrid rag", "Hybrid RAG"),
    ("retrieval-augmented generation", "Retrieval-Augmented Generation"),
    ("hallucination reduction", "Hallucination Reduction"),
    ("inference latency", "Inference Latency"),
    ("false negatives", "False Negatives"),
    ("automation bias", "Automation Bias"),
    ("roman concrete", "Roman Concrete"),
    ("portland cement", "Portland Cement"),
    ("volcanic pozzolana", "Volcanic Pozzolana"),
    ("lime clasts", "Lime Clasts"),
    ("caffeine half-life", "Caffeine Half-Life"),
    ("slow-wave sleep", "Slow-Wave Sleep"),
    ("sleep architecture", "Sleep Architecture"),
    ("5-layer sunshield", "5-Layer Sunshield"),
    ("lagrange point", "L2 Lagrange Point"),
    ("gravitational waves", "Gravitational Waves"),
    ("supernova", "Supernova Dust"),
    ("big bang", "Big Bang"),
    ("solar system", "Solar System"),
    ("first galaxies", "Early Galaxies"),
    ("exoplanet", "Exoplanets"),
    ("infrared", "Infrared Astronomy"),
    ("hubble space telescope", "Hubble Space Telescope"),
    ("cassiopeia a", "Cassiopeia A"),
    ("carina nebula", "Carina Nebula"),
    ("crispr", "CRISPR-Cas9"),
    ("genome editing", "Genome Editing"),
    ("quantum computing", "Quantum Computing"),
    ("superposition", "Quantum Superposition"),
    ("nuclear fusion", "Nuclear Fusion"),
]

NOISY_KG_RE = re.compile(
    r"\b(view all|a-z|all topics|science releases|science blogs|filter check|detail pages|search all|image below)\b",
    re.IGNORECASE,
)


def is_noisy_kg_label(label: str) -> bool:
    """Detect legacy generic stopword, UI-nav boilerplate, or sliding-window duplicate graph labels."""
    clean = (label or "").strip()
    if not clean or len(clean) < 2:
        return True
    if NOISY_KG_RE.search(clean):
        return True
    low = clean.lower()
    words = [w.strip(".,:;!?()[]{}\"'") for w in low.split() if w.strip()]
    if not words:
        return True
    if len(words) == 1:
        if words[0] in KG_STOPWORDS:
            return True
        if len(words[0]) < 3 and not clean.isupper():
            return True
    if all(w in KG_STOPWORDS for w in words):
        return True
    return False


def _clean_topic_label(topic: str) -> str:
    cleaned = re.sub(r"^(Research Input:|Research Brief Input:)\s*", "", topic or "").strip()
    short = re.sub(
        r"\b(real convo for beginners?|convo for beginners?|for beginners?|detail conversation|summary)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip(" -–:,.")
    return (short if len(short) >= 3 else cleaned)[:120]


def _classify_node_type(label: str, is_root: bool = False) -> str:
    if is_root:
        return "topic"
    low = label.lower()
    if any(
        k in low
        for k in (
            "battery", "electrolyte", "anode", "cathode", "rag", "llm", "ssb", "lfp",
            "concrete", "cement", "pozzolana", "agent", "system", "model", "ai", "ev",
            "telescope", "sunshield", "observatory", "crispr", "qubit", "quantum", "fusion",
        )
    ):
        return "technology"
    if any(
        k in low
        for k in (
            "density", "charging", "runaway", "scalability", "conductivity", "latency",
            "reduction", "accuracy", "safety", "cost", "strength", "sleep", "healing",
            "big bang", "gravitational", "supernova", "galaxies", "exoplanets",
        )
    ):
        return "claim"
    return "concept"


def extract_entities(text: str, limit: int = 10, topic_label: str = "") -> List[str]:
    """Extract clean, high-signal domain concepts, acronyms, and proper nouns from text."""
    entities: List[str] = []
    seen_low: set[str] = set()
    seen_word_sets: List[set[str]] = []
    topic_low = topic_label.lower().strip()
    topic_words = {w for w in re.findall(r"[a-z0-9]+", topic_low) if w not in KG_STOPWORDS and len(w) >= 3}

    def _add(candidate: str) -> None:
        name = re.sub(r"[ \t]+", " ", candidate).strip(" .,:;()[]{}\"'")
        if not name or is_noisy_kg_label(name):
            return
        low = name.lower()
        cand_words = {w for w in re.findall(r"[a-z0-9]+", low) if w not in KG_STOPWORDS and len(w) >= 3}
        # Avoid fragment/rotated clones of the root topic (e.g. 'James Webb Space', 'Space Telescope James')
        if topic_words and low != topic_low:
            if cand_words and (cand_words <= topic_words or len(cand_words & topic_words) >= 2):
                return
        if any(low == s or (len(low) > 5 and low + "s" == s) or (len(s) > 5 and s + "s" == low) for s in seen_low):
            return
        if cand_words and any(cand_words <= ws or len(cand_words & ws) >= 2 for ws in seen_word_sets):
            return
        seen_low.add(low)
        if cand_words:
            seen_word_sets.append(cand_words)
        entities.append(name)

    # 1. Known high-value technical phrases (case-insensitive)
    low_text = text.lower()
    for phrase, display in TECHNICAL_PHRASES:
        if phrase in low_text:
            _add(display)
            if len(entities) >= limit:
                return entities

    # 2. Proper nouns and acronyms strictly on single lines (never matching across newlines)
    matches = re.findall(r"\b(?:[A-Z][a-zA-Z0-9\-]+(?:[ \t]+[A-Z][a-zA-Z0-9\-]+){0,2}|[A-Z]{2,8})\b", text)
    for item in matches:
        words = item.strip().split()
        # Strip leading stopword if capitalized at start of sentence (e.g., "The Toyota" -> "Toyota")
        while words and words[0].lower() in KG_STOPWORDS:
            words.pop(0)
        if not words:
            continue
        cleaned_item = " ".join(words)
        if len(cleaned_item) < 2:
            continue
        _add(cleaned_item)
        if len(entities) >= limit:
            break

    # 3. Fallback: top frequent meaningful single domain terms if few proper entities were found
    if len(entities) < 4:
        freq: Dict[str, int] = {}
        for tok in re.findall(r"\b[a-z][a-z\-]{4,}\b", low_text):
            if tok not in KG_STOPWORDS:
                freq[tok] = freq.get(tok, 0) + 1
        for tok, _ in sorted(freq.items(), key=lambda kv: kv[1], reverse=True):
            _add(tok.title())
            if len(entities) >= limit:
                break

    return entities[:limit]


def sync_neo4j(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> bool:
    """Save nodes and edges to Neo4j if NEO4J_URI is configured."""
    if not settings.NEO4J_URI:
        return False
    try:
        from neo4j import GraphDatabase

        driver = GraphDatabase.driver(settings.NEO4J_URI, auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD))
        with driver.session() as session:
            for node in nodes:
                session.run("MERGE (n:Entity {label: $label}) SET n.node_type = $node_type", **node)
            for edge in edges:
                session.run(
                    "MATCH (a:Entity {label: $source}), (b:Entity {label: $target}) "
                    "MERGE (a)-[r:RELATES {relation: $relation}]->(b)",
                    **edge,
                )
        driver.close()
        return True
    except Exception as err:
        logger.warning("Neo4j sync skipped: %s", err)
        return False


def update_knowledge_graph(
    db: Session,
    topic: str,
    passages: List[Dict[str, Any]],
    episode_id: int,
) -> Dict[str, Any]:
    """Save clean entities and links for an episode into the database."""
    combined_text = "\n".join(p["text"] for p in passages)
    root_label = _clean_topic_label(topic) or "Research Insights"
    entities = extract_entities(combined_text, limit=9, topic_label=root_label)
    # Remove any duplicate of root_label ignoring case
    entities = [e for e in entities if e.lower() != root_label.lower()]
    entities.insert(0, root_label)

    node_map: Dict[str, KnowledgeNode] = {}
    for idx, label in enumerate(entities):
        node = db.query(KnowledgeNode).filter(KnowledgeNode.label == label).first()
        if node:
            if idx == 0:
                node.node_type = "topic"
            ep_ids = list(node.episode_ids or [])
            if episode_id not in ep_ids:
                ep_ids.append(episode_id)
            node.episode_ids = ep_ids
            src_ids = list(node.source_ids or [])
            for p in passages:
                if p.get("source_id") and p["source_id"] not in src_ids:
                    src_ids.append(p["source_id"])
            node.source_ids = src_ids
            node.weight = round((node.weight or 1.0) + 0.3, 2)
        else:
            node = KnowledgeNode(
                label=label,
                node_type=_classify_node_type(label, is_root=(idx == 0)),
                description=f"Extracted for episode #{episode_id}: {root_label}",
                episode_ids=[episode_id],
                source_ids=list({p["source_id"] for p in passages if p.get("source_id")}),
                weight=1.4 if idx == 0 else 1.0,
            )
            db.add(node)
            db.flush()
        node_map[label] = node

    # Replace any stale edges previously recorded for this episode
    db.query(KnowledgeEdge).filter(KnowledgeEdge.episode_id == episode_id).delete()
    db.flush()

    created_edges: List[Dict[str, Any]] = []
    seen_pairs: set[tuple[int, int]] = set()
    connected_node_ids: set[int] = set()

    def _add_edge(src_node: KnowledgeNode, dst_node: KnowledgeNode, relation: str, conf: float) -> None:
        if src_node.id == dst_node.id:
            return
        pair = (min(src_node.id, dst_node.id), max(src_node.id, dst_node.id))
        if pair in seen_pairs:
            return
        seen_pairs.add(pair)
        connected_node_ids.add(src_node.id)
        connected_node_ids.add(dst_node.id)
        db.add(
            KnowledgeEdge(
                source_node_id=src_node.id,
                target_node_id=dst_node.id,
                relation=relation,
                confidence=conf,
                episode_id=episode_id,
            )
        )
        created_edges.append({"source": src_node.label, "target": dst_node.label, "relation": relation})

    for sent in re.split(r"(?<=[.!?])\s+", combined_text)[:40]:
        found = [e for e in entities if e.lower() in sent.lower()]
        if len(found) >= 2:
            relation = "relates_to"
            for pattern, rel_name in RELATION_RULES:
                if re.search(pattern, sent, re.IGNORECASE):
                    relation = rel_name
                    break
            _add_edge(node_map[found[0]], node_map[found[1]], relation, 0.85)

    # Ensure all components connect to the root topic node so no isolated sub-islands float
    root = node_map[root_label]
    adj: Dict[int, set[int]] = {n.id: set() for n in node_map.values()}
    for a_id, b_id in seen_pairs:
        adj[a_id].add(b_id)
        adj[b_id].add(a_id)

    def _reachable_from_root() -> set[int]:
        visited = {root.id}
        stack = [root.id]
        while stack:
            cur = stack.pop()
            for nxt in adj.get(cur, set()):
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append(nxt)
        return visited

    reachable = _reachable_from_root()
    for other_label in entities[1:]:
        dst = node_map[other_label]
        if dst.id not in reachable:
            rel = "uses" if dst.node_type == "technology" else ("supports" if dst.node_type == "claim" else "relates_to")
            _add_edge(root, dst, rel, 0.78)
            adj[root.id].add(dst.id)
            adj[dst.id].add(root.id)
            reachable = _reachable_from_root()

    db.commit()
    neo4j_ok = sync_neo4j([{"label": n.label, "node_type": n.node_type} for n in node_map.values()], created_edges)
    return {
        "nodes_count": len(node_map),
        "edges_count": len(created_edges),
        "entities": list(node_map.keys()),
        "neo4j_synced": neo4j_ok,
    }


def rebuild_episode_knowledge_graph(db: Session, episode: Episode) -> Optional[Dict[str, Any]]:
    """Rebuild an episode's knowledge graph cleanly from its source passages and claims."""
    # Remove this episode from existing noisy or stale nodes
    for node in db.query(KnowledgeNode).all():
        ep_ids = list(node.episode_ids or [])
        if episode.id in ep_ids:
            ep_ids = [eid for eid in ep_ids if eid != episode.id]
            if not ep_ids or is_noisy_kg_label(node.label):
                db.query(KnowledgeEdge).filter(
                    (KnowledgeEdge.source_node_id == node.id) | (KnowledgeEdge.target_node_id == node.id)
                ).delete()
                db.delete(node)
            else:
                node.episode_ids = ep_ids
    db.query(KnowledgeEdge).filter(KnowledgeEdge.episode_id == episode.id).delete()
    db.commit()

    src_ids = list(episode.source_ids or [])
    passages: List[Dict[str, Any]] = []
    if src_ids:
        rows = db.query(EvidencePassage).filter(EvidencePassage.source_id.in_(src_ids)).limit(120).all()
        rows.sort(key=lambda r: len((r.text or "").split()), reverse=True)
        passages = [{"source_id": r.source_id, "text": r.text} for r in rows[:30]]
    if not passages:
        # Fallback to verified claim text or segment text if source passages were removed
        claim_texts = [c.claim_text for c in (episode.claims or [])]
        seg_texts = [s.text for s in (episode.segments or [])]
        combined = " ".join(claim_texts or seg_texts)
        if combined:
            passages = [{"source_id": src_ids[0] if src_ids else 0, "text": combined}]
    if not passages:
        return None
    return update_knowledge_graph(db, topic=episode.topic or episode.title, passages=passages, episode_id=episode.id)
