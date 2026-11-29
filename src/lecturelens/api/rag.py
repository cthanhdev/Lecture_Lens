"""
Public Search & Online 2-Pass Pre-RAG Router (`/api/v1/search/*`, `/api/v1/chunks/*`, `/api/v1/rag/*`, `/api/v1/llm/*`).
"""
import asyncio
import logging
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status

from lecturelens.api.schemas import (
    ExpandedContextItem,
    ExpandedContextResponse,
    HybridSearchRequest,
    HybridSearchResponse,
    HybridSearchResultItem,
    LlmGenerateRequest,
    LlmGenerateResponse,
    RagPresetsResponse,
    RagQueryRequest,
    RagQueryResponse,
    RagRetrieveRequest,
    RagRetrieveResponse,
    TelemetryListResponse,
)
from lecturelens.api.security import verify_api_key
from lecturelens.core.embedder import EmbedderProtocol
from lecturelens.core.prompt_builder import GroundedPromptBuilder
from lecturelens.dependencies import (
    get_chunk_store,
    get_embedder,
    get_prompt_builder,
    get_rag_pipeline_coordinator,
    get_telemetry_store,
)
from lecturelens.pipelines.ingest_pipeline import GLOBAL_GPU_SEMAPHORE
from lecturelens.pipelines.rag_pipeline import RagPipelineCoordinator
from lecturelens.stores.chunk_store import ChunkStoreProtocol
from lecturelens.stores.telemetry_store import TelemetryStoreProtocol

logger = logging.getLogger("lecturelens.rag_router")

router = APIRouter(
    prefix="/api/v1",
    tags=["RAG & Search"],
    dependencies=[Depends(verify_api_key)],
)


@router.post("/search/hybrid", response_model=HybridSearchResponse)
async def search_hybrid_rrf(
    request: HybridSearchRequest,
    embedder: EmbedderProtocol = Depends(get_embedder),
    chunk_store: ChunkStoreProtocol = Depends(get_chunk_store),
):
    """
    Embeds a Vietnamese query with BGE-M3 and executes 3-stream Hybrid RRF search
    (Dense halfvec + Unaccented Lexical + Fuzzy Trigram) with optional context expansion.
    """
    if not request.lecture_ids or not request.query.strip():
        return HybridSearchResponse(
            query=request.query,
            lecture_ids=request.lecture_ids,
            total_results=0,
            results=[],
        )

    loop = asyncio.get_running_loop()
    async with GLOBAL_GPU_SEMAPHORE:
        query_embedding = await loop.run_in_executor(
            None,
            lambda: embedder.encode_query(request.query),
        )

    raw_hits = chunk_store.search_hybrid_rrf(
        lecture_ids=request.lecture_ids,
        query_embedding=query_embedding.dense_halfvec,
        query_text=request.query,
        top_k=request.top_k,
    )

    items: list[HybridSearchResultItem] = []
    for hit in raw_hits:
        expanded = []
        if request.include_context:
            ctx_rows = chunk_store.get_expanded_context(hit["chunk_id"])
            expanded = [ExpandedContextItem(**row) for row in ctx_rows]
        items.append(HybridSearchResultItem(**hit, expanded_context=expanded))

    return HybridSearchResponse(
        query=request.query,
        lecture_ids=request.lecture_ids,
        total_results=len(items),
        results=items,
    )


@router.get("/chunks/{chunk_id}/context", response_model=ExpandedContextResponse)
async def get_chunk_expanded_context(
    chunk_id: UUID,
    chunk_store: ChunkStoreProtocol = Depends(get_chunk_store),
):
    """Retrieves PREVIOUS, CURRENT, and NEXT linked chunks for a target chunk_id."""
    context_rows = chunk_store.get_expanded_context(chunk_id)
    if not context_rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chunk '{chunk_id}' not found.",
        )
    return ExpandedContextResponse(
        chunk_id=chunk_id,
        context=[ExpandedContextItem(**item) for item in context_rows],
    )


@router.get("/rag/presets", response_model=RagPresetsResponse)
async def get_rag_presets(
    prompt_builder: GroundedPromptBuilder = Depends(get_prompt_builder),
):
    """Returns built-in Pass 1 ([Q1] query prep) and Pass 2 ([Q5] Gemma 4 + RAG) prompt presets."""
    return RagPresetsResponse(**prompt_builder.get_presets())


@router.post("/rag/retrieve", response_model=RagRetrieveResponse)
async def retrieve_rag_context(
    request: RagRetrieveRequest,
    coordinator: RagPipelineCoordinator = Depends(get_rag_pipeline_coordinator),
):
    """Executes [Q2]–[Q4]: BGE-M3 Query -> 3-Stream RRF -> 3-Way Expand -> Cross-Encoder Rerank."""
    return await coordinator.retrieve_only(request)


@router.post("/llm/generate", response_model=LlmGenerateResponse)
async def generate_multi_pass_llm(
    request: LlmGenerateRequest,
    coordinator: RagPipelineCoordinator = Depends(get_rag_pipeline_coordinator),
):
    """Executes [Q5]–[Q6+]: Gemma 4 + RAG -> [Q6+] Extra Custom System Prompt Stages."""
    try:
        return await coordinator.run_stage_chain(request)
    except RuntimeError as exc:
        logger.exception("Online RAG generation failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/rag/query", response_model=RagQueryResponse)
async def execute_rag_query(
    request: RagQueryRequest,
    coordinator: RagPipelineCoordinator = Depends(get_rag_pipeline_coordinator),
):
    """
    Unified 2-Pass Pre-RAG Online endpoint executing:
      [Q1] Gemma 4 Query Prep -> [Q2] BGE-M3 + RRF (with Query Drift Guard) -> [Q3] Expand
      -> [Q4] Reranker -> [Q5] Gemma 4 + RAG -> [Q6+] Extra Stages -> Audit Logs.
    """
    try:
        return await coordinator.run_query(request)
    except RuntimeError as exc:
        logger.exception("Online RAG query failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.get("/rag/telemetry", response_model=TelemetryListResponse)
async def get_rag_telemetry(
    lecture_id: UUID | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    telemetry_store: TelemetryStoreProtocol = Depends(get_telemetry_store),
):
    """Returns recent RAG audit telemetry records."""
    items = telemetry_store.list_recent(lecture_id=lecture_id, limit=limit)
    return TelemetryListResponse(total=len(items), items=items)
