# Audible — System Architecture

## 1. Executive Summary & Product Positioning
**Audible** is an autonomous, evidence-grounded **Knowledge-to-Media Intelligence Platform** that transforms scattered primary sources (blogs, research papers, PDFs, YouTube transcripts, RSS feeds, and open topics) into verified two-host audio/video briefings, interactive transcripts, knowledge graphs, and repurposed content assets.

Unlike text-to-speech wrappers or opaque summary generators, Audible enforces a **Claim-to-Conversation Traceability Engine** linking every spoken factual statement back to retrieved evidence passages, publication dates, source credibility scores, and cross-source contradictions.

---

## 2. Requirements & Feasibility Analysis (Dell G15, Windows 11, 8 GB RAM)

| Requirement Area | Feasibility on 8 GB RAM Windows 11 | Architectural Strategy |
| :--- | :--- | :--- |
| **Multi-Source Ingestion** (URL, PDF, YouTube, RSS) | **High** (< 150 MB RAM) | Pure Python (`httpx`, `BeautifulSoup`, `pypdf`, `youtube-transcript-api`, `feedparser`) + SHA-256 deduplication |
| **Hybrid RAG & Knowledge Graph** | **High** (with lightweight mode) | SQLite + deterministic lexical/dense vector scoring locally; Qdrant Cloud / Neo4j Aura Free or Docker on 16 GB+ hosts |
| **LangGraph Multi-Agent Orchestration** | **High** (cloud LLM or deterministic) | Cloud inference via Groq / Gemini free tiers (0 GB local VRAM) + deterministic local analytical fallback |
| **Neural Multi-Speaker Audio** | **High** (< 100 MB RAM) | `edge-tts` cloud neural voices + bundled `imageio-ffmpeg` for WAV/MP3 + Windows SAPI offline fallback (avoids 2+ GB Coqui/PyTorch RAM spikes on 8 GB hosts) |
| **Video & Social Repurposing** | **High** | Synchronized HTML5 16:9 & 9:16 avatar/caption stage + `.srt` + SVG cover art + FFmpeg H.264 `.mp4` rendering |

> [!IMPORTANT]
> Running PostgreSQL + Redis + Qdrant + Neo4j + local PyTorch embeddings + local Whisper/Coqui simultaneously in Docker will exceed **8 GB RAM** on Windows 11. Therefore, the architecture explicitly decouples **Local 8 GB Development Mode** (SQLite + local vectors + cloud/SAPI TTS + optional Groq/Gemini) from **Containerized Production Mode** (`docker-compose.yml`).

---

## 3. Competitive Landscape & Differentiation

| Platform | Primary Strength | Key Limitation | Audible Differentiator |
| :--- | :--- | :--- | :--- |
| **Google NotebookLM** | High-quality 2-host Audio Overviews | Closed box: no script editing, fixed voices, no claim-level UI drawer, no RSS/video | Editable scripts, customizable Digital Twin hosts, clickable Claim-to-Conversation Traceability |
| **Wondercraft** | Rich timeline & marketing studio | Paid (~$21+/mo), minimal autonomous multi-source verification | Autonomous multi-source research, contradiction detection, and open-source stack |
| **Jellypod** | Branded RSS podcast publishing | Paid (~$25/mo), lacks research graph & claim verification | Cross-episode Knowledge Graph + source-grounded interactive Q&A |
| **Podcastify** | Fast URL/doc-to-audio | Rapid conversion without formal fact-checking or contradiction debate | Evidence-grounded multi-agent debate + quantitative evaluation metrics |

### Genuine Differentiating Features
1. **Claim-to-Conversation Traceability Engine**: Links `SourceDocument -> EvidencePassage -> VerifiedClaim -> ScriptSegment -> AudioTimestamp -> Interactive Q&A`.
2. **Contradiction-Driven Two-Host Debate**: Explicitly surfaces opposing viewpoints and study limitations rather than smoothing them over.
3. **Zero-Waste Hybrid Agent Routing**: Executes reliability scoring, chunking, deduplication, and graph extraction deterministically so free-tier LLM quotas are reserved for high-value synthesis.

---

## 4. High-Level System Architecture

```mermaid
flowchart TB
    UI["React 18 + TypeScript + Tailwind PWA"] -->|REST / JWT| API["FastAPI Backend"]
    UI -->|WebSocket /ws/jobs/id| WSM["Workflow WS Manager"]

    API --> ING["Ingestion Service (URL, PDF, YouTube, RSS)"]
    API --> LG["LangGraph 15-Node StateGraph"]
    API --> CHAT["Interactive Co-Host Q&A"]

    LG --> RAG["Hybrid RAG Retriever"]
    LG --> TRACE["Claim Verification & Contradiction Engine"]
    LG --> KG["Knowledge Graph Service"]
    LG --> AUDIO["Audio Producer (Edge-TTS / SAPI / FFmpeg)"]
    LG --> MEDIA["Video & Repurposing Engine (MP4 / SRT / SVG)"]

    ING --> DB["SQLite (Local) / PostgreSQL (Prod)"]
    RAG --> DB
    TRACE --> DB
    KG --> DB
    KG -.->|Optional| NEO["Neo4j Aura / Container"]
    RAG -.->|Optional| QDR["Qdrant / FAISS"]
    LG -.->|Optional Cloud/Local LLM| LLM["Groq / Gemini / Ollama / Local Fallback"]
```

---

## 5. Complete Frontend & Backend Folder Structure

```text
audible/
├── ARCHITECTURE.md
├── TECHNICAL_DECISIONS.md
├── DATABASE_SCHEMA.md
├── API_DOCUMENTATION.md
├── AGENT_WORKFLOW.md
├── DEVELOPMENT_ROADMAP.md
├── PROJECT_STATUS.md
├── docker-compose.yml
├── .env.example
├── .github/workflows/ci.yml
├── backend/
│   ├── alembic.ini
│   ├── alembic/versions/001_initial_schema.py
│   ├── Dockerfile
│   ├── pytest.ini
│   ├── requirements.txt
│   ├── tests/test_platform.py
│   └── app/
│       ├── main.py
│       ├── tasks.py
│       ├── core/{config.py, security.py, logging_config.py}
│       ├── db/{database.py, models.py, seed.py}
│       ├── schemas/schemas.py
│       ├── api/routes.py
│       ├── agents/workflow.py
│       └── services/
│           ├── ingestion.py
│           ├── rag.py
│           ├── llm_provider.py
│           ├── knowledge_graph.py
│           ├── traceability.py
│           ├── audio_production.py
│           ├── media_repurposing.py
│           ├── chat_service.py
│           └── ws_manager.py
└── frontend/
    ├── Dockerfile
    ├── nginx.conf
    ├── package.json
    ├── vite.config.ts
    ├── tailwind.config.js
    ├── public/{manifest.json, sw.js}
    └── src/
        ├── App.tsx
        ├── api/client.ts
        ├── types/index.ts
        ├── components/{AuthModal.tsx, ProfileModal.tsx}
        ├── __tests__/App.test.tsx
        └── pages/
            ├── DashboardPage.tsx
            ├── GeneratorPage.tsx
            ├── IngestionPage.tsx
            ├── WorkflowMonitorPage.tsx
            ├── PlayerTraceabilityPage.tsx
            ├── StudiosPage.tsx
            ├── KnowledgeGraphPage.tsx
            └── AnalyticsAdminPage.tsx
```
