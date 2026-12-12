"""Unit and integration test suite for Audible."""

import os
from pathlib import Path
import uuid

# Isolate automated pytest runs from the live user workspace DB
os.environ["DATABASE_URL"] = "sqlite:///./data/test_audible.db"

from fastapi.testclient import TestClient
import pytest

from app.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        login = c.post("/api/v1/auth/login", json={"username_or_email": "demo", "password": "demo123"})
        assert login.status_code == 200
        tok = login.json()["access_token"]
        c.headers.update({"Authorization": f"Bearer {tok}"})
        yield c


def test_health_and_unauthenticated_blocked(client: TestClient):
    with TestClient(app) as anon:
        res = anon.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

        for protected_path in (
            "/api/v1/episodes",
            "/api/v1/sources",
            "/api/v1/hosts",
            "/api/v1/workflows",
            "/api/v1/newsroom",
            "/api/v1/knowledge-graph",
            "/api/v1/analytics",
            "/api/v1/settings",
            "/api/v1/episodes/1/audio",
        ):
            assert anon.get(protected_path).status_code == 401, f"Expected 401 for {protected_path}"

    eps = client.get("/api/v1/episodes")
    assert eps.status_code == 200
    assert len(eps.json()) >= 1


def test_auth_sql_persistence_and_user_isolation(client: TestClient):
    from app.db.database import SessionLocal, normalize_database_url
    from app.db.models import AuditLog, Episode, SourceDocument, User

    assert normalize_database_url("postgres://u:p@host/db") == "postgresql+psycopg://u:p@host/db"
    assert normalize_database_url("postgresql://u:p@host/db?sslmode=require") == "postgresql+psycopg://u:p@host/db?sslmode=require"

    with TestClient(app) as anon:
        # Demo user cannot access admin routes
        demo_login = anon.post("/api/v1/auth/login", json={"username_or_email": "demo", "password": "demo123"})
        assert demo_login.status_code == 200
        demo_token = demo_login.json()["access_token"]
        assert anon.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {demo_token}"}).status_code == 403

        # Register a brand-new user and verify all SQL user fields + profile updates persist
        nonce = uuid.uuid4().hex[:8]
        reg = anon.post(
            "/api/v1/auth/register",
            json={
                "email": f"student_{nonce}@college.edu",
                "username": f"student_{nonce}",
                "password": "StrongPass123",
                "full_name": "Test Student",
                "learning_level": "beginner",
                "preferred_language": "en",
                "interests": ["RAG", "Databases"],
            },
        )
        assert reg.status_code == 201
        user_id = reg.json()["user"]["id"]
        user_tok = reg.json()["access_token"]
        user_headers = {"Authorization": f"Bearer {user_tok}"}

        prof = anon.patch(
            "/api/v1/auth/me",
            headers=user_headers,
            json={"full_name": "Updated Student", "learning_level": "expert", "interests": ["LangGraph", "SQL"]},
        )
        assert prof.status_code == 200
        assert prof.json()["full_name"] == "Updated Student"

        src = anon.post(
            "/api/v1/sources/ingest",
            headers=user_headers,
            json={"title": f"Student Private Note {nonce}", "source_type": "text", "raw_text": f"SQL persistence test {nonce} improves verification by 99%."},
        )
        assert src.status_code == 200
        src_id = src.json()["source"]["id"]

        # Verify SQL rows directly in database
        db = SessionLocal()
        try:
            u_row = db.query(User).filter(User.id == user_id).first()
            assert u_row is not None
            assert u_row.full_name == "Updated Student"
            assert u_row.learning_level == "expert"
            assert "LangGraph" in (u_row.interests or [])

            s_row = db.query(SourceDocument).filter(SourceDocument.id == src_id).first()
            assert s_row is not None and s_row.owner_id == user_id

            audits = db.query(AuditLog).filter(AuditLog.user_id == user_id).all()
            assert any(a.action == "user_register" for a in audits)
            assert any(a.action == "source_ingest" for a in audits)
        finally:
            db.close()

        # Other non-admin users (demo) cannot delete or read another user's private source
        assert client.delete(f"/api/v1/sources/{src_id}").status_code == 403
        assert anon.delete(f"/api/v1/sources/{src_id}", headers=user_headers).status_code == 200

    # Admin login unlocks governance overview
    with TestClient(app) as admin_client:
        admin_login = admin_client.post("/api/v1/auth/login", json={"username_or_email": "admin", "password": "admin123"})
        assert admin_login.status_code == 200
        admin_token = admin_login.json()["access_token"]
        allowed = admin_client.get("/api/v1/admin/overview", headers={"Authorization": f"Bearer {admin_token}"})
        assert allowed.status_code == 200
        assert len(allowed.json()["users"]) >= 2


