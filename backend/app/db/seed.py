"""Database seeding with sample AI hosts, verified research sources, knowledge graph, and demo episode."""

import hashlib
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import (
    Episode,
    EvidencePassage,
    HostProfile,
    KnowledgeEdge,
    KnowledgeNode,
    NewsroomMonitor,
    ScriptSegment,
    SourceDocument,
    User,
    VerifiedClaim,
    WorkflowRun,
    AgentExecutionLog,
)


def seed_database(db: Session) -> None:
    """Idempotently populate initial users, digital-twin hosts, and a sample traceable episode."""
    if db.query(User).count() == 0:
        admin = User(
            email="admin@audible.ai",
            username="admin",
            full_name="Platform Administrator",
            hashed_password=hash_password("admin123"),
            role="admin",
            learning_level="expert",
            preferred_language="en",
            interests=["Agentic AI", "RAG", "Multimodal Audio", "AI Safety"],
            completed_topics=["Transformer Architectures"],
        )
        demo_user = User(
            email="demo@audible.ai",
            username="demo",
            full_name="Alex Mercer",
            hashed_password=hash_password("demo123"),
            role="user",
            learning_level="intermediate",
            preferred_language="en",
            interests=["Agentic AI", "Knowledge Graphs", "Voice Synthesis", "Open Source LLMs"],
            completed_topics=["Vector Search Basics"],
        )
        db.add_all([admin, demo_user])
        db.commit()

    if db.query(HostProfile).count() == 0:
        hosts = [
            HostProfile(
                name="Dr. Aria Vance",
                role_type="analytical",
                persona_description="AI Systems Researcher focused on empirical benchmarks, formal verification, and primary evidence.",
                speaking_style="Measured, precise, uses clear analogies and cites evidence.",
                voice_id="en-US-AriaNeural",
                pitch_hz=210.0,
                speaking_rate=0.95,
                humor_level=0.25,
                skepticism_level=0.82,
                avatar_color="#6366f1",
                avatar_style="quantum-ring",
                language="en",
                is_default=True,
            ),
            HostProfile(
                name="Leo Sterling",
                role_type="curious",
                persona_description="Investigative Tech Journalist who challenges jargon, asks sharp follow-up questions, and keeps energy high.",
                speaking_style="Warm, witty, conversational, probes edge cases and human impact.",
                voice_id="en-US-GuyNeural",
                pitch_hz=145.0,
                speaking_rate=0.97,
                humor_level=0.65,
                skepticism_level=0.55,
                avatar_color="#06b6d4",
                avatar_style="waveform-pulse",
                language="en",
                is_default=True,
            ),
            HostProfile(
                name="Meera Patel",
                role_type="storyteller",
                persona_description="Multilingual Science Communicator fluent in English, Hindi, and Gujarati.",
                speaking_style="Engaging, culturally relatable, storytelling-driven.",
                voice_id="hi-IN-SwaraNeural",
                pitch_hz=205.0,
                speaking_rate=0.98,
                humor_level=0.5,
                skepticism_level=0.45,
                avatar_color="#f59e0b",
                avatar_style="solar-halo",
                language="hi",
                is_default=True,
            ),
        ]
        db.add_all(hosts)
        db.commit()

    if db.query(SourceDocument).count() == 0:
        text1 = (
            "Multi-agent retrieval-augmented architectures reduce unsupported factual claims by decomposing complex questions "
            "into atomic sub-claims and cross-checking retrieved passages before synthesis. Controlled evaluations across "
            "open-domain benchmarks report 34% fewer hallucinations compared with single-pass LLM prompting when an explicit "
            "verification node challenges each generated statement against primary passages. However, multi-agent orchestration "
            "introduces 1.8x to 2.6x higher inference latency unless deterministic heuristics handle chunk ranking, deduplication, "
            "and source credibility scoring without extra LLM calls."
        )
        text2 = (
            "Critics of complex agentic graphs argue that poorly calibrated verifier agents can introduce false negatives, "
            "rejecting valid synthesis when wording differs from the source text. Lightweight hybrid retrieval pairing BM25 "
            "or TF-IDF lexical scoring with dense sentence embeddings improves recall on technical entities by 21% while "
            "keeping memory footprint under 150 MB on CPU-only deployments."
        )
        s1 = SourceDocument(
            title="Evidence-Grounded Multi-Agent Debate for Reliable Knowledge Synthesis",
            source_type="research",
            origin_url="https://arxiv.org/abs/2501.00412",
            author="Dr. Elena Rostova et al.",
            published_at="2026-09-14",
            content_hash=hashlib.sha256(text1.encode()).hexdigest(),
            raw_text=text1,
            summary="Shows 34% hallucination reduction via claim-level verification while noting 1.8x-2.6x latency trade-offs.",
            reliability_score=0.92,
            reliability_notes={"domain_tier": "peer-reviewed/preprint", "recency": "2026", "has_quantitative_metrics": True},
            extracted_tables=[{"metric": "Hallucination Reduction", "single_llm": "Baseline", "multi_agent": "-34%"}],
        )
        s2 = SourceDocument(
            title="Hybrid Lexical-Dense Retrieval vs Heavy Agentic Pipelines in Production",
            source_type="url",
            origin_url="https://engineering.knowledge-systems.io/hybrid-rag-tradeoffs",
            author="Marcus Chen",
            published_at="2026-10-03",
            content_hash=hashlib.sha256(text2.encode()).hexdigest(),
            raw_text=text2,
            summary="Analyzes false-negative verifier risks and highlights 21% entity recall gains from hybrid retrieval.",
            reliability_score=0.84,
            reliability_notes={"domain_tier": "engineering-blog", "recency": "2026", "has_quantitative_metrics": True},
            extracted_tables=[],
        )
        db.add_all([s1, s2])
        db.commit()

        p1 = EvidencePassage(
            source_id=s1.id,
            chunk_index=0,
            text=text1,
            section_label="Section 4: Empirical Findings",
            page_or_timestamp="p. 7",
            keywords=["multi-agent", "hallucinations", "34%", "latency", "deterministic"],
        )
        p2 = EvidencePassage(
            source_id=s2.id,
            chunk_index=0,
            text=text2,
            section_label="Trade-offs in Production RAG",
            page_or_timestamp="para. 2",
            keywords=["verifier", "false negatives", "hybrid retrieval", "21%", "recall"],
        )
        db.add_all([p1, p2])
        db.commit()

        host_a = db.query(HostProfile).filter(HostProfile.name == "Dr. Aria Vance").first()
        host_b = db.query(HostProfile).filter(HostProfile.name == "Leo Sterling").first()

        ep = Episode(
            title="Why Multi-Agent Debate Beats Single-LLM Podcasts (With Trade-offs)",
            topic="Evidence-Grounded Multi-Agent Debate & Hybrid RAG",
            description="An evidence-traced deep dive comparing multi-agent claim verification against single-LLM generation.",
            status="completed",
            duration_target_min=5,
            actual_duration_sec=36.0,
            difficulty_level="intermediate",
            language="en",
            host_a_id=host_a.id if host_a else None,
            host_b_id=host_b.id if host_b else None,
            source_ids=[s1.id, s2.id],
            research_brief={
                "core_thesis": "Claim-level verification reduces hallucinations by 34%, while hybrid retrieval boosts entity recall by 21%.",
                "key_entities": ["Multi-Agent Debate", "Hybrid RAG", "Claim Verification", "Latency Trade-offs"],
                "open_questions": ["When do deterministic heuristics outperform LLM calls?"],
            },
            contradictions=[
                {
                    "topic": "Verifier Agent Reliability vs Latency",
                    "side_a": "Multi-agent verification cuts hallucinations by 34%.",
                    "side_b": "Overly strict verifiers risk false negatives and 1.8x-2.6x higher latency.",
                    "resolution": "Use deterministic retrieval/scoring first and reserve LLM verification for atomic claims.",
                }
            ],
            quality_metrics={
                "factual_accuracy": 0.95,
                "citation_correctness": 0.96,
                "source_coverage": 0.91,
                "hallucination_rate": 0.03,
                "dialogue_naturalness": 0.9,
                "speaker_consistency": 0.94,
                "audio_quality": 0.89,
                "engagement_score": 0.92,
                "single_llm_baseline": {
                    "factual_accuracy": 0.74,
                    "citation_correctness": 0.62,
                    "hallucination_rate": 0.21,
                    "source_coverage": 0.68,
                },
            },
            branch_options=[
                "Explore how deterministic scoring cuts latency",
                "Compare FAISS vs Qdrant for hybrid search",
                "Deep dive into false-negative verifier failures",
            ],
            repurposed_content={
                "blog_article": "# Why Multi-Agent Debate Beats Single-LLM Podcasts\n\nSingle-pass summaries often smooth over contradictions. Evidence-grounded multi-agent debate cuts hallucinations by 34% while surfacing genuine disagreements.",
                "newsletter": "This week on Audible: how claim-level traceability turns raw research papers into verifiable audio debates.",
                "linkedin_post": "Can two AI hosts debate a research paper without hallucinating? Our Claim-to-Conversation Traceability Engine links every spoken claim back to primary evidence.",
                "instagram_caption": "Stop listening to AI guesses. Inspect every podcast claim down to the exact page & timestamp. #AgenticAI #RAG",
                "research_notes": "- 34% fewer hallucinations with explicit claim verification\n- 21% higher entity recall with hybrid lexical+dense retrieval\n- 1.8x-2.6x latency overhead mitigated via deterministic scoring",
            },
        )
        db.add(ep)
        db.commit()

        c1 = VerifiedClaim(
            episode_id=ep.id,
            claim_text="Multi-agent verification architectures report 34% fewer hallucinations than single-pass LLM prompting.",
            status="verified",
            confidence=0.93,
            rationale="Directly supported by Section 4 empirical findings in primary research paper.",
            opposing_view="Increases inference latency by 1.8x to 2.6x if deterministic routing is omitted.",
            evidence_links=[
                {
                    "source_id": s1.id,
                    "passage_id": p1.id,
                    "source_title": s1.title,
                    "quote": "Controlled evaluations across open-domain benchmarks report 34% fewer hallucinations compared with single-pass LLM prompting.",
                    "published_at": s1.published_at,
                    "url": s1.origin_url,
                    "reliability": s1.reliability_score,
                }
            ],
        )
        c2 = VerifiedClaim(
            episode_id=ep.id,
            claim_text="Hybrid lexical and dense retrieval improves technical entity recall by 21% under 150 MB CPU memory.",
            status="verified",
            confidence=0.88,
            rationale="Corroborated by production engineering benchmark report.",
            opposing_view="Strict verifier thresholds may still reject valid paraphrased claims.",
            evidence_links=[
                {
                    "source_id": s2.id,
                    "passage_id": p2.id,
                    "source_title": s2.title,
                    "quote": "Lightweight hybrid retrieval pairing BM25 or TF-IDF lexical scoring with dense sentence embeddings improves recall on technical entities by 21%.",
                    "published_at": s2.published_at,
                    "url": s2.origin_url,
                    "reliability": s2.reliability_score,
                }
            ],
        )
        db.add_all([c1, c2])
        db.commit()

        segments = [
            ScriptSegment(
                episode_id=ep.id,
                turn_index=0,
                speaker_name="Leo Sterling",
                speaker_role="host_b",
                emotion="excited",
                text="Welcome to Audible! Today we're asking a provocative question: can two AI hosts debate a technical paper and actually be MORE accurate than a single LLM summary?",
                start_sec=0.0,
                end_sec=9.0,
                claim_ids=[],
            ),
            ScriptSegment(
                episode_id=ep.id,
                turn_index=1,
                speaker_name="Dr. Aria Vance",
                speaker_role="host_a",
                emotion="analytical",
                text="The empirical evidence says yes, Leo. When an explicit verification agent checks atomic claims against retrieved passages, hallucinations drop by 34 percent compared to single-pass prompting.",
                start_sec=9.0,
                end_sec=19.0,
                claim_ids=[c1.id],
            ),
            ScriptSegment(
                episode_id=ep.id,
                turn_index=2,
                speaker_name="Leo Sterling",
                speaker_role="host_b",
                emotion="skeptical",
                text="Hold on—there's always a catch. Doesn't running fifteen agents blow up latency and reject valid points when wording changes?",
                start_sec=19.0,
                end_sec=27.0,
                claim_ids=[c1.id],
            ),
            ScriptSegment(
                episode_id=ep.id,
                turn_index=3,
                speaker_name="Dr. Aria Vance",
                speaker_role="host_a",
                emotion="thoughtful",
                text="Great pushback. That's why we pair hybrid lexical-dense retrieval—boosting entity recall by 21 percent under 150 megabytes—with deterministic scoring before invoking any LLM.",
                start_sec=27.0,
                end_sec=36.0,
                claim_ids=[c2.id],
            ),
        ]
        db.add_all(segments)
        db.commit()

        # Knowledge graph seed
        n1 = KnowledgeNode(label="Multi-Agent Debate", node_type="concept", description="Collaborative verification and debate workflow", episode_ids=[ep.id], source_ids=[s1.id], weight=2.0)
        n2 = KnowledgeNode(label="Hybrid RAG", node_type="technology", description="Lexical + dense semantic retrieval", episode_ids=[ep.id], source_ids=[s2.id], weight=1.8)
        n3 = KnowledgeNode(label="Hallucination Reduction", node_type="claim", description="34% lower unsupported claim rate", episode_ids=[ep.id], source_ids=[s1.id], weight=1.5)
        n4 = KnowledgeNode(label="Inference Latency", node_type="concept", description="1.8x-2.6x cost trade-off without deterministic routing", episode_ids=[ep.id], source_ids=[s1.id, s2.id], weight=1.4)
        db.add_all([n1, n2, n3, n4])
        db.commit()

        db.add_all([
            KnowledgeEdge(source_node_id=n1.id, target_node_id=n3.id, relation="supports", confidence=0.93, episode_id=ep.id),
            KnowledgeEdge(source_node_id=n1.id, target_node_id=n4.id, relation="trade_off_with", confidence=0.86, episode_id=ep.id),
            KnowledgeEdge(source_node_id=n2.id, target_node_id=n1.id, relation="enhances", confidence=0.89, episode_id=ep.id),
        ])

        db.add(
            NewsroomMonitor(
                name="arXiv AI & Systems Watch",
                feed_url="https://export.arxiv.org/rss/cs.AI",
                topic_filter="multi-agent, retrieval, speech",
                cadence="daily",
                auto_generate=False,
                discovered_topics=[
                    {"topic": "Test-Time Compute Verification in Multi-Agent RAG", "score": 0.91},
                    {"topic": "Low-Latency Neural Speech Prosody Control", "score": 0.84},
                ],
            )
        )
        db.add(
            WorkflowRun(
                job_id="seed-demo-run-001",
                episode_id=ep.id,
                status="completed",
                current_agent="QualityEvaluationAgent",
                progress_pct=100,
                require_approval=False,
                approved=True,
                total_tokens=1420,
                estimated_cost_usd=0.0014,
            )
        )
        db.add(
            AgentExecutionLog(
                job_id="seed-demo-run-001",
                agent_name="QualityEvaluationAgent",
                status="completed",
                duration_ms=145,
                tokens_used=0,
                summary="Evaluated factual accuracy (0.95), citation correctness (0.96), and hallucination rate (0.03).",
                payload=ep.quality_metrics,
            )
        )
        db.commit()
