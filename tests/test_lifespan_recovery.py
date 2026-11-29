"""
Tests for FastAPI lifespan startup crash recovery.
Verifies in-progress ingest jobs are automatically marked FAILED on startup.
"""
import pytest
from fastapi.testclient import TestClient

from lecturelens.dependencies import get_job_store
from lecturelens.main import app
from lecturelens.stores.job_store import InMemoryJobStore
from lecturelens.stores.lecture_store import InMemoryLectureStore


@pytest.mark.asyncio
async def test_lifespan_startup_marks_interrupted_jobs_failed(monkeypatch):
    lecture_store = InMemoryLectureStore()
    job_store = InMemoryJobStore()

    lec = lecture_store.create(
        title="Interrupted Lecture",
        original_filename="lec.wav",
        file_extension="wav",
    )
    interrupted_job = job_store.create(lec.id, status="PROCESSING_STT")
    await job_store.report(interrupted_job.id, "CHUNKING", 82)
    completed_job = job_store.create(lec.id, status="QUEUED")
    await job_store.report(completed_job.id, "READY", 100)

    monkeypatch.setattr("lecturelens.main.get_job_store", lambda: job_store)
    with TestClient(app) as client:
        health = client.get("/api/v1/health")
        assert health.status_code == 200

    after_interrupted = job_store.get(interrupted_job.id)
    after_completed = job_store.get(completed_job.id)
    assert after_interrupted is not None
    assert after_interrupted.status == "FAILED"
    assert "Interrupted" in (after_interrupted.error_message or "")
    assert after_completed is not None
    assert after_completed.status == "READY"