def test_source_ingestion_and_deduplication(client: TestClient):
    nonce = uuid.uuid4().hex[:8]
    text = (
        f"Retrieval-augmented generation benchmark {nonce} reduces factual errors by 29% in clinical QA. "
        "However, poorly indexed vector stores increase retrieval latency by 45 milliseconds."
    )
    first = client.post(
        "/api/v1/sources/ingest",
        json={"title": f"Clinical RAG Benchmark {nonce}", "source_type": "text", "raw_text": text},
    )
    assert first.status_code == 200
    assert first.json()["duplicate_detected"] is False
    src_id = first.json()["source"]["id"]

    second = client.post(
        "/api/v1/sources/ingest",
        json={"title": "Clinical RAG Benchmark Copy", "source_type": "text", "raw_text": text},
    )
    assert second.status_code == 200
    assert second.json()["duplicate_detected"] is True
    assert second.json()["source"]["id"] == src_id

    cleanup = client.delete(f"/api/v1/sources/{src_id}")
    assert cleanup.status_code == 200


def test_full_15_agent_generation_and_traceability(client: TestClient):
    gen = client.post(
        "/api/v1/episodes/generate",
        json={
            "title": "Test Traceable Debate Episode",
            "topic": "Clinical RAG accuracy vs latency",
            "raw_text": (
                "Grounded retrieval systems improve citation precision by 41% across multi-hop queries. "
                "Critics highlight that overly aggressive verification can increase latency by 2.1x."
            ),
            "duration_target_min": 5,
            "difficulty_level": "intermediate",
            "language": "en",
            "require_approval": False,
        },
    )
    assert gen.status_code == 200
    ep_id = gen.json()["episode_id"]
    job_id = gen.json()["job_id"]

    wf = client.get(f"/api/v1/workflows/{job_id}")
    assert wf.status_code == 200
    assert wf.json()["run"]["status"] == "completed"
    assert len(wf.json()["logs"]) == 15

    detail = client.get(f"/api/v1/episodes/{ep_id}")
    assert detail.status_code == 200
    data = detail.json()
    assert len(data["claims"]) >= 1
    assert len(data["segments"]) >= 3
    # Verify strict speaker alternation and zero repeated dialogue turns
    segs = data["segments"]
    for idx in range(len(segs) - 1):
        assert segs[idx]["speaker_role"] != segs[idx + 1]["speaker_role"]
    assert len({s["text"] for s in segs}) == len(segs)
    assert data["episode"]["has_audio"] is True

    audio = client.get(f"/api/v1/episodes/{ep_id}/audio")
    assert audio.status_code == 200
    assert len(audio.content) > 1000

    chat = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "What citation precision gain was reported?", "mode": "qa"},
    )
    assert chat.status_code == 200
    assert len(chat.json()["citations"]) >= 1

    reprod = client.post(f"/api/v1/episodes/{ep_id}/reproduce-audio")
    assert reprod.status_code == 200
    assert reprod.json()["engine"] in {"edge_tts_neural", "windows_sapi"}

    added_seg = client.post(
        f"/api/v1/episodes/{ep_id}/segments",
        json={"speaker_name": "Leo Sterling", "speaker_role": "host_b", "emotion": "curious", "text": "Great point, Aria."},
    )
    assert added_seg.status_code == 200
    seg_id = added_seg.json()["id"]
    del_seg = client.delete(f"/api/v1/episodes/{ep_id}/segments/{seg_id}")
    assert del_seg.status_code == 200

    # Release 2: Knowledge Graph + Cross-episode chat comparison
    kg = client.get("/api/v1/knowledge-graph")
    assert kg.status_code == 200
    assert len(kg.json()["nodes"]) >= 1

    cmp_chat = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "Compare with previous episode", "mode": "compare_previous"},
    )
    assert cmp_chat.status_code == 200
    assert "Previous Episode" in cmp_chat.json()["content"]

    ungrounded = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "What did the study conclude about robotic surgery costs in 2030?", "mode": "qa"},
    )
    assert ungrounded.status_code == 200
    assert "don't cover" in ungrounded.json()["content"]
    assert ungrounded.json()["citations"] == []

    simple_chat = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "Explain automation bias in simple terms", "mode": "simplify"},
    )
    assert simple_chat.status_code == 200
    assert "Automation bias happens when" in simple_chat.json()["content"]

    # Release 3: Video MP4 + SRT + Repurposing + Newsroom + Personalization + Analytics
    srt = client.get(f"/api/v1/episodes/{ep_id}/captions.srt")
    assert srt.status_code == 200
    assert "-->" in srt.text

    mp4 = client.get(f"/api/v1/episodes/{ep_id}/video.mp4?aspect=16:9")
    assert mp4.status_code == 200
    assert len(mp4.content) > 5000

    repurposed = data["episode"]["repurposed_content"]
    assert "blog_article" in repurposed and "newsletter" in repurposed and "linkedin_post" in repurposed

    del_ep = client.delete(f"/api/v1/episodes/{ep_id}")
    assert del_ep.status_code == 200


