# Technical Decisions, External APIs & Cost Analysis

## 1. Technology Stack Selection (Free / Open-Source First)

| Layer | Local 8 GB Dev Default | Production / Scale Upgrade | Why Chosen |
| :--- | :--- | :--- | :--- |
| **Frontend** | React 18, TypeScript, Vite, Tailwind CSS, PWA | Same + Nginx static serving | Fast HMR, strict typing, mobile-responsive, zero licensing cost |
| **Backend API** | Python 3.13 + FastAPI + Uvicorn | FastAPI + Celery + Redis | Async WebSockets, auto OpenAPI docs, Pydantic v2 validation |
| **Orchestration** | LangGraph `StateGraph` + deterministic fallback | LangGraph + LangSmith tracing | Explicit state transitions, conditional routing, human approval checkpoints |
| **LLM Inference** | Deterministic Local Engine / Groq / Gemini Flash | Groq / Gemini / Ollama | Keeps local RAM under 500 MB on an 8 GB Dell G15 |
| **Database** | SQLite (`./data/audible.db`) | PostgreSQL 16 + Alembic | Zero-setup local development; seamless SQLAlchemy migration to Postgres |
| **Vector Search** | Hybrid lexical + deterministic dense embeddings | Qdrant Cloud Free / FAISS | Avoids loading heavy 500 MB+ PyTorch models on 8 GB laptops |
| **Knowledge Graph** | Persistent SQL Node/Edge store | Neo4j AuraDB Free / Docker | Always works locally without JVM memory overhead (~1 GB saved) |
| **TTS & Multimedia** | `edge-tts` + Windows SAPI + `imageio-ffmpeg` | Same + optional Whisper/Coqui | Studio-grade multi-lingual voices (`en`, `hi`, `gu`) + real WAV/MP3/MP4 |

---

## 2. External APIs, Free-Tier Limits & Cost Risks

| Service | Free Tier / Quota | Rate & Lifecycle Constraints | Mitigation in Audible |
| :--- | :--- | :--- | :--- |
| **Groq API** | Free tier (no card required) | ~30 RPM, ~1,000 RPD, ~8,000 TPM, ~200,000 TPD (model-dependent) | Only invoke LLM in `ScriptwritingAgent` & `ChatService`; deterministic heuristics handle scoring/chunking/verification |
| **Google Gemini API** | Free tier via AI Studio | ~5–15 RPM on Flash models; daily token caps | Automatic fallback to deterministic grounded engine on 429/timeout |
| **Edge-TTS** | Free cloud neural TTS endpoint | Requires internet; unofficial Microsoft Edge read-aloud protocol | Automatic fallback to offline **Windows SAPI** (`System.Speech`) on Windows 11, then DSP synthesizer |
| **Wikipedia & arXiv APIs** | Free, no key required | Polite `User-Agent` and rate spacing required | 8-second timeouts + SHA-256 ingestion caching so repeated topics reuse local DB sources |
| **Qdrant Cloud Free** | 1 node (0.5 vCPU, 1 GB RAM, 4 GB disk) | Suspended after 1 week inactivity; deleted after 4 weeks | SQLite passage storage acts as source of truth; vector index can rebuild anytime |
| **Neo4j AuraDB Free** | Up to 200k nodes / 400k edges | Paused after 3 days inactivity; deleted after 30 days paused | Local `knowledge_nodes` / `knowledge_edges` SQL tables act as primary persistent store |

---

## 3. Key Architectural Trade-Offs

1. **Deterministic Verification vs Pure LLM-as-a-Judge**:
   - *Decision*: Use lexical overlap, quantitative regex salience, source reliability heuristics, and opposing-marker rules first, reserving LLM calls for natural dialogue polishing and open-ended Q&A.
   - *Benefit*: Cuts token usage by >70%, avoids Groq/Gemini free-tier 429 throttling, and prevents fabricated citations.
2. **Cloud Neural TTS (`edge-tts`) vs Local Coqui TTS**:
   - *Decision*: Default to `edge-tts` + `imageio-ffmpeg` with Windows SAPI fallback instead of bundling Coqui TTS (`torch` + XTTS weights).
   - *Benefit*: Keeps Python `.venv` lightweight and avoids 3–5 GB RAM/VRAM spikes on an 8 GB Dell G15.
3. **SQLite Local Mode vs Mandatory Docker Compose**:
   - *Decision*: Ship `docker-compose.yml` (Postgres, Redis, Qdrant, Neo4j) for production while defaulting local runs to SQLite + FastAPI `BackgroundTasks`.
   - *Benefit*: Instant zero-Docker startup during development and demos.
