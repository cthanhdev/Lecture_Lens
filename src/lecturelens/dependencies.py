"""
Dependency Injection wiring for LectureLens Core Backend components.
"""
from functools import lru_cache

from lecturelens.config import get_settings, resolve_runtime_device
from lecturelens.core.asr import AsrEngineProtocol, PhoWhisperEngine
from lecturelens.core.embedder import BgeM3Embedder, EmbedderProtocol
from lecturelens.core.llm_client import (
    CompositeLLMClient,
    FakeLLMClient,
    LLMClientProtocol,
    OllamaGemmaClient,
    TransformersGemmaClient,
)
from lecturelens.core.preprocessing import AudioPreprocessorProtocol, FFmpegAudioPreprocessor
from lecturelens.core.prompt_builder import GroundedPromptBuilder
from lecturelens.core.reranker import BgeRerankerV2M3, RerankerProtocol
from lecturelens.core.text_chunker import (
    BgeM3TokenizerAdapter,
    RecursiveTokenChunker,
    TextChunkerProtocol,
    TokenizerProtocol,
)
from lecturelens.pipelines.ingest_pipeline import IngestPipelineCoordinator
from lecturelens.pipelines.rag_pipeline import RagPipelineCoordinator
from lecturelens.stores.audio_store import AudioStoreProtocol, LocalVolumeAudioStore
from lecturelens.stores.chunk_store import (
    ChunkStoreProtocol,
    CompositeChunkStore,
    InMemoryChunkStore,
    PostgresPgVectorChunkStore,
)
from lecturelens.stores.job_store import (
    CompositeJobStore,
    InMemoryJobStore,
    JobStoreProtocol,
    PostgresJobStore,
)
from lecturelens.stores.lecture_store import (
    CompositeLectureStore,
    InMemoryLectureStore,
    LectureStoreProtocol,
    PostgresLectureStore,
)
from lecturelens.stores.telemetry_store import (
    CompositeTelemetryStore,
    InMemoryTelemetryStore,
    PostgresTelemetryStore,
    TelemetryStoreProtocol,
)


@lru_cache
def get_audio_store() -> AudioStoreProtocol:
    settings = get_settings()
    return LocalVolumeAudioStore(storage_root=settings.STORAGE_ROOT)


@lru_cache
def get_lecture_store() -> LectureStoreProtocol:
    settings = get_settings()
    postgres_store = (
        PostgresLectureStore(
            host=settings.POSTGRES_HOST,
            port=settings.POSTGRES_PORT,
            dbname=settings.POSTGRES_DB,
            user=settings.POSTGRES_USER,
            password=settings.POSTGRES_PASSWORD,
        )
        if settings.ENABLE_PGVECTOR_SYNC
        else None
    )
    return CompositeLectureStore(
        memory_store=InMemoryLectureStore(),
        postgres_store=postgres_store,
        enable_postgres=settings.ENABLE_PGVECTOR_SYNC,
    )


@lru_cache
def get_job_store() -> JobStoreProtocol:
    settings = get_settings()
    postgres_store = (
        PostgresJobStore(
            host=settings.POSTGRES_HOST,
            port=settings.POSTGRES_PORT,
            dbname=settings.POSTGRES_DB,
            user=settings.POSTGRES_USER,
            password=settings.POSTGRES_PASSWORD,
        )
        if settings.ENABLE_PGVECTOR_SYNC
        else None
    )
    return CompositeJobStore(
        memory_store=InMemoryJobStore(),
        postgres_store=postgres_store,
        enable_postgres=settings.ENABLE_PGVECTOR_SYNC,
    )


@lru_cache
def get_audio_preprocessor() -> AudioPreprocessorProtocol:
    return FFmpegAudioPreprocessor()


@lru_cache
def get_asr_engine() -> AsrEngineProtocol:
    settings = get_settings()
    return PhoWhisperEngine(
        model_path=settings.MODEL_PATH_PHOWHISPER,
        device=resolve_runtime_device(settings.DEVICE),
    )


@lru_cache
def get_tokenizer() -> TokenizerProtocol:
    settings = get_settings()
    return BgeM3TokenizerAdapter(model_path=settings.MODEL_PATH_BGE_M3)