def test_release3_newsroom_personalization_and_analytics(client: TestClient):
    mon = client.post(
        "/api/v1/newsroom",
        json={"name": "Test AI Feed", "feed_url": "https://example.com/rss.xml", "cadence": "daily"},
    )
    assert mon.status_code == 201
    mon_id = mon.json()["id"]

    scanned = client.post(f"/api/v1/newsroom/{mon_id}/scan")
    assert scanned.status_code == 200
    assert len(scanned.json()["discovered_topics"]) >= 1

    del_mon = client.delete(f"/api/v1/newsroom/{mon_id}")
    assert del_mon.status_code == 200

    recs = client.get("/api/v1/recommendations")
    assert recs.status_code == 200
    assert len(recs.json()["recommendations"]) >= 1

    analytics = client.get("/api/v1/analytics")
    assert analytics.status_code == 200
    assert "counts" in analytics.json() and "evaluation_summary" in analytics.json()

    pdf_upload = client.post(
        "/api/v1/sources/upload-pdf",
        files={"file": ("test_paper.txt", b"AI diagnostic accuracy improved by 18% in clinical trials.", "text/plain")},
    )
    assert pdf_upload.status_code == 200
    src_id = pdf_upload.json()["source"]["id"]
    assert client.delete(f"/api/v1/sources/{src_id}").status_code == 200


def test_approval_gate_websocket_and_educational_mode(client: TestClient):
    gen = client.post(
        "/api/v1/episodes/generate",
        json={
            "title": "Educational Checkpoint Test",
            "topic": "Vector Search Basics",
            "raw_text": "Dense embeddings capture semantic similarity across documents with 88% recall.",
            "duration_target_min": 5,
            "difficulty_level": "beginner",
            "language": "en",
            "format_mode": "educational",
            "conversation_intensity": "calm",
            "require_approval": True,
        },
    )
    assert gen.status_code == 200
    job_id = gen.json()["job_id"]
    ep_id = gen.json()["episode_id"]

    with client.websocket_connect(f"/ws/jobs/{job_id}") as ws:
        assert ws is not None

    wf = client.get(f"/api/v1/workflows/{job_id}")
    assert wf.status_code == 200
    assert wf.json()["run"]["status"] == "awaiting_approval"

    approved = client.post(f"/api/v1/workflows/{job_id}/approve")
    assert approved.status_code == 200

    wf_after = client.get(f"/api/v1/workflows/{job_id}")
    assert wf_after.status_code == 200
    assert wf_after.json()["run"]["status"] == "completed"

    assert client.delete(f"/api/v1/episodes/{ep_id}").status_code == 200


