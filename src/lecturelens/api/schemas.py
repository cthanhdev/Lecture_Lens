"""
Pydantic Schemas for LectureLens Core Backend:
Lectures, Ingest Jobs, Manifest, Transcript, Chunks, Hybrid Search, and 2-Pass Pre-RAG.
"""
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field


JobStatus = Literal[
    "QUEUED",
    "PROCESSING_STT",
    "STT_COMPLETED",
    "CHUNKING",
    "EMBEDDING",
    "READY",
    "FAILED",
]
PromptProfile = Literal["qa_refine", "cornell_notes", "quiz_json", "custom"]
ResponseFormat = Literal["text", "json"]


class LLMStageConfig(BaseModel):
    """Configuration for a pluggable Gemma 4 extra stage ([Q6+])."""

    model_config = ConfigDict(populate_by_name=True)

    stage_id: str = Field(..., alias="stageId", min_length=1, max_length=64)
    system_prompt: str = Field(..., alias="systemPrompt", min_length=1)
    response_format: ResponseFormat = Field(default="text", alias="responseFormat")
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_new_tokens: int = Field(default=512, alias="maxNewTokens", ge=1, le=4096)
    enabled: bool = Field(default=True)


# =========================================================================
# Lectures & Ingest Jobs Public API Schemas
# =========================================================================


class LectureUploadResponse(BaseModel):
    """Response payload for POST /api/v1/lectures (202 Accepted)."""

    lecture_id: UUID
    job_id: UUID
    status: JobStatus = "QUEUED"
    message: str = "Lecture upload accepted for ingestion."


class LectureResponse(BaseModel):
    """Public representation of a lecture record (`core.lectures`)."""

    id: UUID
    title: str
    original_filename: str
    file_extension: str
    duration_seconds: float | None = None
    language: str = "vi"
    status: JobStatus = "QUEUED"
    latest_job_id: UUID | None = None
    chunk_count: int = 0
    metadata: dict = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class LectureListResponse(BaseModel):
    """Paginated response payload for GET /api/v1/lectures."""

    total: int
    limit: int
    offset: int
    items: list[LectureResponse]


class JobResponse(BaseModel):
    """Public representation of an ingest job record (`core.ingest_jobs`)."""

    id: UUID
    lecture_id: UUID
    status: JobStatus
    progress_percentage: int = 0
    error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class ReprocessRequest(BaseModel):
    """Request payload for POST /api/v1/lectures/{lecture_id}/reprocess."""

    stage: Literal["all", "stage2"] = "all"


class DeleteLectureResponse(BaseModel):
    """Response payload for DELETE /api/v1/lectures/{lecture_id}."""

    deleted: bool = True
    lecture_id: UUID
    deleted_chunks: int = 0
    deleted_jobs: int = 0
    deleted_artifacts: int = 0


# =========================================================================
# Ingest Pipeline, Manifest & Artifact Schemas
# =========================================================================


class IngestRequest(BaseModel):
    """Internal/pipeline request identifiers for audio ingestion."""

    model_config = ConfigDict(populate_by_name=True)

    job_id: UUID = Field(..., alias="jobId")
    lecture_id: UUID = Field(..., alias="lectureId")
    file_extension: str = Field(
        ...,
        alias="fileExtension",
        pattern=r"^(mp3|wav|m4a|aac|flac)$",
        description="Audio extension without dot, must match whitelist",
    )


class IngestResponse(BaseModel):
    status: Literal["ACCEPTED", "REJECTED"] = "ACCEPTED"
    message: str = "Ingest pipeline background task spawned."


class OriginalAudioMeta(BaseModel):
    filename: str
    extension: str
    size_bytes: int
    sha256: str
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class NormalizedAudioMeta(BaseModel):
    rel_path: str
    sample_rate_hz: int = 16000
    channels: int = 1
    bits_per_sample: int = 16
    duration_seconds: float = 0.0


class SttMeta(BaseModel):
    status: Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"] = "PENDING"
    model: str = "phowhisper-base"
    device: str = "cuda:0"
    attempts: int = 1
    last_error: str | None = None
    transcript_rel_path: str | None = None


class ChunkingMeta(BaseModel):
    """Metadata tracking Stage 2 ([I5] Chunking & [I6] BGE-M3 Embedding) progress."""

    status: Literal["PENDING", "CHUNKING", "EMBEDDING", "COMPLETED", "FAILED"] = "PENDING"
    model: str = "bge-m3"
    chunk_count: int = 0
    chunks_rel_path: str | None = None
    db_synced: bool = False
    last_error: str | None = None


class ManifestSchema(BaseModel):
    """Per-job manifest representing the O(1) truth source for a given jobId."""

    schema_version: int = 1
    job_id: UUID
    lecture_id: UUID
    original: OriginalAudioMeta
    normalized: NormalizedAudioMeta | None = None
    stt: SttMeta = Field(default_factory=SttMeta)
    chunking: ChunkingMeta = Field(default_factory=ChunkingMeta)


