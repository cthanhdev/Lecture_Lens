"""
Public Lectures REST API Router (`/api/v1/lectures/*`).
Handles multipart audio upload, lecture CRUD, transcript/chunks/audio retrieval,
reprocessing, and cascade deletion.
"""
from pathlib import Path
import shutil
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Body,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse

from lecturelens.api.schemas import (
    ChunksArtifactSchema,
    DeleteLectureResponse,
    LectureListResponse,
    LectureResponse,
    LectureUploadResponse,
    ReprocessRequest,
    TranscriptSchema,
)
from lecturelens.api.security import verify_api_key
from lecturelens.config import get_settings
from lecturelens.dependencies import (
    get_audio_store,
    get_chunk_store,
    get_job_store,
    get_lecture_store,
    get_pipeline_coordinator,
)
from lecturelens.pipelines.ingest_pipeline import IngestPipelineCoordinator
from lecturelens.stores.audio_store import AudioStoreProtocol
from lecturelens.stores.chunk_store import ChunkStoreProtocol
from lecturelens.stores.job_store import JobStoreProtocol
from lecturelens.stores.lecture_store import LectureStoreProtocol

ALLOWED_AUDIO_EXTENSIONS = frozenset({"mp3", "wav", "m4a", "aac", "flac"})

_MEDIA_TYPES = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".aac": "audio/aac",
    ".flac": "audio/flac",
}

router = APIRouter(
    prefix="/api/v1",
    tags=["Lectures"],
    dependencies=[Depends(verify_api_key)],
)


def _require_lecture(lecture_store: LectureStoreProtocol, lecture_id: UUID) -> LectureResponse:
    lecture = lecture_store.get(lecture_id)
    if lecture is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Lecture '{lecture_id}' not found.",
        )
    return lecture


@router.post(
    "/lectures",
    response_model=LectureUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def upload_lecture(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    title: str | None = Form(default=None),
    language: str = Form(default="vi"),
    audio_store: AudioStoreProtocol = Depends(get_audio_store),
    lecture_store: LectureStoreProtocol = Depends(get_lecture_store),
    job_store: JobStoreProtocol = Depends(get_job_store),
    coordinator: IngestPipelineCoordinator = Depends(get_pipeline_coordinator),
):
    """
    Uploads a lecture audio file (mp3, wav, m4a, aac, flac), creates lecture & ingest job
    records, and schedules asynchronous Stage 1 + Stage 2 ingestion.
    """
    original_filename = (file.filename or "lecture.wav").strip()
    ext = Path(original_filename).suffix.lstrip(".").lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio extension '.{ext}'. Allowed: {sorted(ALLOWED_AUDIO_EXTENSIONS)}",
        )

    lecture_id = uuid4()
    job_id = uuid4()
    settings = get_settings()
    max_bytes = max(1, int(settings.MAX_UPLOAD_MB)) * 1024 * 1024

    try:
        audio_store.save_upload(job_id, ext, file.file, max_bytes=max_bytes)
    except ValueError as exc:
        err_text = str(exc)
        code = (
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
            if "exceeds maximum" in err_text.lower()
            else status.HTTP_400_BAD_REQUEST
        )
        raise HTTPException(status_code=code, detail=err_text) from exc
    finally:
        await file.close()

    resolved_title = (title or "").strip() or Path(original_filename).stem or "Untitled Lecture"
    lecture_store.create(
        title=resolved_title,
        original_filename=original_filename,
        file_extension=ext,
        language=(language or "vi").strip() or "vi",
        lecture_id=lecture_id,
        latest_job_id=job_id,
        status="QUEUED",
    )
    job_store.create(lecture_id, job_id=job_id, status="QUEUED")

    background_tasks.add_task(coordinator.run, job_id, lecture_id, ext)

    return LectureUploadResponse(
        lecture_id=lecture_id,
        job_id=job_id,
        status="QUEUED",
        message="Lecture upload accepted for ingestion.",
    )


@router.get("/lectures", response_model=LectureListResponse)
async def list_lectures(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    status_filter: str | None = Query(default=None, alias="status"),
    lecture_store: LectureStoreProtocol = Depends(get_lecture_store),
):
    """Returns paginated lectures ordered by most recently created."""
    items, total = lecture_store.list(limit=limit, offset=offset, status=status_filter)
    return LectureListResponse(total=total, limit=limit, offset=offset, items=items)


@router.get("/lectures/{lecture_id}", response_model=LectureResponse)
async def get_lecture(
    lecture_id: UUID,
    lecture_store: LectureStoreProtocol = Depends(get_lecture_store),
):
    """Returns metadata and current status for a single lecture."""
    return _require_lecture(lecture_store, lecture_id)


@router.delete("/lectures/{lecture_id}", response_model=DeleteLectureResponse)
async def delete_lecture(
    lecture_id: UUID,
    lecture_store: LectureStoreProtocol = Depends(get_lecture_store),
    job_store: JobStoreProtocol = Depends(get_job_store),
    chunk_store: ChunkStoreProtocol = Depends(get_chunk_store),
    audio_store: AudioStoreProtocol = Depends(get_audio_store),
):
    """
    Cascade-deletes a lecture across ChunkStore (rag.lecture_chunks),
    AudioStore volume artifacts, and LectureStore (core.lectures -> core.ingest_jobs).
    """
    lecture = _require_lecture(lecture_store, lecture_id)
    jobs = job_store.list_by_lecture(lecture_id)
    job_ids = list({job.id for job in jobs})
    if lecture.latest_job_id is not None and lecture.latest_job_id not in job_ids:
        job_ids.append(lecture.latest_job_id)

    deleted_chunks = chunk_store.delete_lecture_chunks(lecture_id)
    deleted_artifacts = audio_store.delete_lecture_artifacts(job_ids)
    lecture_store.delete(lecture_id)

    return DeleteLectureResponse(
        deleted=True,
        lecture_id=lecture_id,
        deleted_chunks=deleted_chunks,
        deleted_jobs=len(jobs),
        deleted_artifacts=deleted_artifacts,
    )


