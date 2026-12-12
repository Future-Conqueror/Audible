export interface User {
  id: number;
  email: string;
  username: string;
  full_name: string;
  role: "user" | "editor" | "admin";
  is_active: boolean;
  learning_level: "beginner" | "intermediate" | "expert";
  preferred_language: "en" | "hi" | "gu";
  interests: string[];
  completed_topics: string[];
}

export interface HostProfile {
  id: number;
  name: string;
  role_type: string;
  persona_description: string;
  speaking_style: string;
  voice_id: string;
  pitch_hz: number;
  speaking_rate: number;
  humor_level: number;
  skepticism_level: number;
  avatar_color: string;
  avatar_style: string;
  language: string;
  is_default: boolean;
}

export interface SourceDocument {
  id: number;
  title: string;
  source_type: string;
  origin_url: string;
  author: string;
  published_at: string;
  content_hash: string;
  summary: string;
  reliability_score: number;
  reliability_notes: Record<string, unknown>;
  extracted_tables: unknown[];
  created_at: string;
}

export interface EvidenceLink {
  source_id: number;
  passage_id: number;
  source_title: string;
  quote: string;
  published_at: string;
  url: string;
  reliability: number;
  match_score?: number;
}

export interface VerifiedClaim {
  id: number;
  episode_id: number;
  claim_text: string;
  status: "verified" | "partially_supported" | "disputed" | "unverified";
  confidence: number;
  rationale: string;
  opposing_view: string;
  evidence_links: EvidenceLink[];
}

export interface ScriptSegment {
  id: number;
  episode_id: number;
  turn_index: number;
  speaker_name: string;
  speaker_role: string;
  emotion: string;
  text: string;
  start_sec: number;
  end_sec: number;
  claim_ids: number[];
  pronunciation_score: number;
  regenerated_count: number;
}

export interface EpisodeSummary {
  id: number;
  title: string;
  topic: string;
  description: string;
  status: string;
  duration_target_min: number;
  actual_duration_sec: number;
  difficulty_level: string;
  language: string;
  claims_count: number;
  quality_metrics: Record<string, any>;
  has_audio: boolean;
  play_count: number;
  created_at: string;
}

export interface EpisodeDetail {
  episode: EpisodeSummary & {
    research_brief: Record<string, any>;
    contradictions: Array<Record<string, string>>;
    video_storyboard: Record<string, any>;
    repurposed_content: Record<string, any>;
    branch_options: string[];
    has_mp3: boolean;
    has_cover: boolean;
  };
  hosts: { host_a: HostProfile | null; host_b: HostProfile | null };
  segments: ScriptSegment[];
  claims: VerifiedClaim[];
  sources: SourceDocument[];
  workflow_run: WorkflowRun | null;
}

export interface WorkflowRun {
  id: number;
  job_id: string;
  episode_id: number | null;
  status: string;
  current_agent: string;
  progress_pct: number;
  require_approval: boolean;
  approved: boolean;
  total_tokens: number;
  estimated_cost_usd: number;
  error_message: string;
  started_at: string;
}

export interface AgentLog {
  id: number;
  job_id: string;
  agent_name: string;
  status: string;
  duration_ms: number;
  tokens_used: number;
  summary: string;
  created_at: string;
}

export interface KnowledgeNode {
  id: number;
  label: string;
  node_type: string;
  description: string;
  episode_ids: number[];
  weight: number;
}

export interface KnowledgeEdge {
  id: number;
  source_node_id: number;
  target_node_id: number;
  relation: string;
  confidence: number;
}

export interface ChatMessage {
  id: number;
  role: "user" | "assistant";
  content: string;
  citations: Array<{
    source_id: number;
    source_title: string;
    quote: string;
    published_at: string;
    score: number;
  }>;
  created_at: string;
}

export interface NewsroomMonitor {
  id: number;
  name: string;
  feed_url: string;
  topic_filter: string;
  cadence: string;
  auto_generate: boolean;
  last_checked_at: string | null;
  discovered_topics: Array<{ topic: string; link?: string; published?: string; score: number }>;
}
