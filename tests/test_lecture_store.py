"""
Tests for LectureStore Deep Module (`lecturelens.stores.lecture_store`).
Verifies CRUD, pagination, status filtering, status/metadata updates, and delete.
"""
import uuid

from lecturelens.stores.lecture_store import CompositeLectureStore, InMemoryLectureStore


def test_inmemory_lecture_store_crud_and_pagination():
    store = InMemoryLectureStore()
    job_1 = uuid.uuid4()
    job_2 = uuid.uuid4()
    job_3 = uuid.uuid4()

    lec_1 = store.create(
        title="Lecture 1",
        original_filename="lec1.wav",
        file_extension=".wav",
        language="vi",
        latest_job_id=job_1,
        metadata={"course": "CS101"},
    )
    lec_2 = store.create(
        title="Lecture 2",
        original_filename="lec2.mp3",
        file_extension="mp3",
        latest_job_id=job_2,
        status="READY",
    )
    lec_3 = store.create(
        title="Lecture 3",
        original_filename="lec3.m4a",
        file_extension="m4a",
        latest_job_id=job_3,
    )

    assert lec_1.file_extension == "wav"
    assert store.get(lec_1.id) == lec_1
    assert store.get(uuid.uuid4()) is None

    # Pagination
    page1, total = store.list(limit=2, offset=0)
    assert total == 3
    assert len(page1) == 2

    page2, total2 = store.list(limit=2, offset=2)
    assert total2 == 3
    assert len(page2) == 1

    # Status filtering
    ready_items, ready_total = store.list(status="READY")
    assert ready_total == 1
    assert ready_items[0].id == lec_2.id

    # Update status and metadata merge
    updated = store.update_status(
        lec_1.id,
        "READY",
        duration_seconds=123.45,
        chunk_count=12,
        metadata={"speaker": "Dr. A"},
    )
    assert updated is not None
    assert updated.status == "READY"
    assert updated.duration_seconds == 123.45
    assert updated.chunk_count == 12
    assert updated.metadata == {"course": "CS101", "speaker": "Dr. A"}

    # Missing lecture update returns None
    assert store.update_status(uuid.uuid4(), "FAILED") is None

    # Delete
    assert store.delete(lec_3.id) is True
    assert store.delete(lec_3.id) is False
    assert store.get(lec_3.id) is None


def test_composite_lecture_store_memory_only():
    mem = InMemoryLectureStore()
    composite = CompositeLectureStore(
        memory_store=mem,
        postgres_store=None,
        enable_postgres=False,
    )
    lec = composite.create(
        title="Composite Test",
        original_filename="comp.wav",
        file_extension="wav",
    )
    assert composite.get(lec.id) is not None
    items, total = composite.list()
    assert total == 1
    assert len(items) == 1
    assert composite.delete(lec.id) is True
