"""
Integration Tests for Public Lectures REST API (`/api/v1/lectures/*`).
Covers multipart upload -> 202 -> poll job -> transcript/chunks/audio -> reprocess -> delete cascade.
"""
import asyncio
from pathlib import Path
from uuid import UUID
import pytest
from httpx import ASGITransport, AsyncClient

from lecturelens.core.asr import FakeAsrEngine
from lecturelens.core.embedder import FakeEmbedder
from lecturelens.core.preprocessing import FakeAudioPreprocessor
from lecturelens.core.text_chunker import RecursiveTokenChunker, WhitespaceApproxTokenizer
from lecturelens.dependencies import (
    get_asr_engine,
    get_audio_preprocessor,
    get_audio_store,
    get_chunk_store,
    get_embedder,
    get_job_store,
    get_lecture_store,
    get_pipeline_coordinator,
    get_text_chunker,
)
from lecturelens.main import app
from lecturelens.pipelines.ingest_pipeline import IngestPipelineCoordinator
from lecturelens.stores.audio_store import LocalVolumeAudioStore
from lecturelens.stores.chunk_store import CompositeChunkStore, InMemoryChunkStore
from lecturelens.stores.job_store import InMemoryJobStore
from lecturelens.stores.lecture_store import InMemoryLectureStore


@pytest.fixture
def lectures_api_env(tmp_path: Path):
    audio_store = LocalVolumeAudioStore(storage_root=tmp_path)
    preprocessor = FakeAudioPreprocessor(synthetic_duration_seconds=4.0)
    asr_engine = FakeAsrEngine()
    job_store = InMemoryJobStore()
    lecture_store = InMemoryLectureStore()
    text_chunker = RecursiveTokenChunker(
        tokenizer=WhitespaceApproxTokenizer(),
        max_tokens=512,
        overlap_tokens=64,
    )
    embedder = FakeEmbedder()
    chunk_store = CompositeChunkStore(
        memory_store=InMemoryChunkStore(),
        postgres_store=None,
        enable_pgvector=False,
    )
    coordinator = IngestPipelineCoordinator(
        audio_store=audio_store,
        preprocessor=preprocessor,
        asr_engine=asr_engine,
        job_store=job_store,
        lecture_store=lecture_store,
        text_chunker=text_chunker,
        embedder=embedder,
        chunk_store=chunk_store,
        low_vram_mode=True,
    )

    app.dependency_overrides[get_audio_store] = lambda: audio_store
    app.dependency_overrides[get_audio_preprocessor] = lambda: preprocessor
    app.dependency_overrides[get_asr_engine] = lambda: asr_engine
    app.dependency_overrides[get_job_store] = lambda: job_store
    app.dependency_overrides[get_lecture_store] = lambda: lecture_store
    app.dependency_overrides[get_text_chunker] = lambda: text_chunker
    app.dependency_overrides[get_embedder] = lambda: embedder
    app.dependency_overrides[get_chunk_store] = lambda: chunk_store
    app.dependency_overrides[get_pipeline_coordinator] = lambda: coordinator

    yield {
        "audio_store": audio_store,
        "job_store": job_store,
        "lecture_store": lecture_store,
        "chunk_store": chunk_store,
    }
    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_lectures_full_lifecycle_and_delete_cascade(lectures_api_env):
    fixture_wav = Path(__file__).parent / "fixtures" / "sample_lecture_vi.wav"
    wav_bytes = fixture_wav.read_bytes()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Multipart Upload -> 202 Accepted
        upload_res = await client.post(
            "/api/v1/lectures",
            files={"file": ("sample_lecture_vi.wav", wav_bytes, "audio/wav")},
            data={"title": "Vietnamese Sample Lecture", "language": "vi"},
        )
        assert upload_res.status_code == 202
        upload_body = upload_res.json()
        lecture_id = upload_body["lecture_id"]
        job_id = upload_body["job_id"]
        assert upload_body["status"] == "QUEUED"

        # Allow background ingest to finish
        await asyncio.sleep(0.15)

        # 2. Poll job -> READY
        job_res = await client.get(f"/api/v1/jobs/{job_id}")
        assert job_res.status_code == 200
        assert job_res.json()["status"] == "READY"
        assert job_res.json()["progress_percentage"] == 100

        # 3. List & Get Lecture
        list_res = await client.get("/api/v1/lectures?limit=10&offset=0")
        assert list_res.status_code == 200
        assert list_res.json()["total"] == 1

        lec_res = await client.get(f"/api/v1/lectures/{lecture_id}")
        assert lec_res.status_code == 200
        assert lec_res.json()["status"] == "READY"
        assert lec_res.json()["chunk_count"] >= 1

        # 4. Transcript, Chunks, and Audio Playback
        tr_res = await client.get(f"/api/v1/lectures/{lecture_id}/transcript")
        assert tr_res.status_code == 200
        assert tr_res.json()["lecture_id"] == lecture_id

        ch_res = await client.get(f"/api/v1/lectures/{lecture_id}/chunks")
        assert ch_res.status_code == 200
        assert ch_res.json()["total_chunks"] >= 1

        aud_res = await client.get(f"/api/v1/lectures/{lecture_id}/audio")
        assert aud_res.status_code == 200
        assert len(aud_res.content) > 0

        # 5. Reprocess stage2 -> 202 Accepted
        re_res = await client.post(
            f"/api/v1/lectures/{lecture_id}/reprocess",
            json={"stage": "stage2"},
        )
        assert re_res.status_code == 202
        await asyncio.sleep(0.15)

        # 6. Delete Cascade
        del_res = await client.delete(f"/api/v1/lectures/{lecture_id}")
        assert del_res.status_code == 200
        del_body = del_res.json()
        assert del_body["deleted"] is True
        assert del_body["lecture_id"] == lecture_id
        assert del_body["deleted_chunks"] >= 1

        # Verify lecture and chunks are gone
        assert (await client.get(f"/api/v1/lectures/{lecture_id}")).status_code == 404
        assert lectures_api_env["chunk_store"].get_lecture_chunks(UUID(lecture_id)) == []
        assert lectures_api_env["audio_store"].resolve_manifest(UUID(job_id)) is None
