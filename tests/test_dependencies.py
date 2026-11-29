"""
Tests for dependency injection providers and coordinator edge cases.
"""
from pathlib import Path
import uuid
import pytest

from lecturelens.config import Settings, resolve_runtime_device
from lecturelens.dependencies import (
    get_asr_engine,
    get_audio_preprocessor,
    get_audio_store,
    get_job_store,
    get_lecture_store,
    get_pipeline_coordinator,
)
from lecturelens.pipelines.ingest_pipeline import IngestPipelineCoordinator
from lecturelens.stores.audio_store import LocalVolumeAudioStore
from lecturelens.stores.job_store import InMemoryJobStore
from lecturelens.stores.lecture_store import InMemoryLectureStore
from lecturelens.core.preprocessing import FakeAudioPreprocessor


def test_dependency_providers(tmp_path: Path, monkeypatch):
    test_settings = Settings(
        STORAGE_ROOT=tmp_path,
        DEVICE="cpu",
        API_KEY="",
        ENABLE_PGVECTOR_SYNC=False,
    )
    monkeypatch.setattr("lecturelens.dependencies.get_settings", lambda: test_settings)
    for fn in (
        get_audio_store,
        get_lecture_store,
        get_job_store,
        get_audio_preprocessor,
        get_asr_engine,
        get_pipeline_coordinator,
    ):
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()

    store = get_audio_store()
    assert store is not None

    lecture_store = get_lecture_store()
    assert lecture_store is not None

    job_store = get_job_store()
    assert job_store is not None

    preprocessor = get_audio_preprocessor()
    assert preprocessor is not None

    asr = get_asr_engine()
    assert asr is not None
    assert asr.device == "cpu"

    coord = get_pipeline_coordinator()
    assert isinstance(coord, IngestPipelineCoordinator)

    for fn in (
        get_audio_store,
        get_lecture_store,
        get_job_store,
        get_audio_preprocessor,
        get_asr_engine,
        get_pipeline_coordinator,
    ):
        if hasattr(fn, "cache_clear"):
            fn.cache_clear()


def test_resolve_runtime_device_auto_cpu_fallback(monkeypatch):
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    assert resolve_runtime_device("auto") == "cpu"
    assert resolve_runtime_device("cpu") == "cpu"


@pytest.mark.asyncio
async def test_coordinator_handles_unexpected_error_and_marks_failed(tmp_path: Path):
    class BrokenAsrEngine:
        def transcribe(self, wav_path, on_progress=None):
            raise RuntimeError("Fatal CUDA Driver Failure during decoding")

    store = LocalVolumeAudioStore(storage_root=tmp_path)
    preprocessor = FakeAudioPreprocessor()
    broken_asr = BrokenAsrEngine()
    job_store = InMemoryJobStore()
    lecture_store = InMemoryLectureStore()

    coord = IngestPipelineCoordinator(
        audio_store=store,
        preprocessor=preprocessor,
        asr_engine=broken_asr,
        job_store=job_store,
        lecture_store=lecture_store,
    )

    lecture = lecture_store.create(
        title="Broken Lecture",
        original_filename="broken.mp3",
        file_extension="mp3",
    )
    job = job_store.create(lecture.id)

    incoming_file = store.get_incoming_path(job.id, "mp3")
    incoming_file.write_bytes(b"dummy_bytes")

    await coord.run(job.id, lecture.id, "mp3")

    manifest = store.resolve_manifest(job.id)
    assert manifest is not None
    assert manifest.stt.status == "FAILED"
    assert "Fatal CUDA Driver Failure" in manifest.stt.last_error

    assert any(r["status"] == "FAILED" for r in job_store.records)
    updated_job = job_store.get(job.id)
    assert updated_job is not None
    assert updated_job.status == "FAILED"
    updated_lecture = lecture_store.get(lecture.id)
    assert updated_lecture is not None
    assert updated_lecture.status == "FAILED"
