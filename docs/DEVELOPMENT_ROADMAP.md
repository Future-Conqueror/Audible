# Development Roadmap, Milestones & Risk Management

## 1. Milestone Plan & Acceptance Criteria

### Milestone 1 — Working MVP (Core Ingestion-to-Audio Pipeline)
- **Scope**: Auth/RBAC, SQLite/Postgres schema, URL/PDF/YouTube/text ingestion, hybrid RAG, 2-host script generation, neural TTS (`edge-tts` + SAPI + FFmpeg WAV/MP3), and main React dashboard.
- **Acceptance Criteria**:
  1. Submitting a URL, PDF, or topic produces a playable `.wav` and `.mp3` episode with 2 distinct voices.
  2. SHA-256 deduplication prevents duplicate document storage.
  3. Automated `pytest` verifies auth, ingestion, and end-to-end episode generation.

### Milestone 2 — Differentiation (LangGraph, Traceability & Knowledge Graph)
- **Scope**: 15-node LangGraph `StateGraph`, WebSocket workflow monitor, human approval checkpoint, `FactVerificationAgent`, `ContradictionDetectionAgent`, clickable Claim-to-Conversation Traceability Drawer, interactive source-grounded Q&A (`compare_previous`, `simplify`, `opposing_view`, follow-up episodes), and Knowledge Graph Explorer.
- **Acceptance Criteria**:
  1. Clicking any cited transcript turn displays exact supporting quotes, source URL, publication date, verification status, confidence score, and opposing caveats.
  2. Chat answers cite episode passages and explicitly state when evidence is missing.
  3. Knowledge Graph displays cross-episode entity/relation connections.

### Milestone 3 — Innovation (Video, Personalization, Newsroom & Analytics)
- **Scope**: Synchronized 16:9 & 9:16 avatar/caption video stage + `.mp4` H.264 export + `.srt` + SVG cover art, user learning preferences (`beginner`/`intermediate`/`expert`, `en`/`hi`/`gu`), Autonomous RSS Newsroom scanner, multi-format content repurposing (blog, newsletter, LinkedIn, Instagram, notes), analytics benchmark view, and Docker/CI packaging.
- **Acceptance Criteria**:
  1. Users can download `.mp4`, `.srt`, `.svg`, `.wav`, `.mp3`, and `.md` repurposed assets from one episode.
  2. RSS monitors scan feeds and launch episode generation from discovered topics.
  3. Frontend Vitest + TypeScript build and Backend pytest suite pass cleanly.

---

## 2. Risks, Constraints & Mitigation

| Risk / Bottleneck | Impact | Mitigation |
| :--- | :--- | :--- |
| **8 GB RAM exhaustion on Dell G15** | System slowdown if Docker + local LLMs + PyTorch run together | Default local mode uses SQLite + cloud free-tier inference + `edge-tts` (< 300 MB total RAM) |
| **External website scraping blocks (403/CAPTCHA)** | URL ingestion fails on protected sites | Fallback to raw text paste, PDF upload, or live Wikipedia/arXiv APIs |
| **Groq/Gemini rate limits (429)** | Workflow interruption under heavy usage | Deterministic local synthesis fallback ensures generation never stalls |
| **Edge-TTS offline failure** | No cloud speech synthesis without internet | Automatic Windows SAPI (`System.Speech`) offline speech fallback |
| **Evaluation metric validity** | Heuristic baseline offsets are not empirical benchmarks | Clearly label baseline offsets as estimates until evaluated against a curated multi-paper test set |