class TranscriptSegment(BaseModel):
    """Individual time-stamped spoken segment."""

    id: int
    start_time_seconds: float
    end_time_seconds: float
    timestamp_label: str
    text: str


class TranscriptGeneratedMeta(BaseModel):
    model: str = "phowhisper-base"
    language: str = "vi"
    device: str = "cuda:0"
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    processing_seconds: float = 0.0


class TranscriptAudioMeta(BaseModel):
    duration_seconds: float
    sample_rate_hz: int = 16000


class TranscriptSchema(BaseModel):
    """Data contract for Phase 1 output artifact."""

    schema_version: int = 1
    job_id: UUID
    lecture_id: UUID
    generated: TranscriptGeneratedMeta
    audio: TranscriptAudioMeta
    full_text: str
    segments: list[TranscriptSegment]


class LectureChunkSchema(BaseModel):
    """Embedded lecture chunk contract matching rag.lecture_chunks."""

    id: UUID
    lecture_id: UUID
    chunk_index: int
    start_time_seconds: float
    end_time_seconds: float
    start_timestamp_display: str
    end_timestamp_display: str
    speaker_label: str = "LECTURER"
    content: str
    token_count: int
    embedding_half: list[float]
    lexical_weights: dict[str, float] = Field(default_factory=dict)
    prev_chunk_id: UUID | None = None
    next_chunk_id: UUID | None = None
    metadata: dict = Field(default_factory=dict)


class ChunksArtifactSchema(BaseModel):
    """Data contract for Phase 2 output artifact (chunks/{job_id}/chunks.json)."""

    schema_version: int = 1
    job_id: UUID
    lecture_id: UUID
    model: str = "bge-m3"
    max_tokens: int = 512
    overlap_tokens: int = 64
    total_chunks: int
    processing_seconds: float = 0.0
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    chunks: list[LectureChunkSchema]


class ChunkAndEmbedRequest(BaseModel):
    """Request payload to trigger Stage 2 from an existing transcript.json artifact."""

    model_config = ConfigDict(populate_by_name=True)

    job_id: UUID = Field(..., alias="jobId")
    lecture_id: UUID | None = Field(default=None, alias="lectureId")
    sync_to_db: bool = Field(default=True, alias="syncToDb")


class ChunkAndEmbedResponse(BaseModel):
    """Response payload returned after Stage 2 chunking & embedding completes."""

    status: Literal["COMPLETED", "FAILED"] = "COMPLETED"
    job_id: UUID
    lecture_id: UUID
    chunk_count: int
    db_synced: bool
    chunks_rel_path: str


# =========================================================================
# Hybrid Search & Context Expansion Schemas
# =========================================================================


class HybridSearchRequest(BaseModel):
    """Request payload for 3-stream Vietnamese hybrid RRF search."""

    model_config = ConfigDict(populate_by_name=True)

    lecture_ids: list[UUID] = Field(..., alias="lectureIds")
    query: str
    top_k: int = Field(default=10, alias="topK", ge=1, le=50)
    include_context: bool = Field(default=True, alias="includeContext")


class ExpandedContextItem(BaseModel):
    """Single neighbor or center chunk returned by 3-way context expansion."""

    position: Literal["PREVIOUS", "CURRENT", "NEXT"]
    chunk_id: UUID
    start_timestamp_display: str
    end_timestamp_display: str
    speaker_label: str = "LECTURER"
    content: str


class HybridSearchResultItem(BaseModel):
    """Ranked candidate chunk from 3-stream RRF hybrid retrieval."""

    chunk_id: UUID
    lecture_id: UUID
    chunk_index: int
    start_time_seconds: float
    end_time_seconds: float
    start_timestamp_display: str
    end_timestamp_display: str
    speaker_label: str = "LECTURER"
    content: str
    prev_chunk_id: UUID | None = None
    next_chunk_id: UUID | None = None
    dense_score: float = 0.0
    lexical_rank: int | None = None
    fuzzy_rank: int | None = None
    rrf_total_score: float = 0.0
    lexical_weights: dict[str, float] = Field(default_factory=dict)
    expanded_context: list[ExpandedContextItem] = Field(default_factory=list)


class HybridSearchResponse(BaseModel):
    """Response payload for hybrid RRF search."""

    query: str
    lecture_ids: list[UUID]
    total_results: int
    results: list[HybridSearchResultItem]


class ExpandedContextResponse(BaseModel):
    """Response payload for GET /api/v1/chunks/{chunk_id}/context."""

    chunk_id: UUID
    context: list[ExpandedContextItem]


# =========================================================================
# Online RAG & Multi-Pass Gemma 4 ([Q1]–[Q6+]) Schemas
# =========================================================================


class RagCitationItem(BaseModel):
    """Reranked lecture chunk citation returned alongside generated answers."""

    chunk_id: UUID
    lecture_id: UUID
    chunk_index: int
    start_time_seconds: float
    end_time_seconds: float
    start_timestamp_display: str
    end_timestamp_display: str
    speaker_label: str = "LECTURER"
    text_snippet: str
    content: str
    dense_score: float = 0.0
    lexical_rank: int | None = None
    fuzzy_rank: int | None = None
    rrf_total_score: float = 0.0
    rerank_logit: float = 0.0
    rerank_score: float = 0.0
    expanded_context: list[ExpandedContextItem] = Field(default_factory=list)


