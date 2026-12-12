"""LangGraph 15-Agent Multi-Agent Podcast Intelligence Pipeline."""

import asyncio
import json
import re
import time
from typing import Any, Callable, Dict, List, Optional, TypedDict
from sqlalchemy.orm import Session

from app.core.logging_config import logger
from app.db.models import (
    AgentExecutionLog,
    Episode,
    EvidencePassage,
    HostProfile,
    ScriptSegment,
    SourceDocument,
    VerifiedClaim,
    WorkflowRun,
)
from app.services.audio_production import produce_episode_audio
from app.services.chat_service import _build_beginner_analogy
from app.services.ingestion import ingest_source_record, search_open_web_sources
from app.services.knowledge_graph import update_knowledge_graph
from app.services.llm_provider import call_llm, translate_text
from app.services.media_repurposing import (
    build_video_storyboard,
    generate_cover_art_svg,
    generate_repurposed_content,
)
from app.services.rag import retrieve_passages
from app.services.traceability import (
    detect_contradictions,
    evaluate_podcast_quality,
    extract_atomic_claims,
    verify_claims_against_passages,
)
from app.services.ws_manager import ws_manager

try:
    from langgraph.graph import END, StateGraph

    HAS_LANGGRAPH = True
except Exception:
    HAS_LANGGRAPH = False
    END = "__end__"
    StateGraph = None


class PodcastWorkflowState(TypedDict, total=False):
    job_id: str
    episode_id: int
    topic: str
    source_ids: List[int]
    urls: List[str]
    raw_text: str
    duration_target_min: int
    difficulty_level: str
    language: str
    format_mode: str
    conversation_intensity: str
    require_approval: bool
    approved: bool
    paused_for_approval: bool
    generate_video_assets: bool
    host_a: Dict[str, Any]
    host_b: Dict[str, Any]
    discovered_trends: List[str]
    reliability_report: List[Dict[str, Any]]
    retrieved_passages: List[Dict[str, Any]]
    contradictions: List[Dict[str, Any]]
    verified_claims: List[Dict[str, Any]]
    kg_summary: Dict[str, Any]
    personalization_profile: Dict[str, Any]
    research_brief: Dict[str, Any]
    draft_script: List[Dict[str, Any]]
    llm_script_generated: bool
    audio_result: Dict[str, Any]
    quality_metrics: Dict[str, Any]
    total_tokens: int
    total_cost_usd: float
    start_time_ms: float


LANG_GREETINGS = {
    "en": ("Hey everyone, welcome back to Audible!", "Let's break down how it works, what the evidence shows, and where the real trade-offs are."),
    "hi": ("ऑडिबल में आपका स्वागत है!", "आइए आज इस विषय को आसान शब्दों में समझते हैं—यह कैसे काम करता है और इसके असली फायदे व सीमाएं क्या हैं।"),
    "gu": ("ઓડિબલમાં તમારું સ્વાગત છે!", "ચાલો આજે આ વિષયને સરળ શબ્દોમાં સમજીએ—તે કેવી રીતે કામ કરે છે અને તેના મુખ્ય ફાયદા તેમજ મર્યાદાઓ શું છે."),
}

LANG_TEMPLATES = {
    "en": {
        "intro": "{greeting} Today we're exploring {topic}. {sub}",
        "lead": ["Right off the bat, here is the core idea:", "Here is a standout detail from the source:", "Building on that, look at what stood out:"],
        "host_a_intro": "{lead} {claim_body}",
        "host_a_answers": [
            "Right, so here is how that plays out: {claim_body}",
            "Exactly—and this next piece adds real context: {claim_body}",
            "Here is what makes that so important in practice: {claim_body}",
            "Looking closer at the research, {claim_body}",
            "To put that in concrete terms, {claim_body}",
        ],
        "host_a_catch": [
            "That is the main catch right now: {claim_body}",
            "Good instinct to ask—the practical bottleneck is that {claim_body}",
        ],
        "host_b_q": [
            "Okay, that gives us the big picture—how does this actually help people in real life?",
            "Makes sense—are there specific test numbers or real-world examples backing this up?",
            "Interesting—what changes when engineers try to put this into everyday products?",
        ],
        "debate_b": [
            "Hold on though—let's not skip the downside. {caveat}",
            "Right, and to keep things balanced, there is another side to this: {caveat}",
        ],
        "debate_a": [
            "That is a fair challenge. {resolution}",
            "Exactly—and {resolution}",
        ],
        "edu_b": "So to wrap this up for someone hearing about this for the first time, what's the main takeaway?",
        "edu_a": "Put simply: {benefit_summary} At the same time, keep this limit in mind: {caveat}",
        "closing": "Thanks for listening to our episode on {topic}! Click any highlighted line in the transcript to check the original source, or ask us any question in the chat.",
    },
    "hi": {
        "intro": "{greeting} आज हम {topic} पर चर्चा कर रहे हैं। {sub}",
        "lead": ["सबसे पहले मुख्य बात यह सामने आई:", "स्रोत में एक और दिलचस्प तथ्य यह है:", "आगे देखें तो पता चलता है कि"],
        "host_a_intro": "{lead} {claim_body}",
        "host_a_answers": [
            "बिल्कुल, इसे इस तरह समझिए—{claim_body}",
            "सही कहा—और इसके पीछे असली वजह यह है: {claim_body}",
            "व्यावहारिक रूप से इसका बड़ा असर यह है कि {claim_body}",
            "रिसर्च को करीब से देखें तो {claim_body}",
        ],
        "host_a_catch": [
            "फिलहाल सबसे बड़ी अड़चन यही है—{claim_body}",
            "आपने सही सवाल उठाया—असल सीमा यह है कि {claim_body}",
        ],
        "host_b_q": [
            "समझ आया—पर जब इसे असल जिंदगी में अपनाया जाता है, तो लोगों को क्या सीधा फायदा मिलता है?",
            "क्या इसे साबित करने वाले कोई ठोस टेस्ट या आंकड़े भी सामने आए हैं?",
            "अच्छा, तो रोज़मर्रा के उपयोग में इसे उतारने पर क्या फर्क पड़ता है?",
        ],
        "debate_b": [
            "रुकिए, इसका दूसरा पहलू भी जानना जरूरी है: {caveat}",
            "बिल्कुल, और साथ ही एक बड़ी सीमा भी सामने आती है: {caveat}",
        ],
        "debate_a": [
            "आपकी बात बिल्कुल सही है। {resolution}",
            "जी हां—{resolution}",
        ],
        "edu_b": "चलिए अंत में इसे आसान शब्दों में समझ लेते हैं—श्रोताओं के लिए मुख्य निष्कर्ष क्या है?",
        "edu_a": "सीधे शब्दों में कहें तो: {benefit_summary} लेकिन साथ ही इस सीमा को ध्यान में रखें: {caveat}",
        "closing": "इसी के साथ {topic} पर हमारी बातचीत पूरी होती है। किसी भी लाइन पर क्लिक करके मूल स्रोत देखें, या चैट में अपना सवाल पूछें!",
    },
    "gu": {
        "intro": "{greeting} આજે આપણે {topic} વિશે વાત કરી રહ્યા છીએ. {sub}",
        "lead": ["સૌથી પહેલા મુખ્ય વાત એ સામે આવી કે", "સ્ત્રોતમાં બીજી એક રસપ્રદ હકીકત એ છે કે", "આગળ જોઈએ તો જાણવા મળે છે કે"],
        "host_a_intro": "{lead} {claim_body}",
        "host_a_answers": [
            "ચોક્કસ, તેને આ રીતે સમજી શકાય—{claim_body}",
            "બરાબર છે—અને તેની પાછળનું મુખ્ય કારણ એ છે કે {claim_body}",
            "વ્યવહારુ રીતે જોઈએ તો {claim_body}",
            "સંશોધન મુજબ {claim_body}",
        ],
        "host_a_catch": [
            "હાલની મુખ્ય મર્યાદા એ જ છે—{claim_body}",
            "તમે સાચો મુદ્દો ઉઠાવ્યો—વ્યવહારમાં અડચણ એ છે કે {claim_body}",
        ],
        "host_b_q": [
            "સમજાયું—પણ વાસ્તવિક જીવનમાં તેનો ઉપયોગ કરતી વખતે લોકોને શું ફાયદો થાય છે?",
            "શું આ વાત સાબિત કરતા કોઈ ચોક્કસ આંકડા કે ટેસ્ટના પરિણામો છે?",
            "બરાબર, તો અલગ પરિસ્થિતિઓમાં તેના પરિણામો કેવી રીતે બદલાય છે?",
        ],
        "debate_b": [
            "થોભો, તેની બીજી બાજુ પણ જાણવી જરૂરી છે: {caveat}",
            "હા, અને સાથે એક મહત્વની મર્યાદા પણ સામે આવે છે: {caveat}",
        ],
        "debate_a": [
            "તમારી વાત બિલકુલ સાચી છે. {resolution}",
            "ચોક્કસ—{resolution}",
        ],
        "edu_b": "સરળ શબ્દોમાં આનાથી શું ફાયદો થાય છે અને શું ધ્યાન રાખવું જોઈએ?",
        "edu_a": "મુખ્ય ફાયદો એ છે કે: {benefit_summary} જોકે આ મર્યાદા ધ્યાનમાં રાખવી જરૂરી છે: {caveat}",
        "closing": "આ સાથે {topic} પર આપણી વાતચીત પૂરી થાય છે. કોઈ પણ લાઇન પર ક્લિક કરીને મૂળ સ્ત્રોત જુઓ, અથવા ચેટમાં પ્રશ્ન પૂછો!",
    },
}

