# API Documentation (`v1`)

Base URL: `http://localhost:8000` | Interactive Swagger UI: `http://localhost:8000/docs`

---

## 1. Authentication & User Profile
| Method | Endpoint | Auth | Description |
| :--- | :--- | :--- | :--- |
| `POST` | `/api/v1/auth/register` | Public | Register user with learning level (`beginner`/`intermediate`/`expert`), language (`en`/`hi`/`gu`), and interests |
| `POST` | `/api/v1/auth/login` | Public | Authenticate via username or email; returns JWT Bearer token + user profile |
| `GET` | `/api/v1/auth/me` | JWT | Retrieve authenticated user profile |
| `PATCH` | `/api/v1/auth/me` | JWT | Update full name, learning level, preferred language, and interests |

## 2. Content Ingestion & Sources
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/sources` | List all ingested source documents with credibility scores |
| `POST` | `/api/v1/sources/ingest` | Ingest URL, YouTube transcript, or raw text with SHA-256 deduplication and passage chunking |
| `POST` | `/api/v1/sources/upload-pdf` | Upload PDF or TXT document (`multipart/form-data`), extract pages, score credibility, and chunk |
| `GET` | `/api/v1/sources/{source_id}/passages` | Inspect chunked `EvidencePassage` segments for a source |
| `DELETE` | `/api/v1/sources/{source_id}` | Delete source document and cascade-delete its passages |

## 3. AI Digital Twin Hosts
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/hosts` | List configured AI hosts |
| `POST` | `/api/v1/hosts` | Create custom AI Digital Twin host (personality, pitch Hz, speaking rate, language, voice ID) |
| `DELETE` | `/api/v1/hosts/{host_id}` | Delete custom host (default seeded hosts are protected) |

## 4. Episodes, Script Editor & Multimedia Assets
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/api/v1/episodes/generate` | Launch async 15-agent workflow (`topic`, `source_ids`, `urls`, `raw_text`, `duration_target_min`, `difficulty_level`, `language`, `format_mode`, `conversation_intensity`, `require_approval`) |
| `POST` | `/api/v1/episodes/{episode_id}/follow-up` | Spawn a follow-up episode reusing parent sources around a new `focus_topic` |
| `GET` | `/api/v1/episodes` | List all episodes with claim counts and status |
| `GET` | `/api/v1/episodes/{episode_id}` | Full episode detail: hosts, synchronized script segments, verified claims with evidence links, research brief, contradictions, video storyboard, and repurposed assets |
| `DELETE` | `/api/v1/episodes/{episode_id}` | Delete episode and cascade-delete claims, segments, and chat |
| `POST` | `/api/v1/episodes/{episode_id}/segments` | Add a new dialogue turn to script |
| `PATCH` | `/api/v1/episodes/{episode_id}/segments/{segment_id}` | Edit turn text, emotion, or speaker |
| `DELETE` | `/api/v1/episodes/{episode_id}/segments/{segment_id}` | Delete a dialogue turn |
| `POST` | `/api/v1/episodes/{episode_id}/reproduce-audio` | Re-synthesize normalized multi-speaker audio and update timestamps |
| `GET` | `/api/v1/episodes/{episode_id}/audio?format=wav|mp3` | Stream or download WAV or MP3 podcast audio |
| `GET` | `/api/v1/episodes/{episode_id}/cover` | Fetch generated episode SVG cover art |
| `GET` | `/api/v1/episodes/{episode_id}/captions.srt` | Download synchronized SRT subtitles |
| `GET` | `/api/v1/episodes/{episode_id}/video.mp4?aspect=16:9|9:16` | Render and download H.264 MP4 video |

## 5. Interactive Podcast Chat
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/episodes/{episode_id}/chat` | Retrieve episode chat history |
| `POST` | `/api/v1/episodes/{episode_id}/chat` | Ask question (`mode`: `qa`, `simplify`, `opposing_view`, `compare_previous`, `branch`) grounded in retrieved evidence |

## 6. Workflows, WebSockets, Knowledge Graph, Newsroom & Admin
| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/api/v1/workflows` | List recent workflow runs |
| `GET` | `/api/v1/workflows/{job_id}` | Get workflow state and step-by-step agent execution logs |
| `POST` | `/api/v1/workflows/{job_id}/approve` | Approve paused script at human checkpoint and resume audio production |
| `WS` | `/ws/jobs/{job_id}` | Real-time agent progress notifications |
| `GET` | `/api/v1/knowledge-graph?q=...` | Query entity nodes and semantic edges |
| `GET` / `POST` / `DELETE` | `/api/v1/newsroom` | Manage RSS newsroom monitors |
| `POST` | `/api/v1/newsroom/{monitor_id}/scan` | Scan RSS feed and discover ranked topics |
| `GET` | `/api/v1/analytics` | Aggregate counts, evaluation metrics, and token/cost telemetry |
| `GET` | `/api/v1/recommendations` | Personalized topic suggestions by user interests and graph centrality |
| `GET` / `PATCH` | `/api/v1/settings` | Inspect and update runtime LLM provider, TTS engine, and API keys |
| `GET` | `/api/v1/admin/overview` | Role-protected (`admin`) user directory and audit log trail |
| `PATCH` | `/api/v1/admin/users/{user_id}/role` | Update user role (`user`, `editor`, `admin`) |
| `GET` | `/health` & `/metrics` | Health check and Prometheus metrics |
