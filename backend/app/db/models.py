"""SQLAlchemy ORM models for Audible."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.db.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# 1. User accounts, roles (user / editor / admin), and learning preferences
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    username = Column(String(100), unique=True, index=True, nullable=False)
    full_name = Column(String(150), default="")
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(30), default="user")  # user | editor | admin
    is_active = Column(Boolean, default=True)
    learning_level = Column(String(30), default="intermediate")  # beginner | intermediate | expert
    preferred_language = Column(String(20), default="en")  # en | hi | gu
    interests = Column(JSON, default=list)
    completed_topics = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    episodes = relationship("Episode", back_populates="owner")


# 2. Custom or default AI podcast host personalities and voice settings
class HostProfile(Base):
    __tablename__ = "host_profiles"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    role_type = Column(String(40), default="analytical")  # analytical | curious | skeptic | storyteller
    persona_description = Column(Text, default="")
    speaking_style = Column(String(255), default="Clear, insightful, structured")
    voice_id = Column(String(100), default="en-US-AriaNeural")
    pitch_hz = Column(Float, default=190.0)
    speaking_rate = Column(Float, default=1.0)
    humor_level = Column(Float, default=0.35)
    skepticism_level = Column(Float, default=0.6)
    avatar_color = Column(String(30), default="#6366f1")
    avatar_style = Column(String(50), default="neural-orb")
    language = Column(String(20), default="en")
    is_default = Column(Boolean, default=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


# 3. Uploaded PDFs, web URLs, YouTube transcripts, or text notes with trust score
class SourceDocument(Base):
    __tablename__ = "source_documents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(400), nullable=False)
    source_type = Column(String(40), nullable=False)  # url | pdf | youtube | rss | text | research
    origin_url = Column(String(1000), default="")
    author = Column(String(200), default="Unknown")
    published_at = Column(String(64), default="")
    content_hash = Column(String(64), index=True, nullable=False)
    raw_text = Column(Text, nullable=False)
    summary = Column(Text, default="")
    reliability_score = Column(Float, default=0.75)
    reliability_notes = Column(JSON, default=dict)
    extracted_tables = Column(JSON, default=list)
    metadata_json = Column(JSON, default=dict)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    passages = relationship("EvidencePassage", back_populates="source", cascade="all, delete-orphan")


# 4. Small searchable text chunks extracted from each SourceDocument for RAG
class EvidencePassage(Base):
    __tablename__ = "evidence_passages"

    id = Column(Integer, primary_key=True, index=True)
    source_id = Column(Integer, ForeignKey("source_documents.id", ondelete="CASCADE"), nullable=False)
    chunk_index = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    section_label = Column(String(200), default="")
    page_or_timestamp = Column(String(64), default="")
    embedding = Column(JSON, default=list)
    keywords = Column(JSON, default=list)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    source = relationship("SourceDocument", back_populates="passages")


# 5. Generated podcast episode metadata, scripts, audio/video paths, and metrics
class Episode(Base):
    __tablename__ = "episodes"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(400), nullable=False)
    topic = Column(String(400), default="")
    description = Column(Text, default="")
    status = Column(String(40), default="draft")  # queued | running | awaiting_approval | completed | failed
    duration_target_min = Column(Integer, default=10)
    actual_duration_sec = Column(Float, default=0.0)
    difficulty_level = Column(String(30), default="intermediate")
    language = Column(String(20), default="en")
    host_a_id = Column(Integer, ForeignKey("host_profiles.id"), nullable=True)
    host_b_id = Column(Integer, ForeignKey("host_profiles.id"), nullable=True)
    source_ids = Column(JSON, default=list)
    research_brief = Column(JSON, default=dict)
    contradictions = Column(JSON, default=list)
    audio_path = Column(String(500), default="")
    audio_mp3_path = Column(String(500), default="")
    cover_art_path = Column(String(500), default="")
    video_storyboard = Column(JSON, default=dict)
    repurposed_content = Column(JSON, default=dict)
    quality_metrics = Column(JSON, default=dict)
    branch_options = Column(JSON, default=list)
    play_count = Column(Integer, default=0)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    owner = relationship("User", back_populates="episodes")
    claims = relationship("VerifiedClaim", back_populates="episode", cascade="all, delete-orphan")
    segments = relationship("ScriptSegment", back_populates="episode", cascade="all, delete-orphan")


# 6. Individual factual claims verified against source passages
class VerifiedClaim(Base):
    __tablename__ = "verified_claims"

    id = Column(Integer, primary_key=True, index=True)
    episode_id = Column(Integer, ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False)
    claim_text = Column(Text, nullable=False)
    status = Column(String(40), default="verified")  # verified | partially_supported | disputed | unverified
    confidence = Column(Float, default=0.85)
    rationale = Column(Text, default="")
    opposing_view = Column(Text, default="")
    evidence_links = Column(JSON, default=list)  # [{source_id, passage_id, source_title, quote, published_at, url, reliability}]
    created_at = Column(DateTime(timezone=True), default=utcnow)

    episode = relationship("Episode", back_populates="claims")


# 7. Timestamped dialogue lines spoken by Host A and Host B
class ScriptSegment(Base):
    __tablename__ = "script_segments"

    id = Column(Integer, primary_key=True, index=True)
    episode_id = Column(Integer, ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False)
    turn_index = Column(Integer, nullable=False)
    speaker_name = Column(String(100), nullable=False)
    speaker_role = Column(String(40), default="host_a")
    emotion = Column(String(40), default="curious")
    text = Column(Text, nullable=False)
    start_sec = Column(Float, default=0.0)
    end_sec = Column(Float, default=0.0)
    claim_ids = Column(JSON, default=list)
    pronunciation_score = Column(Float, default=1.0)
    regenerated_count = Column(Integer, default=0)

    episode = relationship("Episode", back_populates="segments")


# 8. Tracks background execution progress (0-100%) of the 15-agent workflow
class WorkflowRun(Base):
    __tablename__ = "workflow_runs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(64), unique=True, index=True, nullable=False)
    episode_id = Column(Integer, ForeignKey("episodes.id", ondelete="CASCADE"), nullable=True)
    status = Column(String(40), default="pending")  # pending | running | awaiting_approval | completed | failed
    current_agent = Column(String(80), default="SupervisorAgent")
    progress_pct = Column(Integer, default=0)
    require_approval = Column(Boolean, default=False)
    approved = Column(Boolean, default=True)
    total_tokens = Column(Integer, default=0)
    estimated_cost_usd = Column(Float, default=0.0)
    error_message = Column(Text, default="")
    started_at = Column(DateTime(timezone=True), default=utcnow)
    finished_at = Column(DateTime(timezone=True), nullable=True)


# 9. Stores timing and status log for each individual agent step
class AgentExecutionLog(Base):
    __tablename__ = "agent_execution_logs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(64), index=True, nullable=False)
    agent_name = Column(String(80), nullable=False)
    status = Column(String(30), default="completed")
    duration_ms = Column(Integer, default=0)
    tokens_used = Column(Integer, default=0)
    summary = Column(Text, default="")
    payload = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow)


# 10. Topic/entity nodes displayed in the Knowledge Graph Explorer
class KnowledgeNode(Base):
    __tablename__ = "knowledge_nodes"

    id = Column(Integer, primary_key=True, index=True)
    label = Column(String(200), unique=True, index=True, nullable=False)
    node_type = Column(String(50), default="concept")  # concept | organization | person | technology | claim | episode
    description = Column(Text, default="")
    episode_ids = Column(JSON, default=list)
    source_ids = Column(JSON, default=list)
    weight = Column(Float, default=1.0)
    created_at = Column(DateTime(timezone=True), default=utcnow)


# 11. Relationships connecting KnowledgeNodes (supports, contradicts, relates_to)
class KnowledgeEdge(Base):
    __tablename__ = "knowledge_edges"

    id = Column(Integer, primary_key=True, index=True)
    source_node_id = Column(Integer, ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False)
    target_node_id = Column(Integer, ForeignKey("knowledge_nodes.id", ondelete="CASCADE"), nullable=False)
    relation = Column(String(80), nullable=False)  # supports | contradicts | relates_to | part_of | authored_by
    confidence = Column(Float, default=0.8)
    episode_id = Column(Integer, nullable=True)


# 12. Saved RSS feeds scanned by the Autonomous AI Newsroom
class NewsroomMonitor(Base):
    __tablename__ = "newsroom_monitors"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(200), nullable=False)
    feed_url = Column(String(1000), nullable=False)
    topic_filter = Column(String(200), default="")
    cadence = Column(String(30), default="daily")  # daily | weekly | manual
    auto_generate = Column(Boolean, default=False)
    last_checked_at = Column(DateTime(timezone=True), nullable=True)
    discovered_topics = Column(JSON, default=list)
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)


# 13. Listener Q&A messages and source citations linked to an episode
class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    episode_id = Column(Integer, ForeignKey("episodes.id", ondelete="CASCADE"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    role = Column(String(20), nullable=False)  # user | assistant
    content = Column(Text, nullable=False)
    citations = Column(JSON, default=list)
    branch_topic = Column(String(200), default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)


# 14. Security audit trail visible to admin users
class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, nullable=True)
    action = Column(String(100), nullable=False)
    resource = Column(String(150), default="")
    details = Column(JSON, default=dict)
    created_at = Column(DateTime(timezone=True), default=utcnow)
