"""FastAPI Application Entrypoint for Audible."""

from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes import router as api_router
from app.core.config import get_settings
from app.core.logging_config import logger
from app.db.database import Base, SessionLocal, engine
from app.db.seed import seed_database
from app.services.ws_manager import ws_manager

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Initializing Audible database and seeding defaults...")
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Autonomous Knowledge-to-Media Intelligence Platform with Claim-to-Conversation Traceability",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)


@app.api_route("/health", methods=["GET", "HEAD"])
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "llm_provider": settings.LLM_PROVIDER}


@app.websocket("/ws/jobs/{job_id}")
async def workflow_ws_root(websocket: WebSocket, job_id: str):
    await ws_manager.connect(job_id, websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        ws_manager.disconnect(job_id, websocket)


@app.get("/metrics")
def prometheus_metrics():
    try:
        from prometheus_client import generate_latest

        return PlainTextResponse(generate_latest().decode("utf-8"), media_type="text/plain")
    except Exception:
        return PlainTextResponse("# Audible metrics active\naudible_up 1\n", media_type="text/plain")


# Serve built React frontend in single-container production (e.g. Render)
STATIC_DIR = Path(__file__).resolve().parents[1] / "static"
if (STATIC_DIR / "index.html").exists():
    if (STATIC_DIR / "assets").exists():
        app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.api_route("/{full_path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path.startswith(("api/", "ws/")):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = (STATIC_DIR / full_path).resolve()
        if full_path and candidate.is_file() and STATIC_DIR.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(STATIC_DIR / "index.html")
