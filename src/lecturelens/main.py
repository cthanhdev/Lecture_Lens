"""
Main FastAPI entry point for LectureLens Core Backend (`/api/v1/*`).
"""
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from lecturelens.api import health, jobs, lectures, rag
from lecturelens.config import get_settings
from lecturelens.dependencies import get_job_store

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("lecturelens")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    Application lifespan manager.
    Marks any interrupted in-progress ingest jobs as FAILED on startup.
    """
    logger.info("Initializing LectureLens Core Backend...")
    try:
        recovered = get_job_store().mark_interrupted_jobs_failed()
        if recovered:
            logger.warning("Startup crash recovery marked %d interrupted job(s) as FAILED.", recovered)
    except Exception as exc:
        logger.warning("Startup crash recovery skipped due to store error: %s", exc)
    yield
    logger.info("Shutting down LectureLens Core Backend. Releasing resources...")


settings = get_settings()

app = FastAPI(
    title="LectureLens Core Backend",
    description="Privacy-First On-Premise Vietnamese Lecture ASR & 2-Stage Neural RAG Core API",
    version="2.0.0",
    docs_url="/docs",
    openapi_url="/openapi.json",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(lectures.router)
app.include_router(jobs.router)
app.include_router(rag.router)