def test_solid_state_narrative_order_and_context_qa(client: TestClient):
    text = (
        "Prototype solid-state battery packs demonstrated 410 Wh/kg energy density—nearly 65% higher than standard LFP packs—enabling 750 km driving range and 12-minute fast charging in 2026 pilot vehicles. "
        "Replacing flammable liquid electrolytes also cut thermal runaway risk in puncture tests by 82%. "
        "Conversely, automotive supply-chain analysts caution that solid-state sulfide manufacturing costs remain 2.9x higher per kilowatt-hour than mature LFP factories."
    )
    gen = client.post(
        "/api/v1/episodes/generate",
        json={
            "title": "Solid-State EV Batteries Narrative Check",
            "topic": "Solid-State EV Batteries vs LFP",
            "raw_text": text,
            "duration_target_min": 5,
            "difficulty_level": "beginner",
            "language": "en",
            "format_mode": "educational",
        },
    )
    assert gen.status_code == 200
    ep_id = gen.json()["episode_id"]
    segs = client.get(f"/api/v1/episodes/{ep_id}").json()["segments"]
    # Turn 1 must start with the main positive breakthrough, NEVER with 'Conversely' or cost warning
    assert "410 Wh/kg" in segs[1]["text"]
    assert "Conversely" not in segs[1]["text"]
    assert "stick to claims" not in " ".join(s["text"] for s in segs)

    # Asking for context / what a beginner gets out of it returns a structured plain-English overview
    overview = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "What is the context and benefit a beginner should know?", "mode": "qa"},
    )
    assert overview.status_code == 200
    assert "Why it matters" in overview.json()["content"]
    assert "Main catch" in overview.json()["content"]

    assert client.delete(f"/api/v1/episodes/{ep_id}").status_code == 200


def test_hindi_multilingual_episode_and_chat(client: TestClient):
    gen = client.post(
        "/api/v1/episodes/generate",
        json={
            "title": "Coffee and Sleep Science Hindi",
            "topic": "Caffeine Half-Life and Sleep Architecture",
            "raw_text": (
                "Drinking coffee within 6 hours of bedtime reduced total sleep duration by 41 minutes in controlled trials. "
                "However, moderate morning caffeine intake improved daytime reaction speed by 12%."
            ),
            "duration_target_min": 5,
            "difficulty_level": "beginner",
            "language": "hi",
            "format_mode": "debate",
        },
    )
    assert gen.status_code == 200
    ep_id = gen.json()["episode_id"]
    detail = client.get(f"/api/v1/episodes/{ep_id}").json()
    segs = detail["segments"]
    assert any("स्वागत" in s["text"] or "अध्ययन" in s["text"] for s in segs)
    for idx in range(len(segs) - 1):
        assert segs[idx]["speaker_role"] != segs[idx + 1]["speaker_role"]

    hi_chat = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "Sleep duration par kya asar pada?", "mode": "qa"},
    )
    assert hi_chat.status_code == 200
    assert "अनुसार" in hi_chat.json()["content"]
    assert client.delete(f"/api/v1/episodes/{ep_id}").status_code == 200


