"""Pydantic request and response schemas."""

from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserCreate(BaseModel):
    email: EmailStr
    username: str = Field(min_length=3, max_length=60)
    password: str = Field(min_length=6, max_length=128)
    full_name: str = ""
    learning_level: str = "intermediate"
    preferred_language: str = "en"
    interests: List[str] = Field(default_factory=list)


class UserLogin(BaseModel):
    username_or_email: str
    password: str


class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    learning_level: Optional[str] = None
    preferred_language: Optional[str] = None
    interests: Optional[List[str]] = None


class UserOut(BaseModel):
    id: int
    email: str
    username: str
    full_name: str
    role: str
    is_active: bool
    learning_level: str
    preferred_language: str
    interests: List[str]
    completed_topics: List[str]
    created_at: datetime

    model_config = {"from_attributes": True}


class HostProfileCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    role_type: str = "analytical"
    persona_description: str = ""
    speaking_style: str = "Clear, analytical, structured"
    voice_id: str = "en-US-AriaNeural"
    pitch_hz: float = Field(default=195.0, ge=80.0, le=350.0)
    speaking_rate: float = Field(default=1.0, ge=0.7, le=1.4)
    humor_level: float = Field(default=0.35, ge=0.0, le=1.0)
    skepticism_level: float = Field(default=0.6, ge=0.0, le=1.0)
    avatar_color: str = "#6366f1"
    avatar_style: str = "neural-orb"
    language: str = "en"


class HostProfileOut(HostProfileCreate):
    id: int
    is_default: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class SourceIngestRequest(BaseModel):
    title: Optional[str] = None
    source_type: str = "url"  # url | youtube | rss | text | research
    origin_url: str = ""
    raw_text: str = ""
    author: str = ""
    published_at: str = ""


class SourceDocumentOut(BaseModel):
    id: int
    title: str
    source_type: str
    origin_url: str
    author: str
    published_at: str
    content_hash: str
    summary: str
    reliability_score: float
    reliability_notes: Dict[str, Any]
    extracted_tables: List[Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class PodcastGenerateRequest(BaseModel):
    title: Optional[str] = None
    topic: str = Field(default="", max_length=400)
    source_ids: List[int] = Field(default_factory=list)
    urls: List[str] = Field(default_factory=list)
    raw_text: str = ""
    duration_target_min: int = Field(default=10)
    difficulty_level: str = "intermediate"  # beginner | intermediate | expert
    language: str = "en"  # en | hi | gu
    host_a_id: Optional[int] = None
    host_b_id: Optional[int] = None
    format_mode: str = "debate"  # debate | educational
    conversation_intensity: str = "balanced"  # calm | balanced | intense
    require_approval: bool = False
    generate_video_assets: bool = True


class ScriptSegmentUpdate(BaseModel):
    text: Optional[str] = None
    emotion: Optional[str] = None
    speaker_name: Optional[str] = None


class ScriptSegmentCreate(BaseModel):
    speaker_name: str = Field(min_length=1, max_length=100)
    speaker_role: str = "host_b"
    emotion: str = "curious"
    text: str = Field(min_length=2, max_length=4000)


class FollowUpRequest(BaseModel):
    focus_topic: str = Field(min_length=3, max_length=400)
    duration_target_min: int = 5


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    mode: str = "qa"  # qa | tutor_explain | simplify | analogy | quiz_me | opposing_view | compare_previous | branch | follow_up


class NewsroomCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    feed_url: str
    topic_filter: str = ""
    cadence: str = "daily"
    auto_generate: bool = False


class SettingsUpdate(BaseModel):
    llm_provider: Optional[str] = None
    groq_api_key: Optional[str] = None
    groq_model: Optional[str] = None
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None
    ollama_model: Optional[str] = None
    tts_engine: Optional[str] = None
    vector_backend: Optional[str] = None
