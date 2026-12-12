"""App settings loaded from .env or default local values."""

from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Audible"
    APP_ENV: str = "development"
    DEBUG: bool = True
    SECRET_KEY: str = "audible-dev-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440

    # Database (SQLite by default; switch to PostgreSQL URL in production)
    DATABASE_URL: str = "sqlite:///./data/audible.db"

    # Optional Redis / Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    USE_CELERY: bool = False

    # LLM Settings (runs locally without keys by default)
    LLM_PROVIDER: str = "local"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "llama-3.3-70b-versatile"
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.0-flash"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.1"

    # Search and Graph
    VECTOR_BACKEND: str = "local"
    QDRANT_URL: str = "http://localhost:6333"
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"
    NEO4J_URI: str = ""
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = "password"

    # Audio & Video
    TTS_ENGINE: str = "auto"
    STT_ENGINE: str = "whisper"
    FFMPEG_PATH: str = "ffmpeg"
    MEDIA_DIR: str = "./data/media"

    # Monitoring & CORS
    LANGCHAIN_TRACING_V2: bool = False
    LANGCHAIN_API_KEY: str = ""
    LANGCHAIN_PROJECT: str = "audible"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def cors_origin_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def media_path(self) -> Path:
        folder = Path(self.MEDIA_DIR)
        folder.mkdir(parents=True, exist_ok=True)
        return folder


_settings = Settings()
if _settings.LLM_PROVIDER.lower() == "local":
    if _settings.GROQ_API_KEY.strip():
        _settings.LLM_PROVIDER = "groq"
    elif _settings.GEMINI_API_KEY.strip():
        _settings.LLM_PROVIDER = "gemini"


def get_settings() -> Settings:
    return _settings
