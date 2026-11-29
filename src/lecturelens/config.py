"""
Configuration module for LectureLens Core Backend using pydantic-settings.
"""
from pathlib import Path
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def resolve_runtime_device(configured_device: str) -> str:
    """Resolve 'auto' to 'cuda' if a CUDA GPU is available, otherwise 'cpu'."""
    device = (configured_device or "auto").strip().lower()
    if device != "auto":
        return device
    try:
        import torch

        return "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        return "cpu"


class Settings(BaseSettings):
    """
    Central application settings loaded from environment variables or .env file.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Storage paths
    STORAGE_ROOT: Path = Field(
        default=Path("./volumes/rag_data"),
        description="Path to shared volume root directory",
    )

    # Public API Security & CORS
    API_KEY: str = Field(
        default="",
        description="Optional X-API-Key token; empty string disables API key enforcement for local dev",
    )
    CORS_ORIGINS: list[str] = Field(
        default=["http://localhost:8088", "http://127.0.0.1:8088", "http://localhost:3000"],
        description="Allowed CORS origins",
    )
    MAX_UPLOAD_MB: int = Field(
        default=500,
        description="Maximum allowed audio upload size in megabytes",
    )

    # AI Runtime Hardware & Model Weights
    DEVICE: str = Field(
        default="auto",
        description="Inference device: auto, cuda, or cpu",
    )
    MODEL_PATH_PHOWHISPER: Path = Field(
        default=Path("./models/phowhisper-medium"),
        description="Local directory containing PhoWhisper model weights (medium or base)",
    )
    MODEL_PATH_BGE_M3: Path = Field(
        default=Path("./models/bge-m3"),
        description="Local directory containing BGE-M3 embedding model weights",
    )
    MODEL_PATH_RERANKER: Path = Field(
        default=Path("./models/bge-reranker-v2-m3"),
        description="Local directory containing BGE-Reranker-v2-m3 Cross-Encoder weights",
    )
    MODEL_PATH_GEMMA: Path = Field(
        default=Path("./models/gemma-4-e2b"),
        description="Local directory containing Gemma 4 E2B QAT Mobile Transformers weights",
    )

    # Online RAG & LLM Runtime (Gemma 4 E2B)
    OLLAMA_BASE_URL: str = Field(
        default="http://llm:11434",
        description="Base URL of local Ollama inference server",
    )
    OLLAMA_MODEL: str = Field(
        default="gemma4:e2b",
        description="Ollama model tag for Gemma 4 E2B",
    )
    OLLAMA_QUERY_PREP_MODEL: str | None = Field(
        default=None,
        description="Optional Ollama model tag for [Q1] query preparation; defaults to OLLAMA_MODEL",
    )
    LLM_ENGINE_MODE: str = Field(
        default="auto",
        description="LLM execution backend: auto, ollama, transformers, or mock",
    )
    RAG_RETRIEVAL_TOP_K: int = Field(
        default=25,
        description="Number of 3-stream RRF candidates retrieved before Cross-Encoder reranking",
    )

    # Chunking & VRAM Management (Stage 2)
    CHUNK_MAX_TOKENS: int = Field(
        default=512,
        description="Maximum BGE-M3 sequence tokens per chunk",
    )
    CHUNK_OVERLAP_TOKENS: int = Field(
        default=64,
        description="Token overlap retained across adjacent chunk boundaries",
    )
    LOW_VRAM_MODE: bool = Field(
        default=True,
        description="Sequentially unload PhoWhisper before loading BGE-M3 to stay under 4GB VRAM",
    )

    # PostgreSQL + pgvector Store
    POSTGRES_HOST: str = Field(
        default="localhost",
        description="PostgreSQL host for core and pgvector RAG store",
    )
    POSTGRES_PORT: int = Field(
        default=5432,
        description="PostgreSQL port",
    )
    POSTGRES_DB: str = Field(
        default="lecturelens_db",
        description="PostgreSQL database name",
    )
    POSTGRES_USER: str = Field(
        default="ll_admin",
        description="PostgreSQL user",
    )
    POSTGRES_PASSWORD: str = Field(
        default="ll_secure_password_2026",
        description="PostgreSQL password",
    )
    ENABLE_PGVECTOR_SYNC: bool = Field(
        default=True,
        description="Sync to PostgreSQL when reachable",
    )

    # Audio Ingest constraints
    WHISPER_CHUNK_SECONDS: int = Field(
        default=30,
        description="Length in seconds for audio processing window",
    )
    WHISPER_STRIDE_SECONDS: int = Field(
        default=1,
        description="Overlap stride in seconds between adjacent windows",
    )
    MAX_AUDIO_DURATION_HOURS: float = Field(
        default=4.0,
        description="Maximum allowed audio duration in hours",
    )


# Singleton factory for dependency injection
_settings_instance: Settings | None = None


def get_settings() -> Settings:
    global _settings_instance
    if _settings_instance is None:
        _settings_instance = Settings()
    return _settings_instance