def test_qa_stemming_synonyms_and_roman_concrete_accuracy(client: TestClient):
    gen = client.post(
        "/api/v1/episodes/generate",
        json={
            "title": "Roman Concrete Healing Test",
            "topic": "Ancient Roman Concrete vs Portland Cement",
            "raw_text": (
                "Materials scientists analyzing 2,000-year-old Roman harbor piers found that hot-mixing quicklime with volcanic pozzolana ash "
                "created reactive lime clasts. When seawater enters cracks, these clasts recrystallize and seal fractures within 14 to 28 days. "
                "On the other hand, modern Portland cement cures 6 times faster for high-rise skyscrapers."
            ),
            "duration_target_min": 5,
            "difficulty_level": "beginner",
            "language": "en",
        },
    )
    assert gen.status_code == 200
    ep_id = gen.json()["episode_id"]
    segs = client.get(f"/api/v1/episodes/{ep_id}").json()["segments"]
    host_b_lines = [s["text"] for s in segs if s["speaker_role"] == "host_b"]
    assert len(host_b_lines) == len(set(host_b_lines)), "Host B must never repeat the same question verbatim"
    assert "dosage" not in " ".join(s["text"].lower() for s in segs)

    # Query uses "heal" while source says "seal" — synonym + stemming must match "14 to 28 days"
    ans = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "How fast do Roman concrete cracks heal and why?", "mode": "qa"},
    )
    assert ans.status_code == 200
    assert "14 to 28 days" in ans.json()["content"]

    analogy = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "Explain core mechanism with a beginner analogy", "mode": "branch"},
    )
    assert analogy.status_code == 200
    assert "Simple analogy:" in analogy.json()["content"]
    assert "lime clasts" in analogy.json()["content"].lower() or "seawater" in analogy.json()["content"].lower()

    opp = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "Why do skyscrapers still use Portland cement?", "mode": "opposing_view"},
    )
    assert opp.status_code == 200
    assert "6 times faster" in opp.json()["content"]
    assert "On the other hand," not in opp.json()["content"]

    tutor = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "Explain this topic step by step", "mode": "tutor_explain"},
    )
    assert tutor.status_code == 200
    assert "The Big Idea:" in tutor.json()["content"]
    assert "Everyday Analogy:" in tutor.json()["content"]

    quiz = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "Quiz me on this lesson", "mode": "quiz_me"},
    )
    assert quiz.status_code == 200
    assert "**A)**" in quiz.json()["content"]

    quiz_ans = client.post(
        f"/api/v1/episodes/{ep_id}/chat",
        json={"message": "A", "mode": "qa"},
    )
    assert quiz_ans.status_code == 200
    assert "Option A" in quiz_ans.json()["content"]

    micro_quiz = client.get(f"/api/v1/episodes/{ep_id}/micro-quiz")
    assert micro_quiz.status_code == 200
    assert 3 <= len(micro_quiz.json()["questions"]) <= 4

    follow = client.post(
        f"/api/v1/episodes/{ep_id}/follow-up",
        json={"focus_topic": '"Explain core mechanism with a beginner analogy"', "duration_target_min": 5},
    )
    assert follow.status_code == 200
    f_ep_id = follow.json()["episode_id"]
    f_data = client.get(f"/api/v1/episodes/{f_ep_id}").json()
    assert "Ancient Roman Concrete vs Portland Cement" in f_data["episode"]["topic"]
    assert "Explain core mechanism" not in f_data["segments"][0]["text"]
    assert "In everyday terms," in f_data["segments"][1]["text"]

    assert client.delete(f"/api/v1/episodes/{f_ep_id}").status_code == 200
    assert client.delete(f"/api/v1/episodes/{ep_id}").status_code == 200


def test_wikipedia_battery_explanatory_flow_and_true_downside(client: TestClient):
    wiki_like_text = (
        "A solid-state battery (SSB) is an electrical battery that uses a solid electrolyte to conduct ions between the electrodes, "
        "instead of the liquid or gel polymer electrolytes found in conventional batteries.\n\n"
        "In June 2023, Toyota updated its strategy for battery electric vehicles, announcing that it will not use commercial solid-state batteries until at least 2027. "
        "In January 2022, Mercedes-Benz invested significantly in ProLogium to codevelop next gen ceramic solid-state battery cell.\n\n"
        "In September 2023, Panasonic announced a prototype all-solid-state battery that can be charged from 10% to 80% in 3 minutes. "
        "Solid electrolytes greatly reduce the risk of thermal runaway—a primary cause of battery fires.\n\n"
        "However, thin-film solid-state batteries are expensive to make and employ manufacturing processes difficult to scale, and the market has yet to reach scalability."
    )
    gen = client.post(
        "/api/v1/episodes/generate",
        json={
            "title": "battery summary",
            "topic": "battery summary",
            "raw_text": wiki_like_text,
            "duration_target_min": 10,
            "difficulty_level": "intermediate",
            "language": "en",
        },
    )
    assert gen.status_code == 200
    ep_id = gen.json()["episode_id"]
    detail = client.get(f"/api/v1/episodes/{ep_id}").json()
    segs = detail["segments"]
    full_script = " ".join(s["text"] for s in segs)

    # Turn 1 must explain what a solid-state battery IS instead of starting with a Toyota/Mercedes date
    assert "solid electrolyte" in segs[1]["text"].lower()
    # Must NEVER emit broken placeholder text like "Wait, reported is a pretty big number!"
    assert "reported is a pretty big number" not in full_script.lower()
    assert "if reported holds up" not in full_script.lower()

    # Positive safety benefit ("reduce the risk of thermal runaway") must NEVER be mislabeled as the downside
    skeptical_turns = [s["text"] for s in segs if s["emotion"] == "skeptical"]
    assert skeptical_turns, "Expected a skeptical debate turn"
    assert "reduce the risk of thermal runaway" not in skeptical_turns[0].lower()
    assert "expensive" in skeptical_turns[0].lower() or "scale" in skeptical_turns[0].lower()

    assert client.delete(f"/api/v1/episodes/{ep_id}").status_code == 200


