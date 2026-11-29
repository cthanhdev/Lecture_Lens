"""
Tests for JobStore Deep Module (`lecturelens.stores.job_store`).
Verifies create, get, list_by_lecture, async progress reporting, clamping,
and mark_interrupted_jobs_failed() crash recovery.
"""
import uuid
import pytest

from lecturelens.stores.job_store import CompositeJobStore, InMemoryJobStore


@pytest.mark.asyncio
async def test_inmemory_job_store_lifecycle_and_clamping():
    store = InMemoryJobStore()
    lecture_id = uuid.uuid4()
    job = store.create(lecture_id)

    assert job.lecture_id == lecture_id
    assert job.status == "QUEUED"
    assert job.progress_percentage == 0
    assert job.started_at is None
    assert job.completed_at is None

    ok1 = await store.report(job.id, "PROCESSING_STT", 15)
    assert ok1 is True
    mid = store.get(job.id)
    assert mid is not None
    assert mid.status == "PROCESSING_STT"
    assert mid.progress_percentage == 15
    assert mid.started_at is not None
    assert mid.completed_at is None

    ok2 = await store.report(job.id, "READY", 140)
    assert ok2 is True
    done = store.get(job.id)
    assert done is not None
    assert done.status == "READY"
    assert done.progress_percentage == 100
    assert done.completed_at is not None

    assert len(store.records) == 2
    assert len(store.list_by_lecture(lecture_id)) == 1


@pytest.mark.asyncio
async def test_job_store_mark_interrupted_jobs_failed():
    store = InMemoryJobStore()
    lecture_id = uuid.uuid4()
    queued_job = store.create(lecture_id)
    running_job = store.create(lecture_id)
    ready_job = store.create(lecture_id)

    await store.report(running_job.id, "CHUNKING", 82)
    await store.report(ready_job.id, "READY", 100)

    recovered = store.mark_interrupted_jobs_failed("Interrupted by test restart")
    assert recovered == 2

    q_after = store.get(queued_job.id)
    r_after = store.get(running_job.id)
    d_after = store.get(ready_job.id)
    assert q_after is not None and q_after.status == "FAILED"
    assert q_after.error_message == "Interrupted by test restart"
    assert r_after is not None and r_after.status == "FAILED"
    assert d_after is not None and d_after.status == "READY"


@pytest.mark.asyncio
async def test_composite_job_store_memory_only():
    mem = InMemoryJobStore()
    composite = CompositeJobStore(memory_store=mem, postgres_store=None, enable_postgres=False)
    lecture_id = uuid.uuid4()
    job = composite.create(lecture_id)
    await composite.report(job.id, "EMBEDDING", 92)

    fetched = composite.get(job.id)
    assert fetched is not None
    assert fetched.status == "EMBEDDING"
    assert fetched.progress_percentage == 92
    assert composite.mark_interrupted_jobs_failed() == 1
