"""
Public Health & Telemetry endpoint for LectureLens Core Backend.
"""
from pathlib import Path
import shutil

from fastapi import APIRouter, Depends

from lecturelens.config import get_settings, resolve_runtime_device
from lecturelens.core.preprocessing import resolve_ffmpeg_binary
from lecturelens.dependencies import get_chunk_store
from lecturelens.stores.chunk_store import ChunkStoreProtocol

router = APIRouter(prefix="/api/v1", tags=["Health"])


def _is_ffmpeg_available() -> bool:
    """Return True if a usable ffmpeg executable exists on PATH or via imageio-ffmpeg."""
    try:
        resolved = resolve_ffmpeg_binary()
        return bool(shutil.which(resolved) or Path(resolved).is_file())
    except Exception:
        return False


@router.get("/health")
async def get_health(chunk_store: ChunkStoreProtocol = Depends(get_chunk_store)):
    """
    Returns system status, resolved compute device, model weight availability,
    ffmpeg readiness, pgvector connectivity, and GPU VRAM telemetry.
    Public (no X-API-Key required).
    """
    settings = get_settings()

    cuda_available = False
    vram_stats: dict = {}
    try:
        import torch

        cuda_available = torch.cuda.is_available()
        if cuda_available:
            total_mb = 0.0
            try:
                total_mb = round(torch.cuda.get_device_properties(0).total_memory / (1024 * 1024), 2)
            except Exception:
                pass
            vram_stats = {
                "device_name": torch.cuda.get_device_name(0),
                "total_mb": total_mb,
                "allocated_mb": round(torch.cuda.memory_allocated(0) / (1024 * 1024), 2),
                "reserved_mb": round(torch.cuda.memory_reserved(0) / (1024 * 1024), 2),
            }
    except ImportError:
        pass

    return {
        "status": "HEALTHY",
        "service": "lecturelens-core",
        "version": "2.0.0",
        "configured_device": settings.DEVICE,
        "resolved_device": resolve_runtime_device(settings.DEVICE),
        "low_vram_mode": settings.LOW_VRAM_MODE,
        "cuda_available": cuda_available,
        "ffmpeg_available": _is_ffmpeg_available(),
        "vram": vram_stats,
        "pgvector_connected": chunk_store.is_postgres_connected(),
        "llm_engine_mode": settings.LLM_ENGINE_MODE,
        "models": {
            "phowhisper_path_exists": settings.MODEL_PATH_PHOWHISPER.exists(),
            "bge_m3_path_exists": settings.MODEL_PATH_BGE_M3.exists(),
            "bge_reranker_path_exists": settings.MODEL_PATH_RERANKER.exists(),
            "gemma4_path_exists": settings.MODEL_PATH_GEMMA.exists(),
        },
    }