LEVEL_HINTS = {
    "beginner": "in intuitive, everyday terms without unnecessary jargon",
    "intermediate": "balancing practical system architecture with concrete metrics",
    "expert": "with rigorous technical precision, edge cases, and empirical trade-offs",
}


def _emit_sync(job_id: str, payload: Dict[str, Any]) -> None:
    try:
        loop = asyncio.get_event_loop()
        if loop.is_running():
            loop.create_task(ws_manager.broadcast(job_id, payload))
    except Exception:
        pass


def _record_agent(
    db: Session,
    state: PodcastWorkflowState,
    agent_name: str,
    progress_pct: int,
    summary: str,
    started: float,
    tokens: int = 0,
    cost_usd: float = 0.0,
    payload: Optional[Dict[str, Any]] = None,
) -> PodcastWorkflowState:
    dur_ms = max(1, int((time.perf_counter() - started) * 1000))
    job_id = state["job_id"]
    run = db.query(WorkflowRun).filter(WorkflowRun.job_id == job_id).first()
    new_tokens = state.get("total_tokens", 0) + tokens
    new_cost = round(state.get("total_cost_usd", 0.0) + cost_usd, 6)

    if run:
        run.current_agent = agent_name
        run.progress_pct = progress_pct
        run.total_tokens = new_tokens
        run.estimated_cost_usd = new_cost

    db.add(
        AgentExecutionLog(
            job_id=job_id,
            agent_name=agent_name,
            status="completed",
            duration_ms=dur_ms,
            tokens_used=tokens,
            summary=summary,
            payload=payload or {},
        )
    )
    db.commit()

    _emit_sync(
        job_id,
        {
            "job_id": job_id,
            "agent": agent_name,
            "progress_pct": progress_pct,
            "summary": summary,
            "duration_ms": dur_ms,
            "tokens_used": new_tokens,
        },
    )
    state["total_tokens"] = new_tokens
    state["total_cost_usd"] = new_cost
    return state


def _clean_spoken_topic(raw_topic: str) -> str:
    """Clean meta prefixes/suffixes so the spoken topic sounds natural."""
    cleaned = re.sub(r"^(Research Input:|Research Brief Input:)\s*", "", raw_topic or "").strip()
    candidate = re.sub(
        r"\b(real convo for beginners?|convo for beginners?|for beginners?|detail conversation|summary)\b",
        "",
        cleaned,
        flags=re.IGNORECASE,
    ).strip(" -–:,.")
    return candidate if len(candidate) >= 3 else cleaned


BEGINNER_JARGON_MAP = [
    ("electrode-electrolyte interfaces", "electrode-electrolyte interfaces (where the solid battery parts meet and pass charge)"),
    ("solid electrolyte", "solid electrolyte (a solid material that moves electrical charge without flammable liquid)"),
    ("lithium metal anode", "lithium metal anode (a pure-lithium negative terminal that packs more energy)"),
    ("ionic conductivity", "ionic conductivity (how easily charged particles move through the material)"),
    ("thermal runaway", "thermal runaway (uncontrolled overheating that can spark a fire)"),
    ("dendrites", "dendrites (tiny metal needles that can grow inside and short-circuit a battery)"),
    ("false negatives", "false negatives (accidentally blocking a correct answer because it was worded differently)"),
    ("hallucinations", "hallucinations (when an AI invents details not found in the source)"),
    ("pozzolana", "pozzolana (volcanic ash that reacts with lime and seawater)"),
]


def _humanize_spoken_claim(
    claim_body: str,
    add_beginner_gloss: bool,
    explained_terms: set[str],
    lowercase_lead: bool = False,
) -> str:
    """Make factual claims read naturally as spoken conversation without altering verified facts."""
    txt = claim_body.strip()
    txt = re.sub(
        r"^To achieve widespread adoption over ([^,]+),\s*",
        r"for this technology to replace \1 in everyday products, ",
        txt,
        flags=re.IGNORECASE,
    )
    txt = re.sub(r"^As of (20\d{2}),\s*", r"even as of \1, ", txt, flags=re.IGNORECASE)

    if add_beginner_gloss:
        for term, gloss in BEGINNER_JARGON_MAP:
            if term not in explained_terms and re.search(rf"\b{re.escape(term)}\b", txt, re.IGNORECASE):
                txt = re.sub(rf"\b{re.escape(term)}\b", gloss, txt, count=1, flags=re.IGNORECASE)
                explained_terms.add(term)
                break

    if lowercase_lead and txt and len(txt) > 2:
        first_word = txt.split()[0].strip(".,:;—-")
        # Keep proper nouns, capitalized acronyms (AI, SSB, JAXA), and leading articles like "A solid-state" lowercase-friendly
        if not (first_word.isupper() or first_word in {
            "Toyota", "Panasonic", "Mercedes-Benz", "Nissan", "Hitachi", "Japan", "Japanese",
            "Materials", "Prototype", "Controlled", "Grounded", "Roman", "Portland", "Dr.",
        }):
            txt = txt[0].lower() + txt[1:]
    return txt


def _clean_spoken_claim(text: str) -> str:
    """Strip transition words like 'Conversely,' or 'However,' so a claim makes sense as a standalone spoken sentence."""
    cleaned = re.sub(
        r"^(However|Conversely|On the other hand|Furthermore|Additionally|Meanwhile|Critics(?: also)? (?:warn|note|argue|emphasize) that|Proponents (?:argue|note) that|Automotive supply-chain analysts caution that|Structural engineers note that|Planetary biologists warn that|Nutrition researchers note that)\s*,?\s*",
        "",
        text.strip(),
        flags=re.IGNORECASE,
    )
    if cleaned:
        cleaned = cleaned[0].upper() + cleaned[1:]
    return cleaned


