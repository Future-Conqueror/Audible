# Audible — Student Guide & Code Walkthrough

A beginner-friendly guide to explain **how the project works**, **what each file does**, and **how to demonstrate every feature** to your project guide / examiner.

---

## 1. How the Project Works (5 Simple Steps)

1. **Collect Input (`Sources & Feeds` / `Create Podcast`)**
   - You give the app a blog URL (including Wikipedia), a `.pdf` / `.txt` file, a YouTube video URL, an RSS feed item, or a plain topic.
   - `backend/app/services/ingestion.py` extracts clean text, scores source reliability, creates a SHA-256 hash to block duplicate uploads, and splits text into small overlapping chunks (`EvidencePassage`).

2. **Search & Verify Facts (`RAG + Verification`)**
   - `backend/app/services/rag.py` finds the best matching chunks for the topic using vector cosine similarity + keyword overlap.
   - `backend/app/services/traceability.py` extracts claims, detects opposing viewpoints (`ContradictionDetectionAgent`), and saves evidence links + confidence scores (`VerifiedClaim`).

3. **Run the 15-Step Pipeline (`backend/app/agents/workflow.py`)**
   - LangGraph runs 15 sequential nodes (with an optional human-approval pause before audio):
     1. `SupervisorAgent` — marks the job running.
     2. `TrendDiscoveryAgent` — lists 3 research angles for the topic.
     3. `ResearchAgent` — gathers URL/PDF/text/live Wikipedia & arXiv sources.
     4. `SourceReliabilityAgent` — calculates average source credibility.
     5. `RAGAgent` — retrieves top relevant passages.
     6. `ContradictionDetectionAgent` — finds opposing viewpoints & trade-offs.
     7. `FactVerificationAgent` — links each claim back to exact source quotes.
     8. `KnowledgeGraphAgent` — updates topic/entity nodes & connections.
     9. `AudiencePersonalizationAgent` — adjusts turn count (`5m / 10m / 20m / 30m`) & depth (`Beginner / Intermediate / Expert`).
     10. `ScriptwritingAgent` — puts core breakthroughs first and pairs each Host A answer with a unique Host B question.
     11. `DebateAgent` — adds balanced debate counterpoints or beginner takeaways.
     12. `HostAAgent` — tracks analytical presenter turns.
     13. `HostBAgent` — adds natural closing and guarantees alternating speakers.
     14. `AudioProductionAgent` — converts each turn to voice (`edge-tts` / Windows SAPI / DSP tone) and builds `.wav` + `.mp3`.
     15. `QualityEvaluationAgent` — saves cover SVG, `.srt` subtitles, blog/social drafts, and quality metrics.

4. **Produce Audio, Video & Posts (`backend/app/services/audio_production.py`, `media_repurposing.py`)**
   - Generates distinct male/female voices with exact start/end timestamps (`start_sec`, `end_sec`) so the transcript highlights in sync with playback.
   - Creates `.mp4` videos (`16:9` YouTube or `9:16` Shorts via FFmpeg), `.srt` subtitles, SVG cover art, and blog/newsletter/LinkedIn/Instagram posts.

5. **Listen, Inspect Evidence & Ask Questions (`Listen & Chat`)**
   - Clicking any transcript line opens its verified claim and original source quote.
   - Asking questions in the chat (`backend/app/services/chat_service.py`) searches the episode's stored passages using stemming + synonyms, explains terms in simple language, builds beginner analogies, or refuses cleanly when the sources don't cover a question.

---

## 2. File-by-File Map (Easy to Explain)

### Backend (`backend/app/`)
- `main.py` — Starts the FastAPI app, creates SQLite tables, seeds sample data, and exposes `/health` and WebSocket routes.
- `core/config.py` — Reads settings from `.env` (database URL, optional Groq/Gemini keys, TTS engine).
- `core/security.py` — Password hashing (`bcrypt` / `PBKDF2`), JWT login tokens, HTML sanitization, and admin/editor role checks.
- `db/models.py` — Defines all 13 database tables (`User`, `Episode`, `SourceDocument`, `EvidencePassage`, `VerifiedClaim`, `ScriptSegment`, etc.).
- `db/seed.py` — Seeds default hosts (`Dr. Aria Vance`, `Leo Sterling`, `Meera Patel`) and starter episodes on first launch.
- `api/routes.py` — All REST & WebSocket endpoints (`/api/v1/auth/...`, `/sources/...`, `/episodes/...`, `/workflows/...`, `/newsroom/...`, `/analytics`, `/admin/...`).
- `agents/workflow.py` — The 15-node LangGraph pipeline coordinating research, fact-checking, script generation, and audio rendering.
- `services/ingestion.py` — Extracts text from web URLs, Wikipedia API, PDFs, YouTube transcripts, and RSS feeds.
- `services/rag.py` — Converts text to vectors and ranks matching source chunks.
- `services/traceability.py` — Extracts claims, finds opposing viewpoints, and links claims to source quotes.
- `services/audio_production.py` — Generates multi-host speech (`.wav` and `.mp3`) and measures turn timestamps.
- `services/media_repurposing.py` — Generates `.srt` captions, `.svg` cover art, `.mp4` video, and blog/social posts.
- `services/chat_service.py` — Handles source-grounded Q&A, analogies, simplification, and episode comparison.
- `services/knowledge_graph.py` — Builds cross-episode topic/entity nodes and edges.
- `services/llm_provider.py` — Optional wrapper for Groq / Gemini / Ollama, with free local fallback + English/Hindi/Gujarati translation helpers.
- `tests/test_platform.py` — Automated `pytest` test suite checking auth, ingestion, 15-agent flow, multilingual chat, and traceability.

