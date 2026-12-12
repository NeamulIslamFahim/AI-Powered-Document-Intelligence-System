import logging
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import models
from app.ai.extraction import _retry_delay
from app.api.v1.documents import router as documents_router
from app.api.v1.verification import router as verification_router
from app.config import settings
from app.core.database import Base, SessionLocal, engine
from app.models import Document, ProcessingJob
from app.storage import migrate_local_files_to_database

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("document-intelligence")
MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "database" / "migrations"


def initialize_database():
    Base.metadata.create_all(bind=engine)
    with engine.begin() as connection:
        connection.execute(text(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version VARCHAR(255) PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP)"
        ))
        for migration in sorted(MIGRATIONS_DIR.glob("*.sql")):
            version = migration.name
            applied = connection.execute(
                text("SELECT 1 FROM schema_migrations WHERE version = :version"),
                {"version": version},
            ).first()
            if applied:
                continue
            for statement in migration.read_text(encoding="utf-8").split(";"):
                if statement.strip():
                    connection.exec_driver_sql(statement)
            connection.execute(
                text("INSERT INTO schema_migrations (version) VALUES (:version)"),
                {"version": version},
            )
    migrate_local_files_to_database()
    recover_rate_limited_jobs()


def recover_rate_limited_jobs():
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        jobs = db.query(ProcessingJob).filter(
            ProcessingJob.job_status == "needs_review",
            ProcessingJob.error_message.ilike("%Groq invoice extraction failed (HTTP 429)%"),
            ProcessingJob.error_message.ilike("%tokens per day%"),
        ).all()
        for job in jobs:
            delay = _retry_delay(job.error_message or "")
            job.available_at = now + timedelta(seconds=delay + 15)
            job.job_status = "queued"
            job.progress = 45
            job.completed_at = None
            document = db.get(Document, job.document_id)
            if document is not None:
                document.processing_status = "queued"
                document.error_message = f"Groq daily token limit reached; automatically retrying after {job.available_at.isoformat()}."
            job.error_message = f"Groq daily token limit reached; automatically retrying after {job.available_at.isoformat()}."
        if jobs:
            logger.info("Scheduled %d documents for retry after Groq daily token quota reset", len(jobs))
            db.commit()


@asynccontextmanager
async def lifespan(_app):
    initialize_database()
    yield


app = FastAPI(title="Document Intelligence API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def optional_api_key(request: Request, call_next):
    mutation = request.url.path.startswith("/api/v1/") and request.method not in {"GET", "HEAD", "OPTIONS"}
    if settings.api_auth_token and mutation and request.headers.get("x-api-key") != settings.api_auth_token:
        return JSONResponse(status_code=401, content={"detail": "A valid X-API-Key header is required."})
    return await call_next(request)


@app.exception_handler(Exception)
async def unhandled_error(request: Request, exc: Exception):
    logger.exception("Unhandled API error for %s", request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An internal server error occurred."})


app.include_router(documents_router, prefix="/api/v1")
app.include_router(verification_router)


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception:
        logger.exception("Database health check failed")
        return JSONResponse(status_code=503, content={"status": "degraded", "database": "unavailable"})