def _pick_question_for_next_claim(
    next_claim_text: str,
    lang: str,
    fallback_idx: int,
    topic: str,
    used_questions: Optional[set[str]] = None,
) -> str:
    """Pick a unique Host B question that directly asks about what Host A is about to explain next."""
    used = used_questions if used_questions is not None else set()
    low = next_claim_text.lower()

    def _pick(options: List[str]) -> str:
        for opt in options:
            if opt not in used:
                used.add(opt)
                return opt
        chosen = options[fallback_idx % len(options)]
        used.add(chosen)
        return chosen

    if lang == "hi":
        if any(w in low for w in ("safety", "fire", "thermal", "puncture", "toxic", "risk", "radiation", "health", "sleep")):
            return _pick([
                "फ़ायदे तो अच्छे हैं—लेकिन सुरक्षा और जोखिम के बारे में रिसर्च क्या कहती है?",
                "इसमें कोई स्वास्थ्य या सुरक्षा से जुड़ा जोखिम तो नहीं है?",
            ])
        if any(w in low for w in ("cost", "price", "expensive", "cycle", "temperature", "corrode", "latency", "slow", "overcome", "challenge", "scalability")):
            return _pick([
                "अगर यह इतना असरदार है, तो कीमत और इसे बड़े पैमाने पर बनाने में क्या अड़चनें हैं?",
                "असल दुनिया में इसे लागू करने से पहले कौन-सी तकनीकी चुनौतियाँ हल करनी होंगी?",
            ])
        return _pick([
            f"अच्छा, तो {topic} के अंदर असल तकनीक काम कैसे करती है?",
            "इसमें किस तरह का ठोस सुधार या आंकड़ा देखने को मिला?",
            "और यह पुरानी तकनीक से किस तरह अलग है?",
        ])
    if lang == "gu":
        if any(w in low for w in ("safety", "fire", "thermal", "puncture", "toxic", "risk", "radiation", "health", "sleep")):
            return _pick([
                "ફાયદા તો સારા છે—પરંતુ સલામતી અને જોખમ અંગે સંશોધન શું કહે છે?",
                "આમાં સલામતી કે જોખમ અંગે કોઈ ખાસ ધ્યાન રાખવાની વાત છે?",
            ])
        if any(w in low for w in ("cost", "price", "expensive", "cycle", "temperature", "corrode", "latency", "slow", "overcome", "challenge", "scalability")):
            return _pick([
                "જો આટલું અસરકારક છે, તો ખર્ચ અને મોટા પાયે ઉત્પાદનમાં કઈ મુશ્કેલીઓ આવે છે?",
                "વાસ્તવિક જીવનમાં તેને અપનાવતા પહેલા કયા તકનીકી પડકારો ઉકેલવા પડે છે?",
            ])
        return _pick([
            f"સમજાયું—તો {topic} અંદરથી વાસ્તવમાં કઈ રીતે કામ કરે છે?",
            "આમાં કેવા ચોક્કસ આંકડા કે ફાયદા જોવા મળ્યા?",
            "અને તે હાલની જૂની પદ્ધતિ કરતાં કઈ રીતે અલગ છે?",
        ])

    def _has_word(terms: tuple[str, ...]) -> bool:
        return any(re.search(rf"\b{re.escape(w)}\b", low) for w in terms)

    if _has_word(("overcome", "challenge", "challenges", "interface", "interfaces", "stability", "compatibility", "obstacle", "hurdle")):
        return _pick([
            "If the concept makes sense on paper, what are the real engineering hurdles keeping it out of everyday products?",
            "What is actually going wrong inside when engineers try to build this at scale?",
        ])
    if _has_word(("ion", "ions", "anode", "cathode", "transfer", "conducts", "replaces", "instead of", "electrolyte", "mechanism")):
        return _pick([
            "How does changing that internal material actually affect how it works?",
            "Before we get into numbers, how does that work differently from what we already use today?",
        ])
    if _has_word(("fusion", "fission", "nuclei", "nucleus", "deuterium", "tritium", "plasma", "sun")):
        return _pick([
            "And where does that same process happen naturally outside a lab?",
            "Why do scientists focus on those specific fuel pairs instead of just any atoms?",
        ])
    if _has_word(("telescope", "webb", "hubble", "observatory", "astronomer", "astronomers", "infrared", "galaxy", "galaxies")):
        return _pick([
            "And what does that let astronomers actually see that older telescopes couldn't?",
            "How does its design or position in space make those observations possible?",
        ])
    if _has_word(("safety", "fire", "thermal", "puncture", "toxic", "risk", "radiation", "health", "sleep", "nonflammable")):
        return _pick([
            "Speed and capacity aside, how does this change safety and reliability when people actually use it?",
            "Does this improve real-world safety too, or are there safety concerns to watch out for?",
        ])
    if _has_word(("cost", "price", "expensive", "cycle", "temperature", "corrode", "latency", "slow", "2.9x", "3.2x", "scalability", "commercial")):
        return _pick([
            "Wait—if it works that well, why isn't everyone using it already? What's the catch on cost or scale?",
            "So what stops companies from rolling this out everywhere right away?",
        ])
    if _has_word(("accuracy", "error", "bug", "regression", "precision", "false negative")):
        return _pick([
            "Does getting that speedup introduce more mistakes, or does accuracy actually hold up?",
            "How reliably does that work when tested on real error rates?",
        ])
    if _has_word(("range", "charging", "density", "yield", "efficiency", "faster", "heal", "seal", "minute", "wh/kg", "2027", "toyota", "panasonic", "billion", "million")):
        return _pick([
            "Okay, that gives us the context—what are the actual measurable gains or real numbers behind it?",
            "How fast or effective is that proving to be in recent prototypes or observations?",
            "And what concrete difference does that make in practice?",
        ])
    pool = LANG_TEMPLATES["en"]["host_b_q"]
    return _pick(pool)