class StageOutputItem(BaseModel):
    """Trace record for one LLM generation pass ([Q1], [Q5], or [Q6+])."""

    stage_id: str
    profile: str
    system_prompt: str
    user_prompt: str
    response_format: ResponseFormat = "text"
    output: str
    model: str
    engine: str
    latency_ms: float = 0.0


class RagTelemetryMeta(BaseModel):
    """Per-stage latency and pipeline telemetry for [Q1]–[Q6+]."""

    candidates_retrieved: int = 0
    reranked_count: int = 0
    query_prep_ms: float = 0.0
    embed_ms: float = 0.0
    retrieval_ms: float = 0.0
    expand_ms: float = 0.0
    rerank_ms: float = 0.0
    llm_ms: float = 0.0
    total_ms: float = 0.0


class RagRetrieveRequest(BaseModel):
    """Request payload for POST /api/v1/rag/retrieve ([Q2]–[Q4])."""

    model_config = ConfigDict(populate_by_name=True)

    lecture_ids: list[UUID] = Field(..., alias="lectureIds")
    query: str
    top_k: int = Field(default=5, alias="topK", ge=1, le=25)
    retrieval_top_k: int = Field(default=25, alias="retrievalTopK", ge=1, le=50)
    include_context: bool = Field(default=True, alias="includeContext")


class RagRetrieveResponse(BaseModel):
    """Response payload for POST /api/v1/rag/retrieve ([Q2]–[Q4])."""

    query: str
    lecture_ids: list[UUID]
    total_candidates: int
    total_reranked: int
    results: list[RagCitationItem]
    telemetry: RagTelemetryMeta


class LlmGenerateRequest(BaseModel):
    """Request payload for POST /api/v1/llm/generate ([Q5]–[Q6+])."""

    model_config = ConfigDict(populate_by_name=True)

    query: str
    prepared_query: str | None = Field(default=None, alias="preparedQuery")
    contexts: list[dict] = Field(default_factory=list)
    system_prompt: str | None = Field(default=None, alias="systemPrompt")
    prompt_profile: PromptProfile = Field(default="qa_refine", alias="promptProfile")
    response_format: ResponseFormat | None = Field(default=None, alias="responseFormat")
    use_expanded_context: bool = Field(default=True, alias="useExpandedContext")
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_new_tokens: int = Field(default=512, alias="maxNewTokens", ge=1, le=4096)
    extra_stages: list[LLMStageConfig] = Field(default_factory=list, alias="extraStages")


class LlmGenerateResponse(BaseModel):
    """Response payload for POST /api/v1/llm/generate ([Q5]–[Q6+])."""

    query: str
    prepared_query: str = ""
    answer: str
    stage_outputs: list[StageOutputItem]
    llm_ms: float = 0.0


class RagQueryRequest(BaseModel):
    """Unified Request payload for POST /api/v1/rag/query (2-Pass Pre-RAG)."""

    model_config = ConfigDict(populate_by_name=True)

    lecture_ids: list[UUID] = Field(..., alias="lectureIds")
    query: str
    top_k: int = Field(default=5, alias="topK", ge=1, le=25)
    retrieval_top_k: int = Field(default=25, alias="retrievalTopK", ge=1, le=50)
    query_system_prompt: str | None = Field(default=None, alias="querySystemPrompt")
    system_prompt: str | None = Field(default=None, alias="systemPrompt")
    prompt_profile: PromptProfile = Field(default="qa_refine", alias="promptProfile")
    response_format: ResponseFormat | None = Field(default=None, alias="responseFormat")
    use_expanded_context: bool = Field(default=True, alias="useExpandedContext")
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    max_new_tokens: int = Field(default=512, alias="maxNewTokens", ge=1, le=4096)
    extra_stages: list[LLMStageConfig] = Field(default_factory=list, alias="extraStages")


class RagQueryResponse(BaseModel):
    """Unified Response payload for POST /api/v1/rag/query (2-Pass Pre-RAG)."""

    query: str
    prepared_query: str = ""
    lecture_ids: list[UUID]
    answer: str
    stage_outputs: list[StageOutputItem] = Field(default_factory=list)
    citations: list[RagCitationItem] = Field(default_factory=list)
    telemetry: RagTelemetryMeta = Field(default_factory=RagTelemetryMeta)


class RagPresetItem(BaseModel):
    id: str
    label: str
    default_response_format: ResponseFormat
    description: str
    system_prompt: str


class RagPresetsResponse(BaseModel):
    default_query_system_prompt: str
    presets: list[RagPresetItem]


class TelemetryListResponse(BaseModel):
    """Response payload for GET /api/v1/rag/telemetry."""

    total: int
    items: list[dict]
