"""
End-to-End Pipeline Integration Tests for LectureLens Core Backend.
Exercises the full ingestion lifecycle with fake adapters (no GPU required).
"""
import asyncio
from pathlib import Path
import uuid
import pytest
from httpx import ASGITransport, AsyncClient

from lecturelens.api.schemas import (
    ChunksArtifactSchema,
    LectureChunkSchema,
    TranscriptAudioMeta,
    TranscriptGeneratedMeta,
    TranscriptSchema,
    TranscriptSegment,
)
from lecturelens.core.asr import FakeAsrEngine, PhoWhisperEngine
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
def mock_dependencies(tmp_path: Path):
    audio_store = LocalVolumeAudioStore(storage_root=tmp_path)
    preprocessor = FakeAudioPreprocessor(synthetic_duration_seconds=5.0)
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
        "preprocessor": preprocessor,
        "asr_engine": asr_engine,
        "job_store": job_store,
        "lecture_store": lecture_store,
        "text_chunker": text_chunker,
        "embedder": embedder,
        "chunk_store": chunk_store,
        "coordinator": coordinator,
        "tmp_path": tmp_path,
    }

    app.dependency_overrides.clear()


@pytest.mark.asyncio
async def test_ingest_pipeline_e2e_full_success(mock_dependencies):
    asr_engine: FakeAsrEngine = mock_dependencies["asr_engine"]
    job_store: InMemoryJobStore = mock_dependencies["job_store"]

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # 1. Trigger Ingestion via Public Multipart Upload API
        response = await client.post(
            "/api/v1/lectures",
            files={"file": ("e2e_lecture.mp3", b"mock_mp3_payload_for_e2e_test", "audio/mpeg")},
            data={"title": "E2E Lecture", "language": "vi"},
        )
        assert response.status_code == 202
        upload_data = response.json()
        assert upload_data["status"] == "QUEUED"
        lecture_id = upload_data["lecture_id"]
        job_id = upload_data["job_id"]

        # Give BackgroundTask a short moment to finish in event loop
        await asyncio.sleep(0.15)

        # 2. Verify Manifest endpoint
        manifest_res = await client.get(f"/api/v1/jobs/{job_id}/manifest")
        assert manifest_res.status_code == 200
        manifest_data = manifest_res.json()
        assert manifest_data["stt"]["status"] == "COMPLETED"
        assert manifest_data["original"]["extension"] == "mp3"
        assert manifest_data["chunking"]["status"] == "COMPLETED"
        assert manifest_data["chunking"]["chunk_count"] >= 1
        assert manifest_data["chunking"]["chunks_rel_path"] == f"chunks/{job_id}/chunks.json"

        # 3. Verify Chunks API endpoint
        chunks_res = await client.get(f"/api/v1/lectures/{lecture_id}/chunks")
        assert chunks_res.status_code == 200
        chunks_payload = chunks_res.json()
        assert chunks_payload["job_id"] == job_id
        assert chunks_payload["lecture_id"] == lecture_id
        assert chunks_payload["total_chunks"] >= 1
        first_chunk = chunks_payload["chunks"][0]
        assert len(first_chunk["embedding_half"]) == 1024
        assert first_chunk["token_count"] <= 512

        # 4. Verify Hybrid RRF Search API with unaccented Vietnamese query
        search_res = await client.post(
            "/api/v1/search/hybrid",
            json={
                "lectureIds": [lecture_id],
                "query": "khong gian vector doc lap tuyen tinh",
                "topK": 5,
                "includeContext": True,
            },
        )
        assert search_res.status_code == 200
        search_data = search_res.json()
        assert search_data["total_results"] >= 1
        top_hit = search_data["results"][0]
        assert top_hit["rrf_total_score"] > 0
        assert len(top_hit["expanded_context"]) >= 1

        # 5. Verify Context Expansion API endpoint
        ctx_res = await client.get(f"/api/v1/chunks/{first_chunk['id']}/context")
        assert ctx_res.status_code == 200
        ctx_data = ctx_res.json()
        assert ctx_data["chunk_id"] == first_chunk["id"]
        assert any(item["position"] == "CURRENT" for item in ctx_data["context"])

    # 6. Verify Transcript & Chunks Artifacts exist on disk and ASR unloaded in LOW_VRAM_MODE
    transcript_file = mock_dependencies["tmp_path"] / "transcripts" / job_id / "transcript.json"
    chunks_file = mock_dependencies["tmp_path"] / "chunks" / job_id / "chunks.json"
    assert transcript_file.exists()
    assert chunks_file.exists()
    assert asr_engine.unload_calls >= 1

    # 7. Verify full Stage 1 -> Stage 2 state machine progression
    statuses = [r["status"] for r in job_store.records]
    for expected in ("PROCESSING_STT", "STT_COMPLETED", "CHUNKING", "EMBEDDING", "READY"):
        assert expected in statuses
    assert statuses.index("STT_COMPLETED") < statuses.index("CHUNKING")
    assert statuses.index("CHUNKING") < statuses.index("EMBEDDING")
    assert statuses.index("EMBEDDING") < statuses.index("READY")
    assert job_store.records[-1]["status"] == "READY"
    assert job_store.records[-1]["progress"] == 100