@router.get("/lectures/{lecture_id}/transcript", response_model=TranscriptSchema)
async def get_lecture_transcript(
    lecture_id: UUID,
    lecture_store: LectureStoreProtocol = Depends(get_lecture_store),
    audio_store: AudioStoreProtocol = Depends(get_audio_store),
):
    """Returns the latest persisted transcript.json artifact for a lecture."""
    lecture = _require_lecture(lecture_store, lecture_id)
    if lecture.latest_job_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No ingest job found for lecture '{lecture_id}'.",
        )
    transcript = audio_store.load_transcript(lecture.latest_job_id)
    if transcript is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Transcript not found for lecture '{lecture_id}'.",
        )
    return transcript


@router.get("/lectures/{lecture_id}/chunks", response_model=ChunksArtifactSchema)
async def get_lecture_chunks(
    lecture_id: UUID,
    lecture_store: LectureStoreProtocol = Depends(get_lecture_store),
    audio_store: AudioStoreProtocol = Depends(get_audio_store),
):
    """Returns the latest persisted Stage 2 chunks.json artifact for a lecture."""
    lecture = _require_lecture(lecture_store, lecture_id)
    if lecture.latest_job_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No ingest job found for lecture '{lecture_id}'.",
        )
    artifact = audio_store.load_chunks(lecture.latest_job_id)
    if artifact is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chunks artifact not found for lecture '{lecture_id}'.",
        )
    return artifact


@router.get("/lectures/{lecture_id}/audio")
async def get_lecture_audio(
    lecture_id: UUID,
    lecture_store: LectureStoreProtocol = Depends(get_lecture_store),
    audio_store: AudioStoreProtocol = Depends(get_audio_store),
):
    """Streams the normalized or original lecture audio file for client playback."""
    lecture = _require_lecture(lecture_store, lecture_id)
    if lecture.latest_job_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No audio found for lecture '{lecture_id}'.",
        )
    audio_path = audio_store.get_audio_file_path(lecture.latest_job_id)
    if audio_path is None or not audio_path.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Audio file not found for lecture '{lecture_id}'.",
        )
    media_type = _MEDIA_TYPES.get(audio_path.suffix.lower(), "application/octet-stream")
    return FileResponse(path=str(audio_path), media_type=media_type, filename=audio_path.name)


@router.post(
    "/lectures/{lecture_id}/reprocess",
    response_model=LectureUploadResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def reprocess_lecture(
    lecture_id: UUID,
    background_tasks: BackgroundTasks,
    request: ReprocessRequest = Body(default_factory=ReprocessRequest),
    lecture_store: LectureStoreProtocol = Depends(get_lecture_store),
    job_store: JobStoreProtocol = Depends(get_job_store),
    audio_store: AudioStoreProtocol = Depends(get_audio_store),
    coordinator: IngestPipelineCoordinator = Depends(get_pipeline_coordinator),
):
    """
    Re-runs ingestion for an existing lecture (`stage='all'` or `stage='stage2'`).
    Spawns a new ingest job and returns HTTP 202 Accepted.
    """
    lecture = _require_lecture(lecture_store, lecture_id)
    if lecture.latest_job_id is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No prior job artifacts found for lecture '{lecture_id}'.",
        )

    old_job_id = lecture.latest_job_id
    new_job_id = uuid4()

    if request.stage == "stage2":
        transcript = audio_store.load_transcript(old_job_id)
        if transcript is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Transcript not found for lecture '{lecture_id}'. Cannot run stage2.",
            )
        cloned_transcript = transcript.model_copy(update={"job_id": new_job_id})
        audio_store.save_transcript(new_job_id, cloned_transcript)

        old_audio = audio_store.get_audio_file_path(old_job_id)
        if old_audio is not None and old_audio.exists():
            ext = old_audio.suffix.lstrip(".") or lecture.file_extension
            target_incoming = audio_store.get_incoming_path(new_job_id, ext)
            target_incoming.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(old_audio, target_incoming)

        lecture_store.update_status(lecture_id, "QUEUED", latest_job_id=new_job_id)
        job_store.create(lecture_id, job_id=new_job_id, status="QUEUED")
        background_tasks.add_task(coordinator.run_stage2, new_job_id, lecture_id, True)
    else:
        source_audio = audio_store.get_incoming_path(old_job_id, lecture.file_extension)
        if not source_audio.exists():
            source_audio = audio_store.get_audio_file_path(old_job_id)  # type: ignore[assignment]
        if source_audio is None or not source_audio.exists():
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Source audio not found for lecture '{lecture_id}'.",
            )
        ext = source_audio.suffix.lstrip(".").lower() or lecture.file_extension
        target_incoming = audio_store.get_incoming_path(new_job_id, ext)
        target_incoming.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_audio, target_incoming)

        lecture_store.update_status(lecture_id, "QUEUED", latest_job_id=new_job_id)
        job_store.create(lecture_id, job_id=new_job_id, status="QUEUED")
        background_tasks.add_task(coordinator.run, new_job_id, lecture_id, ext)

    return LectureUploadResponse(
        lecture_id=lecture_id,
        job_id=new_job_id,
        status="QUEUED",
        message=f"Lecture reprocess ({request.stage}) accepted.",
    )
