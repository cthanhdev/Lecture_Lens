"""
Public Jobs REST API Router (`/api/v1/jobs/*`).
Exposes job status polling and per-job O(1) manifest inspection.
"""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, status

from lecturelens.api.schemas import JobResponse, ManifestSchema
from lecturelens.api.security import verify_api_key
from lecturelens.dependencies import get_audio_store, get_job_store
from lecturelens.stores.audio_store import AudioStoreProtocol
from lecturelens.stores.job_store import JobStoreProtocol

router = APIRouter(
    prefix="/api/v1",
    tags=["Jobs"],
    dependencies=[Depends(verify_api_key)],
)


@router.get("/jobs/{job_id}", response_model=JobResponse)
async def get_job_status(
    job_id: UUID,
    job_store: JobStoreProtocol = Depends(get_job_store),
):
    """Returns current status, progress percentage, and timestamps for an ingest job."""
    job = job_store.get(job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job '{job_id}' not found.",
        )
    return job


@router.get("/jobs/{job_id}/manifest", response_model=ManifestSchema)
async def get_job_manifest(
    job_id: UUID,
    audio_store: AudioStoreProtocol = Depends(get_audio_store),
):
    """Retrieves the O(1) Manifest artifact for a given job."""
    manifest = audio_store.resolve_manifest(job_id)
    if manifest is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Manifest for job '{job_id}' not found.",
        )
    return manifest