@pytest.mark.asyncio
async def test_reprocess_stage2_from_existing_transcript(mock_dependencies):
    audio_store: LocalVolumeAudioStore = mock_dependencies["audio_store"]
    job_store: InMemoryJobStore = mock_dependencies["job_store"]
    lecture_store: InMemoryLectureStore = mock_dependencies["lecture_store"]

    lecture = lecture_store.create(
        title="Stage2 Lecture",
        original_filename="stage2.wav",
        file_extension="wav",
    )
    job = job_store.create(lecture.id)
    lecture_store.update_status(lecture.id, "STT_COMPLETED", latest_job_id=job.id)

    incoming = audio_store.get_incoming_path(job.id, "wav")
    incoming.write_bytes(b"wav_bytes")
    audio_store.register(job.id, lecture.id, "wav")

    transcript = TranscriptSchema(
        job_id=job.id,
        lecture_id=lecture.id,
        generated=TranscriptGeneratedMeta(model="phowhisper-base", device="cpu"),
        audio=TranscriptAudioMeta(duration_seconds=20.0),
        full_text="Bài giảng về Active Directory và Domain Controller trong Windows Server.",
        segments=[
            TranscriptSegment(
                id=0,
                start_time_seconds=0.0,
                end_time_seconds=10.0,
                timestamp_label="00:00",
                text="Bài giảng về Active Directory và Domain Controller trong Windows Server.",
            )
        ],
    )
    audio_store.save_transcript(job.id, transcript)

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.post(
            f"/api/v1/lectures/{lecture.id}/reprocess",
            json={"stage": "stage2"},
        )
        assert res.status_code == 202
        await asyncio.sleep(0.15)

        chunks_res = await client.get(f"/api/v1/lectures/{lecture.id}/chunks")
        assert chunks_res.status_code == 200
        assert chunks_res.json()["total_chunks"] >= 1

        missing_res = await client.post(
            f"/api/v1/lectures/{uuid.uuid4()}/reprocess",
            json={"stage": "stage2"},
        )
        assert missing_res.status_code == 404

    statuses = [r["status"] for r in job_store.records]
    assert statuses == ["CHUNKING", "EMBEDDING", "READY"]


@pytest.mark.asyncio
async def test_health_reports_bge_m3_and_pgvector_status(mock_dependencies):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        res = await client.get("/api/v1/health")
        assert res.status_code == 200
        data = res.json()
        assert "bge_m3_path_exists" in data["models"]
        assert "pgvector_connected" in data
        assert data["pgvector_connected"] is False