@lru_cache
def get_text_chunker() -> TextChunkerProtocol:
    settings = get_settings()
    return RecursiveTokenChunker(
        tokenizer=get_tokenizer(),
        max_tokens=settings.CHUNK_MAX_TOKENS,
        overlap_tokens=settings.CHUNK_OVERLAP_TOKENS,
    )


@lru_cache
def get_embedder() -> EmbedderProtocol:
    settings = get_settings()
    return BgeM3Embedder(
        model_path=settings.MODEL_PATH_BGE_M3,
        device=resolve_runtime_device(settings.DEVICE),
        max_length=settings.CHUNK_MAX_TOKENS,
    )


@lru_cache
def get_chunk_store() -> ChunkStoreProtocol:
    settings = get_settings()
    postgres_store = (
        PostgresPgVectorChunkStore(
            host=settings.POSTGRES_HOST,
            port=settings.POSTGRES_PORT,
            dbname=settings.POSTGRES_DB,
            user=settings.POSTGRES_USER,
            password=settings.POSTGRES_PASSWORD,
        )
        if settings.ENABLE_PGVECTOR_SYNC
        else None
    )
    return CompositeChunkStore(
        memory_store=InMemoryChunkStore(),
        postgres_store=postgres_store,
        enable_pgvector=settings.ENABLE_PGVECTOR_SYNC,
    )


def get_pipeline_coordinator() -> IngestPipelineCoordinator:
    settings = get_settings()
    return IngestPipelineCoordinator(
        audio_store=get_audio_store(),
        preprocessor=get_audio_preprocessor(),
        asr_engine=get_asr_engine(),
        job_store=get_job_store(),
        lecture_store=get_lecture_store(),
        text_chunker=get_text_chunker(),
        embedder=get_embedder(),
        chunk_store=get_chunk_store(),
        low_vram_mode=settings.LOW_VRAM_MODE,
    )


@lru_cache
def get_reranker() -> RerankerProtocol:
    settings = get_settings()
    return BgeRerankerV2M3(
        model_path=settings.MODEL_PATH_RERANKER,
        device=resolve_runtime_device(settings.DEVICE),
    )


@lru_cache
def get_prompt_builder() -> GroundedPromptBuilder:
    return GroundedPromptBuilder()


@lru_cache
def get_llm_client() -> LLMClientProtocol:
    settings = get_settings()
    mode = settings.LLM_ENGINE_MODE.lower()
    if mode not in ("auto", "ollama", "transformers", "mock"):
        mode = "auto"
    return CompositeLLMClient(
        mode=mode,  # type: ignore[arg-type]
        ollama_client=OllamaGemmaClient(
            base_url=settings.OLLAMA_BASE_URL,
            model=settings.OLLAMA_MODEL,
        ),
        transformers_client=TransformersGemmaClient(
            model_path=settings.MODEL_PATH_GEMMA,
            device=resolve_runtime_device(settings.DEVICE),
        ),
        mock_client=FakeLLMClient(),
    )


@lru_cache
def get_telemetry_store() -> TelemetryStoreProtocol:
    settings = get_settings()
    pg_telemetry = (
        PostgresTelemetryStore(
            host=settings.POSTGRES_HOST,
            port=settings.POSTGRES_PORT,
            dbname=settings.POSTGRES_DB,
            user=settings.POSTGRES_USER,
            password=settings.POSTGRES_PASSWORD,
        )
        if settings.ENABLE_PGVECTOR_SYNC
        else None
    )
    return CompositeTelemetryStore(
        memory_store=InMemoryTelemetryStore(),
        postgres_store=pg_telemetry,
        enable_pgvector=settings.ENABLE_PGVECTOR_SYNC,
    )


def get_rag_pipeline_coordinator() -> RagPipelineCoordinator:
    settings = get_settings()
    return RagPipelineCoordinator(
        embedder=get_embedder(),
        chunk_store=get_chunk_store(),
        reranker=get_reranker(),
        prompt_builder=get_prompt_builder(),
        llm_client=get_llm_client(),
        telemetry_store=get_telemetry_store(),
        low_vram_mode=settings.LOW_VRAM_MODE,
        default_retrieval_top_k=settings.RAG_RETRIEVAL_TOP_K,
        query_prep_model=settings.OLLAMA_QUERY_PREP_MODEL,
    )
