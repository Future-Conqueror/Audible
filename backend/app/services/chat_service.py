"""Simple, human-friendly Podcast Chat Assistant with conversation memory and source grounding."""

import re
from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session

from app.core.security import sanitize_text
from app.db.models import ChatMessage, Episode, VerifiedClaim
from app.services.ingestion import STOPWORDS
from app.services.llm_provider import call_llm, translate_text
from app.services.rag import retrieve_passages

# Plain-English explanations for common technical terms
GLOSSARY = {
    "automation bias": "Automation bias happens when people trust an AI score too quickly without checking the original facts.",
    "false negative": "A false negative is when a strict rule rejects a right answer just because it used different words.",
    "false negatives": "False negatives happen when a strict check blocks a correct answer simply because the wording changed.",
    "latency": "Latency means the waiting time before you get a response.",
    "deterministic": "Deterministic checks use simple, predictable rules before calling an AI model.",
    "rag": "RAG means looking up facts from real documents before writing an answer.",
    "hallucination": "A hallucination is when AI makes up facts that are not in the source.",
    "perchlorate": "Perchlorates are toxic salts in Mars soil that must be washed out before growing plants.",
    "dendrite": "Dendrites are tiny needle-like crystals inside batteries that can crack or short-circuit them.",
    "pozzolana": "Pozzolana is volcanic ash that reacts with lime and seawater to seal cracks in concrete.",
}

SYNONYMS = [
    {"heal", "seal", "repair", "fix", "close"},
    {"fast", "quick", "speed", "time", "days", "minutes", "hours", "long"},
    {"cost", "price", "expensive", "cheap", "budget"},
    {"risk", "danger", "harm", "toxic", "unsafe", "problem", "limit", "limitation", "drawback", "critic"},
    {"gain", "benefit", "improve", "better", "boost", "reduce", "cut", "higher", "more"},
    {"why", "because", "reason", "cause", "since", "due", "create", "when"},
]

FILLER_WORDS = {
    "what", "explain", "simple", "terms", "give", "show", "about", "does", "were",
    "with", "this", "that", "from", "your", "tell", "episode", "study", "report",
    "still", "instead", "many", "much", "very", "everyday", "basic", "make", "more",
}


def _stem(word: str) -> str:
    w = word.lower()
    for suffix in ("ingly", "edly", "ation", "ments", "ing", "ies", "ied", "ers", "es", "ed", "ly", "s"):
        if len(w) > len(suffix) + 3 and w.endswith(suffix):
            return (w[:-3] + "y") if suffix == "ies" else w[: -len(suffix)]
    return w


def _expand_terms(terms: List[str]) -> set[str]:
    out = {_stem(t) for t in terms}
    for grp in SYNONYMS:
        stems = {_stem(g) for g in grp}
        if out & stems:
            out |= stems
    return out


def _query_keywords(text: str) -> List[str]:
    words = re.findall(r"\b[a-zA-Z0-9]{3,}\b", text.lower())
    return [w for w in words if w not in STOPWORDS and w not in FILLER_WORDS]


def _pick_best_sentences(query: str, passages: List[Dict[str, Any]], limit: int = 2) -> Tuple[List[str], int]:
    """Find the most relevant complete sentences from the episode sources."""
    raw_terms = _query_keywords(query)
    q_expanded = _expand_terms(raw_terms)
    q_exact = {_stem(t) for t in raw_terms}
    asks_why = bool(re.search(r"\b(why|how|cause|reason)\b", query, re.I))
    asks_num = bool(re.search(r"\b(percent|percentage|exact|much|many|fast|long|time|cost|rate|gain|error|minutes|days)\b", query, re.I))

    scored: List[Tuple[int, int, str]] = []
    seen = set()

    for p in passages:
        for raw in re.split(r"(?<=[.!?])\s+", p["text"]):
            sent = raw.strip()
            if len(sent.split()) < 5:
                continue
            key = sent.lower()[:75]
            if key in seen:
                continue
            seen.add(key)

            s_words = re.findall(r"\b[a-zA-Z0-9]{3,}\b", sent.lower())
            s_stems = {_stem(w) for w in s_words}

            exact_hits = len(q_exact & s_stems)
            syn_hits = len(q_expanded & s_stems)
            bonus = 0
            if asks_num and re.search(r"\d+%|\d+(?:\.\d+)?x\b|\b\d+\s*(?:to\s*\d+\s*)?(?:days|minutes|hours|years|percent|seconds)", sent, re.I):
                bonus += 2
            if asks_why and re.search(r"\b(because|when|since|due to|created|replaces|whereas|cannot)\b", sent, re.I):
                bonus += 1

            scored.append((exact_hits, (exact_hits * 3) + syn_hits + bonus, sent))

    scored.sort(key=lambda item: (item[0], item[1]), reverse=True)
    max_exact = scored[0][0] if scored else 0
    chosen = [s for _, total, s in scored[:limit] if total > 0]
    if not chosen and scored:
        chosen = [scored[0][2]]
    return chosen, max_exact


