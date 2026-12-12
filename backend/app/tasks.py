"""Optional Celery worker configuration for distributed background podcast generation."""

from app.core.config import get_settings

settings = get_settings()

try:
    from celery import Celery

    celery_app = Celery("audible", broker=settings.REDIS_URL, backend=settings.REDIS_URL)

    @celery_app.task(name="audible.generate_episode")
    def celery_generate_episode(initial_state: dict):
        from app.agents.workflow import run_podcast_workflow
        from app.db.database import SessionLocal

        db = SessionLocal()
        try:
            return run_podcast_workflow(db, initial_state)
        finally:
            db.close()

except Exception:
    celery_app = None