### Frontend (`frontend/src/`)
- `App.tsx` — Main layout with sidebar navigation, episode switcher, and Sign In / Profile modal.
- `api/client.ts` — Helper functions calling backend `/api/v1/...` endpoints.
- `pages/DashboardPage.tsx` — Summary cards (accuracy, grounded rate, verified claims) and recent episodes.
- `pages/GeneratorPage.tsx` — Form to generate new podcasts (topic, URLs, PDF, duration, level, language, hosts).
- `pages/PlayerTraceabilityPage.tsx` — Audio player, clickable transcript editor, Evidence Explorer (`Turn Trace` / `All Claims`), and Interactive Q&A chat.
- `pages/IngestionPage.tsx` — Upload PDF/TXT, paste URLs/YouTube links, scan RSS newsroom feeds, and inspect source chunks.
- `pages/WorkflowMonitorPage.tsx` — Live 15-agent progress matrix, execution times, and human-approval button.
- `pages/StudiosPage.tsx` — Create custom AI hosts, preview 16:9 / 9:16 video + captions, download `.mp4`/`.srt`, and copy repurposed posts.
- `pages/KnowledgeGraphPage.tsx` — Interactive topic/entity graph + searchable Podcast Library.
- `pages/AnalyticsAdminPage.tsx` — Benchmark chart, LLM/TTS provider toggles, and Admin role & audit panel.

---

## 3. Quick 5-Minute Demo Flow for Your Guide
1. **Start App**: Double-click `start.bat` and open `http://localhost:5173`.
2. **Ingest a Source**: Open **Sources & Feeds**, click **Load Demo Text** → **Ingest & Chunk**, then click it once more to demonstrate **SHA-256 duplicate detection**. Also click **Scan** on `arXiv AI & Systems Watch` to show live RSS feed discovery.
3. **Generate Podcast**: Go to **Create Podcast**, click **Load Demo Scenario** (or attach your ingested source), pick **Beginner** + **Educational**, and click **Generate Podcast**.
4. **Show Live Agents**: Watch **Agent Monitor** complete all 15 steps with millisecond timings, then click **Open in Player**.
5. **Show Signature Innovation (Traceability + Q&A)**: In **Listen & Chat**, play the audio, click any transcript line to inspect its verified source quote in **Turn Trace**, and ask a grounded question + an out-of-scope question (to show it refuses to hallucinate).
6. **Show Video, Hosts & Admin**: Show **Hosts, Video & Posts** (16:9 / 9:16 toggle + Blog/LinkedIn pack) and sign in with an admin account on **Analytics & Settings** to show role-based access control and audit logs.

---

## 4. Common Viva Questions & Simple Answers
- **Q: How is this different from basic text-to-speech?**
  - *A:* Normal TTS just reads pasted text aloud. Audible researches sources, extracts & verifies claims, detects counterpoints, writes a structured two-host discussion, links every spoken line to its original paragraph, and supports source-grounded Q&A.
- **Q: Why use LangGraph?**
  - *A:* LangGraph lets us pass a shared state dictionary cleanly through 15 small, focused steps with conditional pauses (like waiting for human approval before rendering audio) and per-step timing logs.
- **Q: Does it require paid API keys?**
  - *A:* No. Everything runs 100% locally for free using deterministic NLP + hybrid vector search + `edge-tts`/Windows SAPI + bundled FFmpeg. Groq or Gemini keys are completely optional in **Analytics & Settings**.
- **Q: How do you prevent AI hallucinations in Q&A?**
  - *A:* `chat_service.py` checks keyword/synonym overlap against only the episode's indexed `EvidencePassage` chunks; if no source matches a query (like an unrelated future cost figure), it refuses to guess and suggests topics covered in the sources.
- **Q: How is security handled?**
  - *A:* Passwords are hashed (never stored in plain text), login uses JWT bearer tokens, inputs are sanitized against `<script>`/HTML injection, and Admin endpoints require `role == "admin"`.
