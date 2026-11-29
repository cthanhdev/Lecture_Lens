# 📖 LectureLens Domain Glossary

Canonical domain terminology (**Ubiquitous Language**) for **LectureLens Core Backend** (`src/lecturelens/`). All engineers, AI agents, and technical documents should use these terms consistently.

---

## 1. 🏗️ Core Architecture & Privacy

**LectureLens Core Backend**:
The standalone Python FastAPI service (`src/lecturelens/`) that handles audio ingest, Vietnamese ASR, recursive chunking, BGE-M3 dual embeddings, 2-Stage Neural RAG, and PostgreSQL persistence.
_Avoid_: LectureApp, SmartLecture, Gateway-dependent AI Service.

**Privacy-First & On-Premise AI**:
Core architectural constraint ([ADR 0001](./docs/adr/0001-privacy-first-local-ai-architecture.md)): all ASR, vectorization, reranking, and LLM inference run 100% locally with zero external cloud calls.
_Avoid_: Cloud AI, External SaaS API, OpenAI integration, Third-party STT.

**Standalone Core Backend**:
Architectural decision ([ADR 0005](./docs/adr/0005-standalone-python-core-backend.md)) consolidating the backend into a single FastAPI service exposing `/api/v1/*` directly, without a Spring Boot gateway or discontinued mobile/web frontends.

---

## 2. 🧠 AI & Retrieval Pipeline

**PhoWhisper**:
Vietnamese-specialized ASR model (`phowhisper-medium` / `phowhisper-base`) producing sentence-segmented transcripts with `[MM:SS]` timestamps.
_Avoid_: Whisper Cloud, Whisper API.

**Recursive Token Chunker (`[I5]`)**:
`RecursiveTokenChunker` splitting `transcript.json` into doubly-linked chunks (`prev_chunk_id` / `next_chunk_id`) with `CHUNK_MAX_TOKENS=512` and `CHUNK_OVERLAP_TOKENS=64`.

**BGE-M3 Dual Embedder (`[I6]`)**:
`BgeM3Embedder` loaded via `transformers` + `sparse_linear.pt`, producing L2-normalized `halfvec(1024)` dense embeddings and `JSONB` lexical weights.

**2-Stage Neural RAG**:
Two-stage retrieval combining 3-Stream Hybrid RRF (`Dense HNSW + TSVector + pg_trgm`) candidate retrieval with `BGE-Reranker-v2-m3` cross-encoder precision reranking before grounded `Gemma 4` generation.
_Avoid_: Single-stage vector search, Naive RAG.

**3-Way Context Expansion**:
Expanding each retrieved chunk with its `PREVIOUS` and `NEXT` linked chunks (`idx_chunks_nav`) prior to cross-encoder reranking and prompt construction.

**LOW_VRAM_MODE & GPU Semaphore**:
Sequential model lifecycle guarded by `GLOBAL_GPU_SEMAPHORE = asyncio.Semaphore(1)` that unloads `PhoWhisper` at `STT_COMPLETED` before loading `BGE-M3`, allowing the full pipeline to run on 4 GB VRAM GPUs or CPU (`DEVICE=auto`).

---

## 3. 🗄️ Persistence, Lifecycle & Security

**Lecture (`core.lectures`)**:
Primary domain entity tracking an uploaded lecture's title, original filename, duration, language, `status`, `latest_job_id`, and `chunk_count`.

**IngestJob (`core.ingest_jobs`)**:
Async pipeline execution record linked to a `Lecture` (`ON DELETE CASCADE`), tracking `status` (`QUEUED`, `PROCESSING_STT`, `STT_COMPLETED`, `CHUNKING`, `EMBEDDING`, `READY`, `FAILED`), `progress_percentage` (`0..100`), and `error_message`.

**Startup Crash Recovery**:
FastAPI `lifespan` startup routine calling `job_store.mark_interrupted_jobs_failed()` to transition any in-progress jobs left behind by an abrupt server restart to `FAILED` (`"Interrupted by server restart"`).

**Optional API Key (`X-API-Key`)**:
Lightweight header authentication in `lecturelens.api.security.verify_api_key`: disabled when `API_KEY=""` for local dev, and constant-time verified via `secrets.compare_digest` when configured.

**Thin Test Client (`TEST/`)**:
Decoupled static HTML verification studio served by `TEST/server.py` (`<60` lines, port `8088`, zero imports from `lecturelens`) calling `/api/v1/*` directly over CORS.