@pytest.mark.asyncio
async def test_chunks_and_search_edge_cases(mock_dependencies):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        missing_chunks = await client.get(f"/api/v1/lectures/{uuid.uuid4()}/chunks")
        assert missing_chunks.status_code == 404

        missing_ctx = await client.get(f"/api/v1/chunks/{uuid.uuid4()}/context")
        assert missing_ctx.status_code == 404

        empty_search = await client.post(
            "/api/v1/search/hybrid",
            json={"lectureIds": [], "query": "vector", "topK": 5, "includeContext": False},
        )
        assert empty_search.status_code == 200
        assert empty_search.json()["total_results"] == 0
        assert empty_search.json()["results"] == []


@pytest.mark.asyncio
async def test_upload_disallowed_extension_returns_400(mock_dependencies):
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/v1/lectures",
            files={"file": ("malware.exe", b"mz_payload", "application/octet-stream")},
        )
        assert response.status_code == 400
        assert "Unsupported audio extension" in response.json()["detail"]


def test_audio_store_stage2_artifacts_and_mark_failed_preserves_stt(tmp_path: Path):
    store = LocalVolumeAudioStore(storage_root=tmp_path)
    job_id = uuid.uuid4()
    lecture_id = uuid.uuid4()
    incoming = store.get_incoming_path(job_id, "mp3")
    incoming.write_bytes(b"audio_payload")
    store.register(job_id, lecture_id, "mp3")

    assert store.load_transcript(job_id) is None
    assert store.load_chunks(job_id) is None

    transcript = TranscriptSchema(
        job_id=job_id,
        lecture_id=lecture_id,
        generated=TranscriptGeneratedMeta(model="phowhisper-base", device="cpu"),
        audio=TranscriptAudioMeta(duration_seconds=10.0),
        full_text="Nội dung bài giảng.",
        segments=[
            TranscriptSegment(
                id=0,
                start_time_seconds=0.0,
                end_time_seconds=5.0,
                timestamp_label="00:00",
                text="Nội dung bài giảng.",
            )
        ],
    )
    store.save_transcript(job_id, transcript)
    loaded_transcript = store.load_transcript(job_id)
    assert loaded_transcript is not None
    assert loaded_transcript.full_text == "Nội dung bài giảng."

    chunk_id = uuid.uuid4()
    artifact = ChunksArtifactSchema(
        job_id=job_id,
        lecture_id=lecture_id,
        total_chunks=1,
        chunks=[
            LectureChunkSchema(
                id=chunk_id,
                lecture_id=lecture_id,
                chunk_index=0,
                start_time_seconds=0.0,
                end_time_seconds=5.0,
                start_timestamp_display="00:00",
                end_timestamp_display="00:05",
                content="Nội dung bài giảng.",
                token_count=5,
                embedding_half=[0.03125] * 1024,
            )
        ],
    )
    chunks_path = store.save_chunks(job_id, artifact, db_synced=True)
    assert chunks_path.exists()
    assert chunks_path == tmp_path.resolve() / "chunks" / str(job_id) / "chunks.json"

    loaded_chunks = store.load_chunks(job_id)
    assert loaded_chunks is not None
    assert loaded_chunks.total_chunks == 1
    assert loaded_chunks.chunks[0].id == chunk_id

    manifest = store.resolve_manifest(job_id)
    assert manifest is not None
    assert manifest.chunking.status == "COMPLETED"
    assert manifest.chunking.chunk_count == 1
    assert manifest.chunking.db_synced is True
    assert manifest.chunking.chunks_rel_path == f"chunks/{job_id}/chunks.json"

    store.mark_failed(job_id, "Embedding OOM")
    failed_manifest = store.resolve_manifest(job_id)
    assert failed_manifest is not None
    assert failed_manifest.stt.status == "COMPLETED"
    assert failed_manifest.chunking.status == "FAILED"
    assert failed_manifest.chunking.last_error == "Embedding OOM"


def test_asr_engine_unload_releases_resources():
    fake = FakeAsrEngine()
    fake.unload()
    assert fake.unload_calls == 1

    engine = PhoWhisperEngine(model_path=Path("models/phowhisper-base"), device="cpu")
    engine._model = object()
    engine._processor = object()
    engine._prompt_ids = object()
    engine.unload()
    assert engine._model is None
    assert engine._processor is None
    assert engine._prompt_ids is None
