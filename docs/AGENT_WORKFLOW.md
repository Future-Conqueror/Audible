# Multi-Agent LangGraph Workflow Design

## 1. Orchestration Philosophy (Avoiding Unnecessary LLM Calls)
To stay fast and resilient on **Windows 11 / 8 GB RAM** and **free-tier cloud LLM quotas**, the LangGraph `StateGraph` strictly separates **deterministic computation** from **generative LLM calls**:
- **Deterministic Nodes (Zero LLM tokens)**: Deduplication (`SHA-256`), source credibility heuristics, hybrid lexical-dense RAG scoring, quantitative claim extraction, opposing-marker contradiction pairing, entity/relation extraction, pronunciation normalization, loudness normalization, and RAGAS-aligned evaluation metrics.
- **LLM-Capable Nodes (Optional Groq/Gemini/Ollama with Local Grounded Fallback)**: `ScriptwritingAgent` dialogue synthesis and `InteractiveChat` responses.

---

## 2. StateGraph Pipeline (`PodcastWorkflowState`)

```mermaid
flowchart TD
    S[1. SupervisorAgent] --> T[2. TrendDiscoveryAgent]
    T --> R[3. ResearchAgent]
    R --> SR[4. SourceReliabilityAgent]
    SR --> RAG[5. RAGAgent]
    RAG --> CD[6. ContradictionDetectionAgent]
    CD --> FV[7. FactVerificationAgent]
    FV --> KG[8. KnowledgeGraphAgent]
    KG --> AP[9. AudiencePersonalizationAgent]
    AP --> SW[10. ScriptwritingAgent]
    SW --> DB[11. DebateAgent]
    DB --> HA[12. HostAAgent]
    HA --> HB[13. HostBAgent]
    HB -->|require_approval=true| GATE{Human Approval Checkpoint}
    GATE -->|Approved| AU[14. AudioProductionAgent]
    HB -->|require_approval=false| AU
    AU --> QE[15. QualityEvaluationAgent]
```

---

## 3. Agent Responsibilities & Consolidated Design

| # | Agent Node | Core Responsibility | Execution Mode |
| :- | :--- | :--- | :--- |
| 1 | `SupervisorAgent` | Initializes episode job state, routes pipeline, handles error recovery | Deterministic |
| 2 | `TrendDiscoveryAgent` | Identifies emerging research angles around the submitted topic | Deterministic |
| 3 | `ResearchAgent` | Ingests URLs/raw text or performs live Wikipedia + arXiv research | Deterministic + HTTP |
| 4 | `SourceReliabilityAgent` | Scores domain tier, author, recency, metrics, and citations (`0.15–0.98`) | Deterministic |
| 5 | `RAGAgent` | Retrieves top-k passages using hybrid cosine + lexical overlap | Deterministic |
| 6 | `ContradictionDetectionAgent` | Pairs capability claims against opposing/limitation statements | Deterministic |
| 7 | `FactVerificationAgent` | Extracts atomic claims, aligns passages, assigns status & confidence | Deterministic |
| 8 | `KnowledgeGraphAgent` | Upserts entities/relations to SQL graph (+ optional Neo4j) | Deterministic |
| 9 | `AudiencePersonalizationAgent` | Maps duration (`5/10/20/30`m), level, and language (`en/hi/gu`) to turn budget | Deterministic |
| 10 | `ScriptwritingAgent` | Drafts grounded multi-turn script with `[claim_id]` links | LLM Optional / Local |
| 11 | `DebateAgent` | Injects devil's-advocate counterarguments (`debate` vs `educational`, intensity) | Deterministic / Grounded |
| 12 | `HostAAgent` | Refines analytical presenter turns | Deterministic |
| 13 | `HostBAgent` | Polishes curious presenter follow-ups and interactive CTA | Deterministic |
| 14 | `AudioProductionAgent` | Pronunciation check, `edge-tts`/SAPI synthesis, silence trim, WAV/MP3 | Deterministic + TTS |
| 15 | `QualityEvaluationAgent` | Computes grounding, coverage, hallucination rate, SVG cover, SRT, and repurposing | Deterministic |

> [!NOTE]
> Every node records its `duration_ms`, `tokens_used`, and human-readable `summary` into `agent_execution_logs` and broadcasts live updates over `/ws/jobs/{job_id}`.