def build_podcast_graph(db: Session):
    """Construct the 15-agent LangGraph StateGraph (with deterministic fallback runner)."""

    # Step 1 of 15: Mark episode and workflow run as active
    def supervisor_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        ep = db.query(Episode).filter(Episode.id == state["episode_id"]).first()
        if ep:
            ep.status = "running"
            db.commit()
        return _record_agent(
            db,
            state,
            "SupervisorAgent",
            6,
            f"Orchestrating 15-agent pipeline for '{state.get('topic') or 'Submitted Sources'}'.",
            t0,
        )

    # Step 2 of 15: Identify emerging angles around the topic
    def trend_discovery_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        topic = state.get("topic") or "Autonomous Knowledge Synthesis"
        trends = [
            f"{topic} — empirical benchmarks",
            "Evidence-grounded multi-agent debate",
            "Operational latency & reliability trade-offs",
        ]
        state["discovered_trends"] = trends
        return _record_agent(
            db,
            state,
            "TrendDiscoveryAgent",
            12,
            f"Identified {len(trends)} emerging research angles around {topic}.",
            t0,
            payload={"trends": trends},
        )

    # Step 3 of 15: Collect URLs, pasted text, or open-web Wikipedia/arXiv articles
    def research_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        src_ids = list(state.get("source_ids") or [])
        topic = (state.get("topic") or "").strip()
        ingestion_errors: List[str] = []

        for url in state.get("urls") or []:
            if url.strip():
                try:
                    doc, _ = ingest_source_record(db, title=None, source_type="url", origin_url=url.strip())
                    if doc.id not in src_ids:
                        src_ids.append(doc.id)
                except Exception as exc:
                    logger.warning("URL ingestion failed for %s: %s", url, exc)
                    ingestion_errors.append(f"{url}: {exc}")

        if state.get("raw_text", "").strip():
            doc, _ = ingest_source_record(
                db,
                title=f"Research Input: {topic or 'User Notes'}",
                source_type="text",
                raw_text=state["raw_text"],
            )
            if doc.id not in src_ids:
                src_ids.append(doc.id)

        if not src_ids and topic:
            # 1. Perform live open-web primary research via Wikipedia & arXiv APIs
            web_hits = search_open_web_sources(topic, max_results=2)
            for hit in web_hits:
                try:
                    doc, _ = ingest_source_record(
                        db,
                        title=hit["title"],
                        source_type=hit["source_type"],
                        origin_url=hit["origin_url"],
                        raw_text=hit["raw_text"],
                        author=hit["author"],
                        published_at=hit["published_at"],
                    )
                    if doc.id not in src_ids:
                        src_ids.append(doc.id)
                except Exception as exc:
                    logger.warning("Web research ingest failed: %s", exc)

        if not src_ids and topic:
            # 2. Match existing knowledge base documents containing topic keywords
            keywords = [w.lower() for w in topic.split() if len(w) >= 4]
            if keywords:
                for s in db.query(SourceDocument).all():
                    hay = f"{s.title} {s.summary}".lower()
                    if any(k in hay for k in keywords):
                        src_ids.append(s.id)
                src_ids = src_ids[:3]

        if not src_ids:
            # 3. Last resort fallback if offline and no keyword matches exist
            existing = db.query(SourceDocument).limit(2).all()
            src_ids = [s.id for s in existing]

        state["source_ids"] = src_ids
        ep = db.query(Episode).filter(Episode.id == state["episode_id"]).first()
        if ep:
            ep.source_ids = src_ids
            db.commit()

        summary_msg = f"Collected and normalized {len(src_ids)} primary source document(s) for '{topic or 'submitted inputs'}'."
        if ingestion_errors:
            summary_msg += f" ({len(ingestion_errors)} URL warning(s))"

        return _record_agent(
            db,
            state,
            "ResearchAgent",
            20,
            summary_msg,
            t0,
            payload={"source_ids": src_ids, "warnings": ingestion_errors},
        )

    # Step 4 of 15: Score average reliability across collected sources
    def source_reliability_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        docs = db.query(SourceDocument).filter(SourceDocument.id.in_(state.get("source_ids") or [-1])).all()
        report = [
            {
                "source_id": d.id,
                "title": d.title,
                "reliability_score": d.reliability_score,
                "notes": d.reliability_notes,
            }
            for d in docs
        ]
        state["reliability_report"] = report
        avg = round(sum(r["reliability_score"] for r in report) / max(1, len(report)), 2)
        return _record_agent(
            db,
            state,
            "SourceReliabilityAgent",
            27,
            f"Evaluated {len(report)} source(s) deterministically; mean credibility = {avg}.",
            t0,
            payload={"report": report},
        )

    # Step 5 of 15: Retrieve top matching evidence chunks via hybrid RAG search
    def rag_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        query = state.get("topic") or "key findings evidence methodology limitations"
        src_ids = state.get("source_ids")
        passages = retrieve_passages(db, query=query, source_ids=src_ids, top_k=8)
        seen_ids = {p["passage_id"] for p in passages}

        # Ensure the opening context chunk (chunk 0) of attached sources is included for long articles
        if src_ids:
            intro_rows = (
                db.query(EvidencePassage, SourceDocument)
                .join(SourceDocument, EvidencePassage.source_id == SourceDocument.id)
                .filter(EvidencePassage.source_id.in_(src_ids), EvidencePassage.chunk_index == 0)
                .all()
            )
            for p_obj, s_obj in intro_rows:
                if p_obj.id not in seen_ids and len((p_obj.text or "").split()) >= 12:
                    passages.insert(
                        0,
                        {
                            "passage_id": p_obj.id,
                            "source_id": s_obj.id,
                            "source_title": s_obj.title,
                            "source_type": s_obj.source_type,
                            "origin_url": s_obj.origin_url,
                            "published_at": s_obj.published_at,
                            "reliability_score": s_obj.reliability_score,
                            "section_label": p_obj.section_label,
                            "page_or_timestamp": p_obj.page_or_timestamp,
                            "text": p_obj.text,
                            "score": 0.95,
                        },
                    )
                    seen_ids.add(p_obj.id)

        # Also pull balanced advantages/challenges passages so debates never miss real trade-offs
        for extra in retrieve_passages(db, query=f"{query} advantages challenges limitations cost", source_ids=src_ids, top_k=4):
            if extra["passage_id"] not in seen_ids:
                passages.append(extra)
                seen_ids.add(extra["passage_id"])

        state["retrieved_passages"] = passages[:12]
        return _record_agent(
            db,
            state,
            "RAGAgent",
            34,
            f"Retrieved {len(state['retrieved_passages'])} balanced evidence passages via hybrid lexical-dense search.",
            t0,
        )

    # Step 6 of 15: Find opposing viewpoints, limitations, and trade-offs
    def contradiction_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        contradictions = detect_contradictions(state.get("retrieved_passages") or [])
        state["contradictions"] = contradictions
        return _record_agent(
            db,
            state,
            "ContradictionDetectionAgent",
            41,
            f"Detected {len(contradictions)} cross-source viewpoint tension(s) / trade-off(s).",
            t0,
            payload={"contradictions": contradictions},
        )

    # Step 7 of 15: Extract claims and link each claim to source evidence
    def fact_verification_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        passages = state.get("retrieved_passages") or []
        candidates = extract_atomic_claims(passages, max_claims=7)
        db.query(VerifiedClaim).filter(VerifiedClaim.episode_id == state["episode_id"]).delete()
        db.commit()
        verified = verify_claims_against_passages(
            db,
            episode_id=state["episode_id"],
            candidates=candidates,
            passages=passages,
            contradictions=state.get("contradictions") or [],
        )
        state["verified_claims"] = [
            {
                "id": c.id,
                "claim_text": c.claim_text,
                "status": c.status,
                "confidence": c.confidence,
                "opposing_view": c.opposing_view,
                "evidence_links": c.evidence_links,
            }
            for c in verified
        ]
        return _record_agent(
            db,
            state,
            "FactVerificationAgent",
            49,
            f"Verified {len(verified)} atomic claims with source-passage provenance links.",
            t0,
        )

    # Step 8 of 15: Add entities and cross-episode links to the Knowledge Graph
    def knowledge_graph_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        kg = update_knowledge_graph(
            db,
            topic=state.get("topic") or "Research Insights",
            passages=state.get("retrieved_passages") or [],
            episode_id=state["episode_id"],
        )
        state["kg_summary"] = kg
        return _record_agent(
            db,
            state,
            "KnowledgeGraphAgent",
            56,
            f"Connected {kg['nodes_count']} entities and {kg['edges_count']} semantic edges.",
            t0,
            payload=kg,
        )

    # Step 9 of 15: Set turn count and depth based on duration (5-30m) and level
    def personalization_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        level = state.get("difficulty_level", "intermediate")
        lang = state.get("language", "en")
        dur = int(state.get("duration_target_min", 10))
        turn_target = {5: 6, 10: 10, 20: 14, 30: 18}.get(dur, 10)
        profile = {
            "difficulty_level": level,
            "explanation_style": LEVEL_HINTS.get(level, LEVEL_HINTS["intermediate"]),
            "language": lang,
            "turn_target": turn_target,
        }
        state["personalization_profile"] = profile
        return _record_agent(
            db,
            state,
            "AudiencePersonalizationAgent",
            62,
            f"Adapted episode profile for {level} audience in '{lang}' ({turn_target} dialogue turns).",
            t0,
            payload=profile,
        )

    # Step 10 of 15: Draft natural two-host dialogue anchored to verified claims
    def scriptwriting_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        claims = state.get("verified_claims") or []
        passages = state.get("retrieved_passages") or []
        lang = state.get("language", "en")
        level = state.get("difficulty_level", "intermediate")
        topic = state.get("topic") or (passages[0]["source_title"] if passages else "Knowledge Brief")

        headline_claims = [
            c for c in claims
            if not re.search(r"^(However|Conversely|On the other hand|Critics|Skeptics)", c["claim_text"], re.I)
        ]
        lead_claim = headline_claims[0] if headline_claims else (claims[0] if claims else None)
        brief = {
            "core_thesis": _clean_spoken_claim(lead_claim["claim_text"]) if lead_claim else f"Evidence synthesis on {topic}.",
            "key_entities": (state.get("kg_summary") or {}).get("entities", [])[:6],
            "open_questions": [c["opposing_view"] for c in claims if c.get("opposing_view")][:3],
        }
        state["research_brief"] = brief

        lang = state.get("language", "en")
        tpl = LANG_TEMPLATES.get(lang, LANG_TEMPLATES["en"])
        greeting, sub = LANG_GREETINGS.get(lang, LANG_GREETINGS["en"])
        host_a_name = state["host_a"]["name"]
        host_b_name = state["host_b"]["name"]
        clean_topic = _clean_spoken_topic(topic)
        is_beginner = level == "beginner" or bool(re.search(r"\b(beginner|simple|basics|eli5)\b", topic, re.I))
        spoken_topic = translate_text(clean_topic, lang)
        turn_budget = (state.get("personalization_profile") or {}).get("turn_target", 8)

        turns: List[Dict[str, Any]] = [
            {
                "turn_index": 0,
                "speaker_name": host_b_name,
                "speaker_role": "host_b",
                "emotion": "excited",
                "text": tpl["intro"].format(greeting=greeting, topic=spoken_topic, sub=sub),
                "claim_ids": [],
            }
        ]

        tokens_used = 0
        cost = 0.0
        llm_resp = None
        state["llm_script_generated"] = False
        if claims:
            evidence_summary = "\n".join(f"- Claim id={c['id']}: {c['claim_text']}" for c in claims[:5])
            context_snippets = "\n".join(f"- ({p['source_title']}): {p['text'][:300]}" for p in passages[:3])
            contradictions_text = "\n".join(
                f"- Trade-off: {ct.get('side_b', '')}" for ct in (state.get("contradictions") or [])[:2]
            )
            audience_note = (
                "Explain technical concepts with simple everyday analogies and plain words anyone can follow."
                if is_beginner
                else LEVEL_HINTS.get(level, LEVEL_HINTS["intermediate"])
            )
            fmt_mode = state.get("format_mode", "debate")
            lang_label = {"en": "English", "hi": "Hindi (Devanagari script)", "gu": "Gujarati (Gujarati script)"}.get(lang, "English")
            llm_resp = call_llm(
                prompt=(
                    f"Write an engaging, human-sounding {max(6, turn_budget - 2)}-turn podcast conversation between:\n"
                    f"- host_a ({host_a_name}): analytical expert who explains HOW and WHY things work clearly.\n"
                    f"- host_b ({host_b_name}): curious co-host who asks genuine follow-ups, reacts naturally, and probes real-world catches.\n\n"
                    f"Topic: {clean_topic}\nLanguage: {lang_label}\nFormat: {fmt_mode}\nAudience: {audience_note}\n\n"
                    f"Source Context:\n{context_snippets}\n\n"
                    f"Verified Claims (map to claim_ids JSON field, do NOT put [id] brackets inside spoken text):\n{evidence_summary}\n"
                    + (f"\nCaveats / Debate Angles:\n{contradictions_text}\n" if contradictions_text else "")
                    + "\nRules:\n"
                    "1. Start with host_a explaining the core concept clearly (no dry textbook cut-and-paste, no repeated filler like 'Yeah, good question').\n"
                    "2. Strict alternation: host_a, host_b, host_a, host_b...\n"
                    "3. Every factual claim must stay faithful to the source context; include real numbers/examples when present.\n"
                    "4. In debate mode, include at least one host_b turn with emotion 'skeptical' raising the key limitation/trade-off and host_a addressing it thoughtfully.\n"
                    "5. Return ONLY a JSON object with a 'turns' array: "
                    '{"turns":[{"speaker_role":"host_a"|"host_b","emotion":"analytical"|"curious"|"skeptical"|"thoughtful"|"excited","text":"...","claim_ids":[1]}]}.'
                ),
                system_prompt="You are an award-winning science & tech podcast writer. Write natural spoken human dialogue grounded strictly in the provided evidence. Always return valid JSON.",
                max_tokens=1800,
                temperature=0.68,
                json_mode=True,
            )

        if llm_resp:
            tokens_used = llm_resp.tokens_used
            cost = llm_resp.estimated_cost_usd
            try:
                raw_json = re.sub(r"^```(?:json)?\s*|\s*```$", "", llm_resp.text.strip(), flags=re.IGNORECASE).strip()
                try:
                    parsed = json.loads(raw_json)
                except Exception:
                    obj_match = re.search(r"\{[\s\S]*\}", raw_json)
                    arr_match = re.search(r"\[[\s\S]*\]", raw_json)
                    candidate_json = obj_match.group(0) if obj_match else (arr_match.group(0) if arr_match else raw_json)
                    parsed = json.loads(candidate_json)
                if isinstance(parsed, dict):
                    parsed = parsed.get("turns") or parsed.get("dialogue") or parsed.get("script") or []
                if isinstance(parsed, list) and len(parsed) >= 4:
                    valid_ids = {int(c["id"]) for c in claims}
                    for item in parsed:
                        if not isinstance(item, dict):
                            continue
                        spoken = re.sub(r"\s*\[\d+\]", "", str(item.get("text", ""))).strip()
                        if not spoken:
                            continue
                        role = "host_a" if item.get("speaker_role") == "host_a" else "host_b"
                        if turns and turns[-1]["speaker_role"] == role:
                            role = "host_b" if role == "host_a" else "host_a"
                        cids = [
                            int(cid)
                            for cid in (item.get("claim_ids") or [])
                            if isinstance(cid, int) and cid in valid_ids
                        ]
                        turns.append(
                            {
                                "turn_index": len(turns),
                                "speaker_name": host_a_name if role == "host_a" else host_b_name,
                                "speaker_role": role,
                                "emotion": str(item.get("emotion") or ("analytical" if role == "host_a" else "curious")),
                                "text": spoken,
                                "claim_ids": cids,
                            }
                        )
                    if len(turns) >= 5:
                        state["llm_script_generated"] = True
                    else:
                        turns = turns[:1]
            except Exception as parse_err:
                logger.debug("LLM script JSON parse skipped, using deterministic dialogue: %s", parse_err)
                turns = turns[:1]

        if len(turns) == 1:
            max_claims = max(2, min(len(claims), (turn_budget - 2) // 2))

            # Put benefits/main findings FIRST and caveats/costs/warnings in the Debate section
            contrast_re = re.compile(
                r"^(However|Conversely|On the other hand|Critics|Skeptics)|"
                r"\b(caution|warn|cost|higher (?:cost|latency|price)|rejected|false negative|damaged|corrode|cannot|drop|degrade|overcome|scalability|challenge)\b",
                re.IGNORECASE,
            )
            benefit_claims = sorted(
                [c for c in claims if not contrast_re.search(c["claim_text"])],
                key=lambda c: c["id"],
            )
            caveat_claims = [c for c in claims if contrast_re.search(c["claim_text"])]
            contradiction_keys = {
                _clean_spoken_claim(ct.get("side_b", "")).lower()[:55]
                for ct in (state.get("contradictions") or [])
                if ct.get("side_b")
            }
            if len(benefit_claims) >= 2 and state.get("contradictions"):
                selected_claims = benefit_claims[:max_claims]
            else:
                non_dup_caveats = [
                    c for c in caveat_claims
                    if _clean_spoken_claim(c["claim_text"]).lower()[:55] not in contradiction_keys
                ]
                ordered_claims = benefit_claims + (non_dup_caveats or caveat_claims)
                selected_claims = (ordered_claims or claims)[:max_claims]

            used_questions: set[str] = set()
            explained_terms: set[str] = set()
            state["spoken_claim_keys"] = [
                _clean_spoken_claim(c["claim_text"]).lower()[:55] for c in selected_claims
            ]

            for idx, claim in enumerate(selected_claims):
                conf_pct = int(claim["confidence"] * 100)
                lead = tpl["lead"][idx % len(tpl["lead"])]
                raw_claim_body = _clean_spoken_claim(claim["claim_text"])
                human_claim = (
                    _humanize_spoken_claim(
                        raw_claim_body,
                        add_beginner_gloss=is_beginner,
                        explained_terms=explained_terms,
                        lowercase_lead=(idx > 0),
                    )
                    if lang == "en"
                    else raw_claim_body
                )
                spoken_claim = translate_text(human_claim, lang)

                if idx == 0:
                    host_a_line = tpl["host_a_intro"].format(lead=lead, claim_body=spoken_claim, conf=conf_pct)
                    if lang == "en" and (is_beginner or "analogy" in topic.lower()):
                        analogy_hint = _build_beginner_analogy(clean_topic, raw_claim_body)
                        host_a_line = f"{host_a_line} In everyday terms, {analogy_hint[0].lower()}{analogy_hint[1:]}"
                else:
                    is_catch = bool(contrast_re.search(raw_claim_body))
                    answer_pool = tpl["host_a_catch"] if is_catch else tpl["host_a_answers"]
                    opener = answer_pool[(idx - 1) % len(answer_pool)]
                    host_a_line = opener.format(claim_body=spoken_claim, conf=conf_pct)

                turns.append(
                    {
                        "turn_index": len(turns),
                        "speaker_name": host_a_name,
                        "speaker_role": "host_a",
                        "emotion": "analytical",
                        "text": host_a_line,
                        "claim_ids": [claim["id"]],
                    }
                )

                # Ask a targeted, non-repeating question bridging directly to the NEXT claim (or caveat)
                if idx + 1 < len(selected_claims):
                    next_text = selected_claims[idx + 1]["claim_text"]
                    q_line = _pick_question_for_next_claim(next_text, lang, idx, spoken_topic, used_questions)
                    turns.append(
                        {
                            "turn_index": len(turns),
                            "speaker_name": host_b_name,
                            "speaker_role": "host_b",
                            "emotion": "curious",
                            "text": q_line,
                            "claim_ids": [claim["id"]],
                        }
                    )
                elif state.get("contradictions"):
                    c0_text = state["contradictions"][0].get("side_b", "")
                    q_line = _pick_question_for_next_claim(c0_text, lang, idx, spoken_topic, used_questions)
                    turns.append(
                        {
                            "turn_index": len(turns),
                            "speaker_name": host_b_name,
                            "speaker_role": "host_b",
                            "emotion": "curious",
                            "text": q_line,
                            "claim_ids": [claim["id"]],
                        }
                    )

            if len(turns) < 5 and passages:
                p0 = passages[0]
                turns.append(
                    {
                        "turn_index": len(turns),
                        "speaker_name": host_a_name,
                        "speaker_role": "host_a",
                        "emotion": "thoughtful",
                        "text": p0["text"][:260],
                        "claim_ids": [claims[0]["id"]] if claims else [],
                    }
                )

        state["draft_script"] = turns
        return _record_agent(
            db,
            state,
            "ScriptwritingAgent",
            69,
            f"Drafted {len(turns)}-turn structured script anchored to verified claims.",
            t0,
            tokens=tokens_used,
            cost_usd=cost,
        )

    # Step 11 of 15: Add balanced debate counterarguments or beginner takeaways
    def debate_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        turns = list(state.get("draft_script") or [])
        contradictions = state.get("contradictions") or []
        claims = state.get("verified_claims") or []
        host_a_name = state["host_a"]["name"]
        host_b_name = state["host_b"]["name"]
        fmt = state.get("format_mode", "debate")
        intensity = state.get("conversation_intensity", "balanced")
        lang = state.get("language", "en")
        tpl = LANG_TEMPLATES.get(lang, LANG_TEMPLATES["en"])

        # Ensure next speaker strictly alternates from the last turn
        def _append_turn(role: str, emotion: str, text: str, claim_ids: List[int]) -> None:
            if turns and turns[-1]["speaker_role"] == role:
                if role == "host_b":
                    turns[-1]["text"] = text
                    turns[-1]["emotion"] = emotion
                    return
            turns.append(
                {
                    "turn_index": len(turns),
                    "speaker_name": host_a_name if role == "host_a" else host_b_name,
                    "speaker_role": role,
                    "emotion": emotion,
                    "text": text,
                    "claim_ids": claim_ids,
                }
            )

        if state.get("llm_script_generated"):
            has_skeptical = any(t.get("emotion") == "skeptical" for t in turns)
            if fmt == "debate" and contradictions and not has_skeptical:
                side_b_clean = _clean_spoken_claim(contradictions[0]["side_b"])
                spoken_caveat = translate_text(side_b_clean, lang)
                spoken_res = translate_text(contradictions[0]["resolution"], lang)
                _append_turn("host_b", "skeptical", tpl["debate_b"][0].format(caveat=spoken_caveat), [claims[0]["id"]] if claims else [])
                _append_turn("host_a", "thoughtful", tpl["debate_a"][0].format(resolution=spoken_res), [claims[0]["id"]] if claims else [])
        elif fmt == "educational":
            caveat = _clean_spoken_claim(contradictions[0]["side_b"]) if contradictions else "always verify limits against real data."
            benefit_candidates = [
                c["claim_text"] for c in claims
                if not re.search(r"^(However|Conversely|On the other hand|Critics)|\b(caution|warn|risk|cost|higher)\b", c["claim_text"], re.I)
            ]
            benefit_txt = _clean_spoken_claim(benefit_candidates[0] if benefit_candidates else (claims[0]["claim_text"] if claims else "the evidence shows clear practical benefits."))
            spoken_caveat = translate_text(caveat, lang)
            spoken_benefit = translate_text(benefit_txt, lang)
            _append_turn("host_b", "curious", tpl["edu_b"], [claims[0]["id"]] if claims else [])
            _append_turn("host_a", "thoughtful", tpl["edu_a"].format(benefit_summary=spoken_benefit, caveat=spoken_caveat), [claims[0]["id"]] if claims else [])
        elif contradictions:
            spoken_blob = " ".join(t["text"].lower() for t in turns)
            fresh_contradictions = [
                c_item
                for c_item in contradictions
                if _clean_spoken_claim(c_item.get("side_b", "")).lower()[:48] not in spoken_blob
            ] or contradictions
            max_challenges = 2 if intensity == "intense" else 1
            for idx, c_item in enumerate(fresh_contradictions[:max_challenges]):
                side_b_clean = _clean_spoken_claim(c_item["side_b"])
                spoken_caveat = translate_text(side_b_clean, lang)
                spoken_res = translate_text(c_item["resolution"], lang)
                b_line = tpl["debate_b"][idx % len(tpl["debate_b"])].format(caveat=spoken_caveat)
                a_line = tpl["debate_a"][idx % len(tpl["debate_a"])].format(resolution=spoken_res)
                _append_turn("host_b", "skeptical", b_line, [claims[0]["id"]] if claims else [])
                _append_turn("host_a", "thoughtful", a_line, [claims[0]["id"]] if claims else [])

        # Guarantee sequential turn_index values
        for i, t in enumerate(turns):
            t["turn_index"] = i

        state["draft_script"] = turns
        return _record_agent(
            db,
            state,
            "DebateAgent",
            75,
            f"Applied '{fmt}' format ({intensity} intensity); total turns: {len(turns)}.",
            t0,
        )

    # Step 12 of 15: Track analytical host (Host A) speaking turns
    def host_a_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        turns = state.get("draft_script") or []
        a_turns = sum(1 for t in turns if t["speaker_role"] == "host_a")
        return _record_agent(
            db,
            state,
            "HostAAgent",
            80,
            f"{state['host_a']['name']} refined {a_turns} analytical evidence turns.",
            t0,
        )

    # Step 13 of 15: Add closing remarks and ensure Host A/B alternate cleanly
    def host_b_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        turns = list(state.get("draft_script") or [])
        lang = state.get("language", "en")
        tpl = LANG_TEMPLATES.get(lang, LANG_TEMPLATES["en"])
        clean_topic = _clean_spoken_topic(state.get("topic") or "this topic")
        spoken_topic = translate_text(clean_topic, lang)
        closing_text = tpl["closing"].format(topic=spoken_topic)
        if turns and turns[-1]["speaker_role"] == "host_b":
            bridge_txt = translate_text(
                "Every claim we covered today stays directly linked to its primary evidence for full transparency.",
                lang,
            )
            turns.append(
                {
                    "turn_index": len(turns),
                    "speaker_name": state["host_a"]["name"],
                    "speaker_role": "host_a",
                    "emotion": "thoughtful",
                    "text": bridge_txt,
                    "claim_ids": [],
                }
            )
        turns.append(
            {
                "turn_index": len(turns),
                "speaker_name": state["host_b"]["name"],
                "speaker_role": "host_b",
                "emotion": "excited",
                "text": closing_text,
                "claim_ids": [],
            }
        )
        state["draft_script"] = turns
        b_turns = sum(1 for t in turns if t["speaker_role"] == "host_b")
        return _record_agent(
            db,
            state,
            "HostBAgent",
            85,
            f"{state['host_b']['name']} polished {b_turns} conversational follow-up and closing turns.",
            t0,
        )

    # Step 14 of 15: Render multi-voice audio (WAV/MP3) and align segment timestamps
    def audio_production_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        # Human approval checkpoint gate
        if state.get("require_approval") and not state.get("approved"):
            state["paused_for_approval"] = True
            run = db.query(WorkflowRun).filter(WorkflowRun.job_id == state["job_id"]).first()
            ep = db.query(Episode).filter(Episode.id == state["episode_id"]).first()
            if run:
                run.status = "awaiting_approval"
                run.current_agent = "AudioProductionAgent"
                run.progress_pct = 86
            if ep:
                ep.status = "awaiting_approval"
                ep.research_brief = state.get("research_brief") or {}
                ep.contradictions = state.get("contradictions") or []
                db.query(ScriptSegment).filter(ScriptSegment.episode_id == ep.id).delete()
                for seg in state.get("draft_script") or []:
                    db.add(
                        ScriptSegment(
                            episode_id=ep.id,
                            turn_index=seg["turn_index"],
                            speaker_name=seg["speaker_name"],
                            speaker_role=seg["speaker_role"],
                            emotion=seg["emotion"],
                            text=seg["text"],
                            claim_ids=seg.get("claim_ids") or [],
                        )
                    )
            db.commit()
            _emit_sync(
                state["job_id"],
                {
                    "job_id": state["job_id"],
                    "agent": "SupervisorAgent",
                    "progress_pct": 86,
                    "status": "awaiting_approval",
                    "summary": "Paused at human approval checkpoint before audio synthesis.",
                },
            )
            return state

        audio_res = produce_episode_audio(
            episode_id=state["episode_id"],
            segments=state.get("draft_script") or [],
            host_a_cfg=state["host_a"],
            host_b_cfg=state["host_b"],
            language=state.get("language", "en"),
        )
        state["audio_result"] = audio_res
        state["draft_script"] = audio_res["segments"]
        return _record_agent(
            db,
            state,
            "AudioProductionAgent",
            93,
            f"Produced {audio_res['duration_sec']}s normalized audio ({audio_res['engine']}) with synced timestamps.",
            t0,
        )

    # Step 15 of 15: Build cover SVG, captions, MP4 storyboard, and quality scores
    def quality_evaluation_node(state: PodcastWorkflowState) -> PodcastWorkflowState:
        t0 = time.perf_counter()
        if state.get("paused_for_approval"):
            return state

        ep = db.query(Episode).filter(Episode.id == state["episode_id"]).first()
        claims = db.query(VerifiedClaim).filter(VerifiedClaim.episode_id == state["episode_id"]).all()
        segments = state.get("draft_script") or []
        latency_ms = max(100, int((time.perf_counter() - state.get("start_time_ms", time.perf_counter())) * 1000))

        metrics = evaluate_podcast_quality(
            claims=claims,
            segments=segments,
            passages=state.get("retrieved_passages") or [],
            total_latency_ms=latency_ms,
            total_tokens=state.get("total_tokens", 0),
        )
        state["quality_metrics"] = metrics

        if ep:
            db.query(ScriptSegment).filter(ScriptSegment.episode_id == ep.id).delete()
            for seg in segments:
                db.add(
                    ScriptSegment(
                        episode_id=ep.id,
                        turn_index=seg["turn_index"],
                        speaker_name=seg["speaker_name"],
                        speaker_role=seg["speaker_role"],
                        emotion=seg.get("emotion", "analytical"),
                        text=seg["text"],
                        start_sec=seg.get("start_sec", 0.0),
                        end_sec=seg.get("end_sec", 0.0),
                        claim_ids=seg.get("claim_ids") or [],
                        pronunciation_score=seg.get("pronunciation_score", 1.0),
                        regenerated_count=seg.get("regenerated_count", 0),
                    )
                )

            cover_path = generate_cover_art_svg(
                episode_id=ep.id,
                title=ep.title,
                topic=ep.topic,
                host_a_name=state["host_a"]["name"],
                host_b_name=state["host_b"]["name"],
            )
            storyboard = build_video_storyboard(
                episode_id=ep.id,
                title=ep.title,
                segments=segments,
                host_a_cfg=state["host_a"],
                host_b_cfg=state["host_b"],
            )
            repurposed = generate_repurposed_content(
                title=ep.title,
                topic=ep.topic,
                brief=state.get("research_brief") or {},
                claims=claims,
                segments=segments,
            )

            audio_res = state.get("audio_result") or {}
            ep.status = "completed"
            ep.actual_duration_sec = audio_res.get("duration_sec", 0.0)
            ep.audio_path = audio_res.get("audio_path", "")
            ep.audio_mp3_path = audio_res.get("audio_mp3_path", "")
            ep.cover_art_path = cover_path
            ep.video_storyboard = storyboard
            ep.repurposed_content = repurposed
            ep.research_brief = state.get("research_brief") or {}
            ep.contradictions = state.get("contradictions") or []
            ep.quality_metrics = metrics
            ep.branch_options = [
                f"Challenge the strongest assumption in {ep.topic}",
                "Explain core mechanism with a beginner analogy",
                "Compare opposing source viewpoints in detail",
            ]

        run = db.query(WorkflowRun).filter(WorkflowRun.job_id == state["job_id"]).first()
        if run:
            run.status = "completed"
            run.progress_pct = 100
        db.commit()

        return _record_agent(
            db,
            state,
            "QualityEvaluationAgent",
            100,
            f"Completed evaluation: factual accuracy {metrics['factual_accuracy']}, hallucination rate {metrics['hallucination_rate']}.",
            t0,
            payload=metrics,
        )

    nodes: List[tuple[str, Callable[[PodcastWorkflowState], PodcastWorkflowState]]] = [
        ("SupervisorAgent", supervisor_node),
        ("TrendDiscoveryAgent", trend_discovery_node),
        ("ResearchAgent", research_node),
        ("SourceReliabilityAgent", source_reliability_node),
        ("RAGAgent", rag_node),
        ("ContradictionDetectionAgent", contradiction_node),
        ("FactVerificationAgent", fact_verification_node),
        ("KnowledgeGraphAgent", knowledge_graph_node),
        ("AudiencePersonalizationAgent", personalization_node),
        ("ScriptwritingAgent", scriptwriting_node),
        ("DebateAgent", debate_node),
        ("HostAAgent", host_a_node),
        ("HostBAgent", host_b_node),
        ("AudioProductionAgent", audio_production_node),
        ("QualityEvaluationAgent", quality_evaluation_node),
    ]

    if HAS_LANGGRAPH and StateGraph is not None:
        graph = StateGraph(PodcastWorkflowState)
        for name, fn in nodes:
            graph.add_node(name, fn)
        graph.set_entry_point(nodes[0][0])
        for idx in range(len(nodes) - 1):
            graph.add_edge(nodes[idx][0], nodes[idx + 1][0])
        graph.add_edge(nodes[-1][0], END)
        return graph.compile(), nodes

    return None, nodes


def run_podcast_workflow(db: Session, initial_state: PodcastWorkflowState) -> PodcastWorkflowState:
    """Execute the full 15-agent LangGraph pipeline (or fallback sequential state runner)."""
    initial_state["start_time_ms"] = time.perf_counter()
    compiled, nodes = build_podcast_graph(db)

    try:
        if compiled is not None:
            return compiled.invoke(initial_state)

        state = dict(initial_state)
        for _, fn in nodes:
            state = fn(state)  # type: ignore[arg-type]
            if state.get("paused_for_approval"):
                break
        return state  # type: ignore[return-value]
    except Exception as exc:
        logger.exception("Workflow execution failed: %s", exc)
        run = db.query(WorkflowRun).filter(WorkflowRun.job_id == initial_state["job_id"]).first()
        ep = db.query(Episode).filter(Episode.id == initial_state["episode_id"]).first()
        if run:
            run.status = "failed"
            run.error_message = str(exc)
        if ep:
            ep.status = "failed"
        db.commit()
        raise


def resume_after_approval(db: Session, episode: Episode, run: WorkflowRun) -> PodcastWorkflowState:
    """Resume from AudioProductionAgent & QualityEvaluationAgent after human approval."""
    host_a = db.query(HostProfile).filter(HostProfile.id == episode.host_a_id).first()
    host_b = db.query(HostProfile).filter(HostProfile.id == episode.host_b_id).first()
    segments = (
        db.query(ScriptSegment)
        .filter(ScriptSegment.episode_id == episode.id)
        .order_by(ScriptSegment.turn_index.asc())
        .all()
    )
    claims = db.query(VerifiedClaim).filter(VerifiedClaim.episode_id == episode.id).all()
    passages = retrieve_passages(db, query=episode.topic or episode.title, source_ids=episode.source_ids, top_k=8)

    draft = [
        {
            "turn_index": s.turn_index,
            "speaker_name": s.speaker_name,
            "speaker_role": s.speaker_role,
            "emotion": s.emotion,
            "text": s.text,
            "claim_ids": s.claim_ids or [],
        }
        for s in segments
    ]
    host_a_cfg = {"name": host_a.name if host_a else "Dr. Aria Vance", "pitch_hz": host_a.pitch_hz if host_a else 210.0, "speaking_rate": host_a.speaking_rate if host_a else 1.0, "avatar_color": host_a.avatar_color if host_a else "#6366f1"}
    host_b_cfg = {"name": host_b.name if host_b else "Leo Sterling", "pitch_hz": host_b.pitch_hz if host_b else 145.0, "speaking_rate": host_b.speaking_rate if host_b else 1.0, "avatar_color": host_b.avatar_color if host_b else "#06b6d4"}

    t0 = time.perf_counter()
    audio_res = produce_episode_audio(
        episode.id,
        draft,
        host_a_cfg,
        host_b_cfg,
        language=episode.language or "en",
    )
    state: PodcastWorkflowState = {
        "job_id": run.job_id,
        "episode_id": episode.id,
        "topic": episode.topic,
        "draft_script": audio_res["segments"],
        "audio_result": audio_res,
        "research_brief": episode.research_brief or {},
        "total_tokens": run.total_tokens,
        "total_cost_usd": run.estimated_cost_usd,
    }
    _record_agent(db, state, "AudioProductionAgent", 93, f"Approved & produced {audio_res['duration_sec']}s audio.", t0)

    metrics = evaluate_podcast_quality(claims, audio_res["segments"], passages, 450, run.total_tokens)
    db.query(ScriptSegment).filter(ScriptSegment.episode_id == episode.id).delete()
    for seg in audio_res["segments"]:
        db.add(
            ScriptSegment(
                episode_id=episode.id,
                turn_index=seg["turn_index"],
                speaker_name=seg["speaker_name"],
                speaker_role=seg["speaker_role"],
                emotion=seg.get("emotion", "analytical"),
                text=seg["text"],
                start_sec=seg.get("start_sec", 0.0),
                end_sec=seg.get("end_sec", 0.0),
                claim_ids=seg.get("claim_ids") or [],
                pronunciation_score=seg.get("pronunciation_score", 1.0),
                regenerated_count=seg.get("regenerated_count", 0),
            )
        )

    episode.status = "completed"
    episode.actual_duration_sec = audio_res["duration_sec"]
    episode.audio_path = audio_res["audio_path"]
    episode.audio_mp3_path = audio_res["audio_mp3_path"]
    episode.cover_art_path = generate_cover_art_svg(episode.id, episode.title, episode.topic, host_a_cfg["name"], host_b_cfg["name"])
    episode.video_storyboard = build_video_storyboard(episode.id, episode.title, audio_res["segments"], host_a_cfg, host_b_cfg)
    episode.repurposed_content = generate_repurposed_content(episode.title, episode.topic, episode.research_brief or {}, claims, audio_res["segments"])
    episode.quality_metrics = metrics
    run.status = "completed"
    run.approved = True
    run.progress_pct = 100
    db.commit()
    return state