def test_sentence_chunking_natural_dialogue_and_clean_knowledge_graph(client: TestClient):
    from app.services.ingestion import chunk_text
    from app.services.knowledge_graph import is_noisy_kg_label

    # Long paragraph (> 130 words) must split strictly on sentence boundaries without cutting mid-sentence
    long_para = (
        "A solid-state battery uses a solid electrolyte to conduct ions between electrodes instead of flammable liquid electrolytes. "
        "To achieve widespread adoption over lithium-ion batteries, solid-state batteries need to overcome many challenges, "
        "including the chemical and electrochemical stability of the electrode-electrolyte interfaces, ionic conductivity at room temperature, "
        "the mechanical compatibility of components during operational cycles, and manufacturing scalability across gigafactories. "
        "Theoretically, replacing liquid electrolytes with ceramic materials enables higher energy density and faster charging. "
        "These developments have attracted billions in automotive research investments since 2022. "
        "Compared with conventional cells, solid-state designs cut thermal runaway risk in puncture tests by 82%. "
        "Advantages also include using a lithium metal anode for higher capacity, though interfacial resistance remains costly."
    )
    chunks = chunk_text(long_para, chunk_words=60, overlap_words=15)
    assert len(chunks) >= 2
    for ch in chunks:
        assert ch["text"].strip()[-1] in ".!?", f"Sentence cut mid-way in chunk: {ch['text']}"

    gen = client.post(
        "/api/v1/episodes/generate",
        json={
            "title": "Battery Real convo for beginner",
            "topic": "Battery Real convo for beginner",
            "raw_text": long_para,
            "duration_target_min": 10,
            "difficulty_level": "beginner",
            "language": "en",
            "format_mode": "debate",
        },
    )
    assert gen.status_code == 200
    ep_id = gen.json()["episode_id"]

    segs = client.get(f"/api/v1/episodes/{ep_id}").json()["segments"]
    full_text = " ".join(s["text"] for s in segs)
    # Never repeat 'Yeah, good question—' across turns and never end a claim mid-sentence
    assert full_text.count("Yeah, good question") <= 1
    for seg in segs:
        assert seg["text"].strip()[-1] in ".!?"

    # Episode-scoped Knowledge Graph must exclude stopword garbage and connect every node
    kg = client.get(f"/api/v1/knowledge-graph?episode_id={ep_id}")
    assert kg.status_code == 200
    nodes = kg.json()["nodes"]
    edges = kg.json()["edges"]
    labels = [n["label"] for n in nodes]
    assert len(nodes) >= 3
    for bad in ("Theoretically", "These", "Compared", "Advantages", "Developments", "To"):
        assert bad not in labels
    assert not any(is_noisy_kg_label(lbl) for lbl in labels)
    assert len(edges) >= len(nodes) - 1

    # Verify UI boilerplate claims are excluded and 'creation' doesn't trigger 'ion' battery question
    from app.services.traceability import extract_atomic_claims
    from app.agents.workflow import _pick_question_for_next_claim

    noisy_passages = [
        {
            "source_id": 1,
            "passage_id": 1,
            "source_title": "NASA Webb",
            "reliability_score": 0.85,
            "text": (
                "The feed below is a mix of Webb Science Releases. To filter out everything except the Webb Science Releases, simply select that filter check box. "
                "Updated 10/16/26 - Image detail pages were removed from this feed to simplify it. "
                "Webb orbits the Sun 1.5 million kilometers from Earth and peers back over 13.5 billion years to see the first galaxies."
            ),
        }
    ]
    extracted = [c["claim_text"] for c in extract_atomic_claims(noisy_passages, max_claims=5)]
    assert len(extracted) == 1 and "1.5 million kilometers" in extracted[0]
    q_creation = _pick_question_for_next_claim("A cauldron of cosmic creation is being revealed in a new image.", "en", 0, "Webb", set())
    assert "swapping that part" not in q_creation.lower()

    assert client.delete(f"/api/v1/episodes/{ep_id}").status_code == 200