def _clean_title(title: str) -> str:
    return re.sub(r"^(Research Input:|Research Brief Input:)\s*", "", title).strip()


def _make_conversational(sent: str) -> str:
    text = re.sub(
        r"^(However|Conversely|On the other hand|Furthermore|Additionally|Meanwhile)\s*,?\s*",
        "",
        sent.strip(),
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\bFurthermore,\s*", "Also, ", text)
    text = re.sub(r"\bAdditionally,\s*", "On top of that, ", text)
    text = re.sub(r"\bConversely,\s*", "On the flip side, ", text)
    text = re.sub(r"\bHowever,\s*", "But ", text)
    if text:
        text = text[0].upper() + text[1:]
    return text.strip()


def _pick_mechanism_sentences(passages: List[Dict[str, Any]]) -> List[str]:
    """Pick sentences explaining how the core mechanism works (avoiding opposing caveats)."""
    candidates: List[Tuple[int, str]] = []
    for p in passages:
        for raw in re.split(r"(?<=[.!?])\s+", p["text"]):
            s = raw.strip()
            if len(s.split()) < 6:
                continue
            if re.search(r"^(However|Conversely|On the other hand|Critics|Skeptics)", s, re.I):
                continue
            score = 0
            if re.search(r"\b(when|created|react|recrystall|replac|mix|combine|process|mechanism|works|filter|verify|retriev)\b", s, re.I):
                score += 3
            if re.search(r"\b(because|which|enabling|allowing|by)\b", s, re.I):
                score += 1
            candidates.append((score, s))
    candidates.sort(key=lambda item: item[0], reverse=True)
    return [s for _, s in candidates[:2]]


def _build_beginner_analogy(topic: str, mechanism_text: str) -> str:
    """Create a plain everyday analogy matched to the core mechanism in the text."""
    low = f"{topic} {mechanism_text}".lower()
    if any(w in low for w in ("fusion", "fission", "nuclei", "nucleus", "plasma", "deuterium", "tritium", "reactor", "atom")):
        return "Think of fusion like squeezing two tiny magnetic marbles together so hard they snap into one—and that tiny sliver of leftover mass bursts out as pure heat and light."
    if any(w in low for w in ("telescope", "webb", "hubble", "infrared", "galaxy", "galaxies", "exoplanet", "big bang", "observatory")):
        return "Think of it like night-vision goggles for space—infrared sensors see straight through dusty clouds to catch faint light from the earliest galaxies."
    if any(w in low for w in ("quantum", "qubit", "superposition", "entanglement")):
        return "Think of a regular computer bit like a coin lying flat as heads or tails, while a qubit is like a spinning coin exploring both possibilities until you check it."
    if any(w in low for w in ("crispr", "genome", "dna", "gene editing", "genetic")):
        return "Think of CRISPR like find-and-replace in a word processor—except instead of editing letters on a screen, scientists target and update specific DNA instructions."
    if any(w in low for w in ("crack", "concrete", "lime", "seawater", "seal", "heal")):
        return "Think of it like tiny self-sealing repair capsules baked straight into a wall—whenever seawater leaks into a crack, those capsules wake up and fill the gap automatically."
    if any(w in low for w in ("battery", "electrolyte", "charging", "lfp", "ev", "dendrite")):
        return "Think of it like swapping a fragile liquid pouch inside a phone battery for a sturdy solid tile—it stores more energy in less room and resists overheating."
    if any(w in low for w in ("latency", "verification", "rag", "clinical", "agent", "filter", "hallucination")):
        return "Think of it like airport security: a fast scanner clears obvious travelers in seconds, and only tricky cases get pulled aside for a deep manual check."
    if any(w in low for w in ("caffeine", "sleep", "adenosine", "half-life")):
        return "Think of caffeine like putting a temporary cover over your brain's 'I'm tired' warning light—the tiredness still builds up underneath and hits once the cover wears off."
    if any(w in low for w in ("mars", "perchlorate", "soil", "aquapon", "hydropon", "crop", "farming")):
        return "Think of it like rinsing salt off a sponge and feeding plants liquid nutrients directly—you skip bad dirt and recycle every drop of water."
    return "Think of it like zooming past the textbook jargon to see the real cause-and-effect underneath—one key change in how the parts behave drives the entire result."


def answer_episode_question(
    db: Session,
    episode: Episode,
    user_message: str,
    mode: str = "qa",
    user_id: Optional[int] = None,
) -> Dict[str, Any]:
    """Answer listener questions naturally using episode sources and recent chat history."""
    clean_q = sanitize_text(user_message, 2000)

    # Read recent chat history before saving the new message so follow-ups ("Why?", "Tell me more") keep context
    history = (
        db.query(ChatMessage)
        .filter(ChatMessage.episode_id == episode.id)
        .order_by(ChatMessage.id.desc())
        .limit(4)
        .all()
    )

    db.add(
        ChatMessage(
            episode_id=episode.id,
            user_id=user_id,
            role="user",
            content=clean_q,
            branch_topic=mode,
        )
    )
    db.commit()

    # If the user asks a short follow-up like "Why?" or "Explain that more", reuse context from previous turn
    search_query = clean_q
    if len(_query_keywords(clean_q)) <= 1 and history:
        prev_context = " ".join(m.content[:120] for m in history[:2])
        search_query = f"{clean_q} {prev_context}"

    passages = retrieve_passages(db, query=search_query, source_ids=episode.source_ids or None, top_k=6)
    claims = db.query(VerifiedClaim).filter(VerifiedClaim.episode_id == episode.id).all()

    citations: List[Dict[str, Any]] = []
    seen_sources = set()
    for p in passages:
        if p["source_id"] not in seen_sources:
            seen_sources.add(p["source_id"])
            citations.append(
                {
                    "source_id": p["source_id"],
                    "source_title": _clean_title(p["source_title"]),
                    "quote": p["text"][:240],
                    "published_at": p.get("published_at") or "Verified Source",
                    "score": p["score"],
                }
            )
        if len(citations) >= 3:
            break

    evidence_text = "\n".join(f"- [{_clean_title(p['source_title'])}] {p['text'][:350]}" for p in passages)
    llm_resp = call_llm(
        prompt=(
            f"Episode / Lesson: {episode.title}\nTutor Mode: {mode}\nStudent Question: {clean_q}\n\n"
            f"Source Evidence:\n{evidence_text}\n\n"
            "Reply like a warm, patient Personal AI Tutor helping a student understand the topic clearly. "
            "Break concepts down step-by-step in simple everyday language using ONLY the source evidence. "
            "If the sources don't answer the question, say so honestly and guide them back to what is covered."
        ),
        system_prompt="You are Audible's Personal AI Tutor. Explain ideas clearly, resolve student doubts directly, and never invent facts outside the provided evidence.",
    )

    if llm_resp:
        answer = llm_resp.text
    else:
        matched_sents, max_exact = _pick_best_sentences(search_query, passages, limit=2)
        q_terms = _query_keywords(search_query)
        src_name = _clean_title(passages[0]["source_title"]) if passages else "our sources"

        lang = (episode.language or "en").lower()
        low_q = clean_q.lower()
        if re.search(r"\b(hindi|mein|batao|samjhao|kya)\b", low_q):
            lang = "hi"
        elif re.search(r"\b(gujarati|samjavo|kaho|su)\b", low_q):
            lang = "gu"

        has_glossary = any(term in low_q for term in GLOSSARY)
        asks_analogy = mode == "analogy" or bool(re.search(r"\b(analogy|core mechanism|how (?:does|do) (?:it|this) work)\b", low_q))
        asks_compare_views = bool(re.search(r"\b(opposing.*viewpoint|compare.*viewpoint|both sides)\b", low_q))
        asks_overview = bool(
            re.search(
                r"\b(context|summary|summarize|overview|takeaway|beginner|why use|what will we get|what do we get)\b"
                r"|what is (?:this|it)(?: all)? about",
                low_q,
            )
        ) and not asks_analogy
        last_assistant = next((m for m in history if m.role == "assistant"), None)
        answering_quiz = bool(
            last_assistant
            and last_assistant.branch_topic == "quiz_me"
            and re.match(r"^\s*(?:option\s*)?([abc])\b", low_q)
        )

        if mode == "tutor_explain":
            mech_sents = _pick_mechanism_sentences(passages) or matched_sents
            mech_text = " ".join(_make_conversational(s) for s in mech_sents) or episode.topic
            thesis = (episode.research_brief or {}).get("core_thesis") or _make_conversational(matched_sents[0]) if matched_sents else episode.topic
            analogy = _build_beginner_analogy(episode.topic, mech_text)
            contr = (episode.contradictions or [{}])[0]
            caveat = _make_conversational(contr.get("side_b", "")) if contr.get("side_b") else ""
            if lang == "hi":
                answer = (
                    f"आइए '{translate_text(episode.topic, 'hi')}' को आसान चरणों में समझें:\n\n"
                    f"1. मुख्य विचार: {translate_text(thesis, 'hi')}\n"
                    f"2. यह कैसे काम करता है: {translate_text(mech_text, 'hi')}\n"
                    f"3. सरल उदाहरण: {translate_text(analogy, 'hi')}"
                    + (f"\n4. ध्यान देने योग्य सीमा: {translate_text(caveat, 'hi')}" if caveat else "")
                    + "\n\nकोई भी संदेह हो तो पूछें, या अपनी समझ जांचने के लिए 'Quiz Me' दबाएं!"
                )
            elif lang == "gu":
                answer = (
                    f"ચાલો '{translate_text(episode.topic, 'gu')}' ને સરળ પગલાંમાં સમજીએ:\n\n"
                    f"1. મુખ્ય વિચાર: {translate_text(thesis, 'gu')}\n"
                    f"2. તે કેવી રીતે કામ કરે છે: {translate_text(mech_text, 'gu')}\n"
                    f"3. સરળ ઉદાહરણ: {translate_text(analogy, 'gu')}"
                    + (f"\n4. ધ્યાનમાં રાખવાની મર્યાદા: {translate_text(caveat, 'gu')}" if caveat else "")
                    + "\n\nકોઈ પણ પ્રશ્ન હોય તો પૂછો, અથવા પ્રેક્ટિસ માટે 'Quiz Me' દબાવો!"
                )
            else:
                answer = (
                    f"Let's walk through **{episode.topic}** step by step:\n\n"
                    f"1. **The Big Idea:** {thesis}\n"
                    f"2. **How It Works:** {mech_text}\n"
                    f"3. **Everyday Analogy:** {analogy}\n"
                    + (f"4. **Watch Out / Trade-off:** {caveat}\n" if caveat else "")
                    + "\nTell me which part you'd like me to clarify, or click **Quiz Me** to test your understanding!"
                )

        elif answering_quiz:
            choice = re.match(r"^\s*(?:option\s*)?([abc])\b", low_q).group(1).upper()
            quiz_count = sum(1 for m in history if m.role == "assistant" and m.branch_topic == "quiz_me")
            claim_idx = max(0, quiz_count - 1) % len(claims) if claims else 0
            key_fact = (
                _make_conversational(claims[claim_idx].claim_text)
                if claims
                else (_make_conversational(matched_sents[0]) if matched_sents else episode.topic)
            )
            if choice == "A":
                if lang == "hi":
                    answer = f"बिल्कुल सही! विकल्प A सही उत्तर है।\n\nस्पष्टीकरण: {translate_text(key_fact, 'hi')}"
                elif lang == "gu":
                    answer = f"બિલકુલ સાચું! વિકલ્પ A સાચો જવાબ છે.\n\nસમજૂતી: {translate_text(key_fact, 'gu')}"
                else:
                    answer = (
                        f"Spot on — **Option A** is correct!\n\n"
                        f"**Why:** {key_fact}\n\n"
                        "Want another question or would you like to ask a follow-up doubt?"
                    )
            else:
                if lang == "hi":
                    answer = f"अच्छा प्रयास! सही उत्तर विकल्प A है।\n\nस्रोत के अनुसार: {translate_text(key_fact, 'hi')}"
                elif lang == "gu":
                    answer = f"સારો પ્રયાસ! સાચો જવાબ વિકલ્પ A છે.\n\nસ્ત્રોત મુજબ: {translate_text(key_fact, 'gu')}"
                else:
                    answer = (
                        f"Good try! Looking back at the lesson evidence, **Option A** is actually the right answer.\n\n"
                        f"**Here's why:** {key_fact}\n\n"
                        "Feel free to ask me to explain that concept again in simpler words!"
                    )

        elif mode == "quiz_me":
            quiz_count = sum(1 for m in history if m.role == "assistant" and m.branch_topic == "quiz_me")
            claim_idx = quiz_count % len(claims) if claims else 0
            key_fact = (
                _make_conversational(claims[claim_idx].claim_text)
                if claims
                else (_make_conversational(matched_sents[0]) if matched_sents else episode.topic)
            )
            if lang == "hi":
                answer = (
                    f"त्वरित अभ्यास प्रश्न ({translate_text(episode.topic, 'hi')}):\n\n"
                    f"स्रोत के अनुसार इनमें से कौन-सा कथन सही है?\n"
                    f"A) {translate_text(key_fact, 'hi')}\n"
                    f"B) स्रोत में इसका कोई भी प्रमाण या प्रभाव नहीं मिला।\n"
                    f"C) अध्ययन ने इसके विपरीत बिना किसी सीमा के परिणाम बताए।\n\n"
                    "उत्तर जांचने के लिए A, B या C लिखकर भेजें!"
                )
            elif lang == "gu":
                answer = (
                    f"ઝડપી પ્રેક્ટિસ પ્રશ્ન ({translate_text(episode.topic, 'gu')}):\n\n"
                    f"સ્ત્રોત મુજબ નીચેનામાંથી કયું વિધાન સાચું છે?\n"
                    f"A) {translate_text(key_fact, 'gu')}\n"
                    f"B) સ્ત્રોતમાં આ અંગે કોઈ પુરાવો કે અસર નોંધાઈ નથી.\n"
                    f"C) અભ્યાસમાં કોઈપણ મર્યાદા વિના ઊલટું પરિણામ જોવા મળ્યું.\n\n"
                    "જવાબ તપાસવા માટે A, B અથવા C મોકલો!"
                )
            else:
                answer = (
                    f"**Quick Understanding Check ({episode.topic})**\n\n"
                    "Based on the lesson sources, which statement is accurate?\n"
                    f"**A)** {key_fact}\n"
                    "**B)** The sources reported zero measurable evidence or impact.\n"
                    "**C)** The study concluded this topic has no trade-offs or limitations at all.\n\n"
                    "Reply with **A**, **B**, or **C** and I'll check your answer!"
                )

        elif mode == "compare_previous":
            prev_ep = (
                db.query(Episode)
                .filter(Episode.id < episode.id, Episode.status == "completed", Episode.title != episode.title)
                .order_by(Episode.id.desc())
                .first()
            ) or (
                db.query(Episode)
                .filter(Episode.id < episode.id, Episode.status == "completed")
                .order_by(Episode.id.desc())
                .first()
            )
            if prev_ep:
                curr_thesis = (episode.research_brief or {}).get("core_thesis", episode.topic)
                prev_thesis = (prev_ep.research_brief or {}).get("core_thesis", prev_ep.topic)
                if lang == "hi":
                    answer = (
                        f"इस एपिसोड और पिछले एपिसोड की तुलना देखें:\n\n"
                        f"• अभी का एपिसोड (#{episode.id}): {translate_text(curr_thesis, 'hi')}\n"
                        f"• पिछला एपिसोड (#{prev_ep.id}): {translate_text(prev_thesis, 'hi')}"
                    )
                elif lang == "gu":
                    answer = (
                        f"આ એપિસોડ અને અગાઉના એપિસોડની સરખામણી:\n\n"
                        f"• હાલનો એપિસોડ (#{episode.id}): {translate_text(curr_thesis, 'gu')}\n"
                        f"• અગાઉનો એપિસોડ (#{prev_ep.id}): {translate_text(prev_thesis, 'gu')}"
                    )
                else:
                    answer = (
                        f"Here is how this episode compares to your previous one:\n\n"
                        f"• This Episode (#{episode.id}): {curr_thesis}\n"
                        f"• Previous Episode (#{prev_ep.id}): {prev_thesis}"
                    )
            else:
                answer = "There is no earlier episode in your library yet to compare against."

        elif asks_analogy:
            mech_sents = _pick_mechanism_sentences(passages) or matched_sents
            mech_text = " ".join(_make_conversational(s) for s in mech_sents)
            analogy = _build_beginner_analogy(episode.topic, mech_text)
            if lang in {"hi", "gu"}:
                tr_a = translate_text(analogy, lang)
                tr_m = translate_text(mech_text, lang)
                lbl = "सरल उदाहरण से समझें:" if lang == "hi" else "સરળ ઉદાહરણથી સમજો:"
                lbl_how = "स्रोत के अनुसार यह ऐसे काम करता है:" if lang == "hi" else "મૂળ માહિતી મુજબ આ રીતે કામ કરે છે:"
                answer = f"{lbl} {tr_a}\n\n{lbl_how} {tr_m}"
            else:
                answer = f"Simple analogy: {analogy}\n\nHow it works in this source: {mech_text}"

        elif asks_compare_views:
            benefit_sents = _pick_mechanism_sentences(passages) or matched_sents
            pro_txt = _make_conversational(benefit_sents[0]) if benefit_sents else episode.topic
            contr = (episode.contradictions or [{}])[0]
            con_txt = _make_conversational(contr.get("side_b", "")) if contr.get("side_b") else ""
            if lang in {"hi", "gu"}:
                p_tr = translate_text(pro_txt, lang)
                c_tr = translate_text(con_txt, lang) if con_txt else ""
                answer = f"• {p_tr}" + (f"\n• {c_tr}" if c_tr else "")
            else:
                answer = (
                    f"Here are both sides side by side:\n\n"
                    f"• Main case / advantage: {pro_txt}\n"
                    + (f"• Counterpoint / trade-off: {con_txt}" if con_txt else "")
                )

        elif asks_overview and mode in ("qa", "simplify"):
            # Give a clear beginner-friendly overview of what the episode is about, why it matters, and the main catch
            benefit_sents = [
                s for p in passages for s in re.split(r"(?<=[.!?])\s+", p["text"])
                if len(s.split()) >= 6 and not re.search(r"^(However|Conversely|On the other hand|Critics)", s.strip(), re.I)
            ]
            main_benefit = _make_conversational(benefit_sents[0]) if benefit_sents else (episode.research_brief or {}).get("core_thesis", episode.topic)
            contr = (episode.contradictions or [{}])[0]
            main_catch = _make_conversational(contr.get("side_b", "")) if contr.get("side_b") else ""
            if lang == "hi":
                b_hi = translate_text(main_benefit, "hi")
                c_hi = translate_text(main_catch, "hi") if main_catch else ""
                answer = f"आसान सारांश ({translate_text(episode.topic, 'hi')}):\n\n• मुख्य लाभ: {b_hi}" + (f"\n• ध्यान देने योग्य सीमा: {c_hi}" if c_hi else "")
            elif lang == "gu":
                b_gu = translate_text(main_benefit, "gu")
                c_gu = translate_text(main_catch, "gu") if main_catch else ""
                answer = f"સરળ સારાંશ ({translate_text(episode.topic, 'gu')}):\n\n• મુખ્ય ફાયદો: {b_gu}" + (f"\n• ધ્યાનમાં રાખવાની મર્યાદા: {c_gu}" if c_gu else "")
            else:
                answer = (
                    f"Here is the simple breakdown of {episode.topic}:\n\n"
                    f"• Why it matters / Main benefit: {main_benefit}\n"
                    + (f"• Main catch / Limit: {main_catch}\n" if main_catch else "")
                    + "\nAsk any specific question if you want numbers, examples, or the other side of the debate!"
                )

        elif not passages or (len(q_terms) >= 2 and max_exact == 0 and (mode == "qa" or (mode == "simplify" and not has_glossary))):
            topics_hint = ", ".join((episode.research_brief or {}).get("key_entities", [])[:4]) or episode.topic
            if lang == "hi":
                answer = (
                    f"इस एपिसोड के स्रोतों में '{clean_q}' का कोई सबूत नहीं है। "
                    f"मैं बिना सबूत के अंदाजा नहीं लगाऊंगा। आप {translate_text(topics_hint, 'hi')} के बारे में पूछ सकते हैं।"
                )
            elif lang == "gu":
                answer = (
                    f"આ એપિસોડના સ્ત્રોતોમાં '{clean_q}' નો કોઈ પુરાવો નથી. "
                    f"પુરાવા વગર હું અંદાજ લગાવીશ નહીં. તમે {translate_text(topics_hint, 'gu')} વિશે પૂછી શકો છો."
                )
            else:
                answer = (
                    f"The sources in this episode don't cover '{clean_q}'. "
                    f"I won't guess numbers that aren't in the text—feel free to ask about {topics_hint}, or upload another source."
                )
            citations = []

        elif mode == "simplify" or (mode == "qa" and re.search(r"\b(simple|simply|everyday|explain)\b", low_q)):
            glossary_hits = [desc for term, desc in GLOSSARY.items() if term in low_q]
            glossary = " ".join(glossary_hits[:2])
            plain_ev = " ".join(_make_conversational(s) for s in matched_sents)
            if lang in {"hi", "gu"}:
                tr_g = translate_text(glossary, lang) if glossary else ""
                tr_e = translate_text(plain_ev, lang)
                prefix = "सरल शब्दों में समझें:" if lang == "hi" else "સરળ શબ્દોમાં:"
                answer = f"{prefix} {tr_g + ' ' if tr_g else ''}\n\n{tr_e}"
            elif glossary:
                if max_exact > 0:
                    answer = f"In simple words: {glossary}\n\nIn this study: {plain_ev}"
                else:
                    answer = f"In simple words: {glossary}\n\n(Note: this episode mainly focuses on {episode.topic}.)"
                    citations = []
            else:
                answer = f"Put simply: {plain_ev}"

        elif mode == "opposing_view":
            crit_sents, crit_hits = _pick_best_sentences(f"{search_query} risk limitation caveat problem", passages, limit=2)
            contr = (episode.contradictions or [{}])[0]
            caveat = " ".join(_make_conversational(s) for s in crit_sents) if crit_hits > 0 else _make_conversational(
                contr.get("side_b") or " ".join(matched_sents)
            )
            resolution = contr.get("resolution") or "Balancing the benefits against these limits gives the clearest picture."
            if lang in {"hi", "gu"}:
                lbl = "दूसरा पक्ष और सीमाएं:" if lang == "hi" else "બીજું પાસું અને મર્યાદા:"
                answer = f"{lbl} {translate_text(caveat, lang)}\n\n{translate_text(resolution, lang)}"
            else:
                answer = f"Looking at the other side of this:\n\n{caveat}\n\nBottom line: {resolution}"

        elif mode == "branch":
            plain_ev = " ".join(_make_conversational(s) for s in matched_sents)
            if lang in {"hi", "gu"}:
                answer = translate_text(plain_ev, lang)
            else:
                answer = f"Good angle to explore! Here is what we found:\n\n{plain_ev}\n\nClick 'Generate Follow-Up Episode' below if you want a full 5-minute episode on this."

        else:
            plain_ev = " ".join(_make_conversational(s) for s in matched_sents)
            if lang == "hi":
                answer = f"'{translate_text(src_name, 'hi')}' के अनुसार: {translate_text(plain_ev, 'hi')}"
            elif lang == "gu":
                answer = f"'{translate_text(src_name, 'gu')}' મુજબ: {translate_text(plain_ev, 'gu')}"
            else:
                answer = f"Sure! Based on what we read: {plain_ev}"

    assistant_msg = ChatMessage(
        episode_id=episode.id,
        user_id=user_id,
        role="assistant",
        content=answer,
        citations=citations,
        branch_topic=mode,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(assistant_msg)

    return {
        "id": assistant_msg.id,
        "role": "assistant",
        "content": answer,
        "citations": citations,
        "mode": mode,
        "created_at": assistant_msg.created_at,
    }


def generate_personalized_micro_quiz(
    db: Session,
    episode: Episode,
    user: Optional[Any] = None,
) -> Dict[str, Any]:
    """Build a personalized 3-4 question conceptual micro-quiz grounded in episode claims and passages."""
    level = (getattr(user, "learning_level", None) or episode.difficulty_level or "intermediate").lower()
    lang = (episode.language or "en").lower()
    claims = db.query(VerifiedClaim).filter(VerifiedClaim.episode_id == episode.id).order_by(VerifiedClaim.id.asc()).all()
    passages = retrieve_passages(db, query=episode.topic or episode.title, source_ids=episode.source_ids or None, top_k=6)
    contradictions = episode.contradictions or []
    thesis = _make_conversational((episode.research_brief or {}).get("core_thesis") or episode.topic)

    def _tr(text: str) -> str:
        if lang in {"hi", "gu"} and text:
            return translate_text(text, lang)
        return text

    def _rotate_options(correct_text: str, distractors: List[str], seed_idx: int) -> Tuple[List[Dict[str, str]], str]:
        keys = ["A", "B", "C", "D"]
        pos = (episode.id + seed_idx) % 4
        items = list(distractors[:3])
        items.insert(pos, correct_text)
        opts = [{"key": keys[i], "text": _tr(items[i])} for i in range(len(items))]
        return opts, keys[pos]

    questions: List[Dict[str, Any]] = []

    # Question 1: Core Concept / Main Finding
    q1_fact = _make_conversational(claims[0].claim_text) if claims else thesis
    q1_opts, q1_ans = _rotate_options(
        q1_fact,
        [
            f"The primary sources found no measurable connection or benefit regarding {episode.topic}.",
            f"The lesson concludes that {episode.topic} relies purely on unverified opinion without empirical data.",
            f"The study recommends abandoning {episode.topic} entirely due to zero practical value.",
        ],
        seed_idx=0,
    )
    questions.append(
        {
            "id": 1,
            "concept": "Core Concept",
            "difficulty": level,
            "question": _tr(f"Which core takeaway is directly supported by the lesson on {episode.topic}?"),
            "options": q1_opts,
            "correct_key": q1_ans,
            "explanation": _tr(f"The lesson evidence confirms: {q1_fact}"),
        }
    )

    # Question 2: How It Works / Mechanism or Secondary Evidence
    mech_sents = _pick_mechanism_sentences(passages)
    q2_fact = (
        _make_conversational(claims[1].claim_text)
        if len(claims) > 1
        else (_make_conversational(mech_sents[0]) if mech_sents else thesis)
    )
    if q2_fact.lower()[:40] == q1_fact.lower()[:40] and mech_sents:
        q2_fact = _make_conversational(mech_sents[0])
    q2_opts, q2_ans = _rotate_options(
        q2_fact,
        [
            "It operates strictly by guessing outputs without checking any underlying mechanism or evidence.",
            "It only works when all primary data and verification steps are skipped.",
            "The sources report that this mechanism cannot be measured or reproduced in practice.",
        ],
        seed_idx=1,
    )
    questions.append(
        {
            "id": 2,
            "concept": "Mechanism & Evidence",
            "difficulty": level,
            "question": _tr("How does the key mechanism or supporting finding work in practice?"),
            "options": q2_opts,
            "correct_key": q2_ans,
            "explanation": _tr(f"According to the source material: {q2_fact}"),
        }
    )

    # Question 3: Trade-off / Critical Limitation Check
    caveat_fact = ""
    if contradictions and contradictions[0].get("side_b"):
        caveat_fact = _make_conversational(contradictions[0]["side_b"])
    elif claims and claims[0].opposing_view:
        caveat_fact = _make_conversational(claims[0].opposing_view)
    else:
        caveat_fact = f"Applying {episode.topic} requires balancing practical constraints, cost, or latency trade-offs against its benefits."
    q3_opts, q3_ans = _rotate_options(
        caveat_fact,
        [
            "There are zero trade-offs, resource costs, or edge-case limitations mentioned anywhere.",
            "The approach automatically solves every edge case instantaneously with zero trade-offs.",
            "Critics argue it fails purely because the topic has never been studied.",
        ],
        seed_idx=2,
    )
    questions.append(
        {
            "id": 3,
            "concept": "Trade-offs & Limits",
            "difficulty": level,
            "question": _tr("What important limitation or trade-off should a learner watch out for?"),
            "options": q3_opts,
            "correct_key": q3_ans,
            "explanation": _tr(f"Key caveat highlighted in the lesson: {caveat_fact}"),
        }
    )

    # Question 4: Synthesis / Real-World Application (personalized by learning_level)
    analogy_hint = _build_beginner_analogy(episode.topic, q2_fact)
    if level == "beginner":
        q4_prompt = f"Which analogy or plain-English takeaway best matches {episode.topic}?"
        q4_correct = analogy_hint
        q4_expl = f"Think of it this way: {analogy_hint}"
    else:
        resolution_txt = (
            _make_conversational(contradictions[0].get("resolution", ""))
            if contradictions and contradictions[0].get("resolution")
            else thesis
        )
        q4_prompt = f"As a {level} learner, what is the strongest evidence-based conclusion to apply?"
        q4_correct = resolution_txt
        q4_expl = f"Synthesis from the lesson: {resolution_txt}"

    q4_opts, q4_ans = _rotate_options(
        q4_correct,
        [
            "Ignore source evidence and rely on whichever single-pass guess sounds fastest.",
            "Assume all trade-offs disappear automatically without measurement or calibration.",
            "Treat every claim as identical regardless of context, constraints, or verification.",
        ],
        seed_idx=3,
    )
    questions.append(
        {
            "id": 4,
            "concept": "Concept Application",
            "difficulty": level,
            "question": _tr(q4_prompt),
            "options": q4_opts,
            "correct_key": q4_ans,
            "explanation": _tr(q4_expl),
        }
    )

    return {
        "episode_id": episode.id,
        "topic": episode.topic,
        "learning_level": level,
        "language": lang,
        "questions": questions[:4],
    }
