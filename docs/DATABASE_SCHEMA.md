# Database Schema & ER Diagram

## 1. Entity-Relationship Diagram

```mermaid
erDiagram
    USERS ||--o{ EPISODES : owns
    USERS ||--o{ SOURCE_DOCUMENTS : uploads
    USERS ||--o{ CHAT_MESSAGES : sends
    HOST_PROFILES ||--o{ EPISODES : presents
    SOURCE_DOCUMENTS ||--|{ EVIDENCE_PASSAGES : contains
    EPISODES ||--|{ VERIFIED_CLAIMS : verifies
    EPISODES ||--|{ SCRIPT_SEGMENTS : contains
    EPISODES ||--o{ WORKFLOW_RUNS : executes
    WORKFLOW_RUNS ||--|{ AGENT_EXECUTION_LOGS : logs
    EPISODES ||--o{ CHAT_MESSAGES : discusses
    KNOWLEDGE_NODES ||--o{ KNOWLEDGE_EDGES : connects
```

---

## 2. Table Definitions

| Table | Primary Key | Key Columns & Purpose |
| :--- | :--- | :--- |
| `users` | `id` | `email`, `username`, `hashed_password`, `role` (`user`/`editor`/`admin`), `learning_level`, `preferred_language`, `interests` (JSON), `completed_topics` (JSON) |
| `host_profiles` | `id` | `name`, `role_type`, `persona_description`, `speaking_style`, `voice_id`, `pitch_hz`, `speaking_rate`, `humor_level`, `skepticism_level`, `avatar_color`, `language`, `is_default` |
| `source_documents` | `id` | `title`, `source_type` (`url`/`pdf`/`youtube`/`rss`/`text`/`research`), `origin_url`, `author`, `published_at`, `content_hash` (SHA-256 indexed), `raw_text`, `summary`, `reliability_score`, `reliability_notes`, `extracted_tables` |
| `evidence_passages` | `id` | `source_id` (FK -> `source_documents`), `chunk_index`, `text`, `section_label`, `page_or_timestamp`, `embedding` (JSON vector), `keywords` |
| `episodes` | `id` | `title`, `topic`, `status`, `duration_target_min`, `actual_duration_sec`, `difficulty_level`, `language`, `host_a_id`, `host_b_id`, `source_ids`, `research_brief`, `contradictions`, `audio_path`, `audio_mp3_path`, `cover_art_path`, `video_storyboard`, `repurposed_content`, `quality_metrics`, `branch_options`, `play_count` |
| `verified_claims` | `id` | `episode_id` (FK -> `episodes`), `claim_text`, `status` (`verified`/`partially_supported`/`disputed`/`unverified`), `confidence`, `rationale`, `opposing_view`, `evidence_links` (JSON list of `{source_id, passage_id, quote, published_at, url, reliability}`) |
| `script_segments` | `id` | `episode_id` (FK -> `episodes`), `turn_index`, `speaker_name`, `speaker_role`, `emotion`, `text`, `start_sec`, `end_sec`, `claim_ids` (JSON), `pronunciation_score`, `regenerated_count` |
| `workflow_runs` | `id` | `job_id` (unique), `episode_id` (FK), `status`, `current_agent`, `progress_pct`, `require_approval`, `approved`, `total_tokens`, `estimated_cost_usd`, `error_message` |
| `agent_execution_logs` | `id` | `job_id` (indexed), `agent_name`, `status`, `duration_ms`, `tokens_used`, `summary`, `payload` |
| `knowledge_nodes` | `id` | `label` (unique), `node_type`, `description`, `episode_ids`, `source_ids`, `weight` |
| `knowledge_edges` | `id` | `source_node_id` (FK), `target_node_id` (FK), `relation`, `confidence`, `episode_id` |
| `newsroom_monitors` | `id` | `name`, `feed_url`, `topic_filter`, `cadence`, `auto_generate`, `last_checked_at`, `discovered_topics` |
| `chat_messages` | `id` | `episode_id` (FK), `user_id` (FK), `role`, `content`, `citations` (JSON), `branch_topic` |
| `audit_logs` | `id` | `user_id`, `action`, `resource`, `details`, `created_at` |

---

## 3. Migrations & Portability
- Managed via **Alembic** (`backend/alembic/versions/001_initial_schema.py`).
- Works identically on **SQLite** (local dev) and **PostgreSQL 16** (Docker/production) via `DATABASE_URL`.
