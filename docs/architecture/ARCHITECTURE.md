# LectureLens Core Backend (v2.0.0) — System Architecture & Technical Reference

> **Scope:** Standalone Python FastAPI Core Backend (`src/lecturelens/`, `db/`, `TEST/`, `docker-compose*.yml`)
> **Architecture Style:** Modular Layered Monolith with In-Process Async Pipeline & 100% On-Premise AI Inference (ADR 0001, ADR 0005)
> **License:** Apache-2.0

---

## 1. System Architecture & Technology Stack Diagram

![LectureLens Core Backend — System Architecture & Technology Stack](./01-system-architecture.jpg)

---

## 2. Detailed Backend Data Flow Diagram

![LectureLens Core Backend — End-to-End Backend Data Flow](./02-backend-data-flow.jpg)

---

## 3. Deployment Architecture Diagram

![LectureLens Core Backend — On-Premise Deployment Architecture](./03-deployment-architecture.jpg)

---

## 4. Database Architecture & Entity-Relationship Diagram (ERD)

**Database Engine:** PostgreSQL 16 + `pgvector 0.7+` (`pgvector/pgvector:pg16`)
**Enabled Extensions:** `vector`, `unaccent`, `pg_trgm`, `uuid-ossp`
**Access Layer:** `psycopg2-binary` via `Composite*Store` pattern (`Postgres*Store` primary with `InMemory*Store` automatic fallback for test/offline isolation).

```mermaid
erDiagram
    CORE_LECTURES {
        uuid id PK "DEFAULT gen_random_uuid()"
        varchar title "NOT NULL"
        varchar original_filename "NOT NULL"
        varchar file_extension "NOT NULL"
        numeric duration_seconds "Nullable"
        varchar language "DEFAULT 'vi'"
        varchar status "QUEUED..READY|FAILED"
        uuid latest_job_id "Logical ref to latest job"
        int chunk_count "DEFAULT 0"
        jsonb metadata "DEFAULT '{}'"
        timestamptz created_at
        timestamptz updated_at
    }

    CORE_INGEST_JOBS {
        uuid id PK "DEFAULT gen_random_uuid()"
        uuid lecture_id FK "REFERENCES core.lectures(id) ON DELETE CASCADE"
        varchar status "QUEUED..READY|FAILED"
        int progress_percentage "0..100"
        text error_message "Nullable"
        timestamptz started_at
        timestamptz completed_at
        timestamptz created_at
        timestamptz updated_at
    }

    RAG_LECTURE_CHUNKS {
        uuid id PK "DEFAULT gen_random_uuid()"
        uuid lecture_id "Logical ref to core.lectures(id)"
        int chunk_index "UNIQUE(lecture_id, chunk_index)"
        numeric start_time_seconds
        numeric end_time_seconds
        varchar start_timestamp_display "GENERATED STORED [MM:SS]"
        varchar end_timestamp_display "GENERATED STORED [MM:SS]"
        varchar speaker_label "DEFAULT 'LECTURER'"
        text content "NOT NULL"
        text content_unaccent "GENERATED STORED"
        int token_count "DEFAULT 0"
        halfvec embedding_half "halfvec(1024) NOT NULL"
        jsonb lexical_weights "DEFAULT '{}'"
        tsvector tsv_content "GENERATED STORED"
        uuid prev_chunk_id "Self-ref doubly-linked list"
        uuid next_chunk_id "Self-ref doubly-linked list"
        jsonb metadata "DEFAULT '{}'"
        timestamptz created_at
    }

    RAG_AUDIT_LOGS {
        uuid id PK "DEFAULT gen_random_uuid()"
        uuid lecture_id "Logical ref to core.lectures(id)"
        text query_text "NOT NULL"
        uuid_array top_chunks_retrieved "UUID[]"
        float_array rerank_scores "FLOAT[]"
        int latency_retrieval_ms
        int latency_rerank_ms
        int latency_llm_ms
        timestamptz created_at
    }

    CORE_LECTURES ||--o{ CORE_INGEST_JOBS : "tracks async runs (FK CASCADE)"
    CORE_LECTURES ||--o{ RAG_LECTURE_CHUNKS : "segmented into (logical lecture_id)"
    CORE_LECTURES ||--o{ RAG_AUDIT_LOGS : "audited by (logical lecture_id)"
    RAG_LECTURE_CHUNKS |o--o| RAG_LECTURE_CHUNKS : "prev_chunk_id / next_chunk_id"
```

### Key Indexes & Database-Side Search Functions (`db/rag_schema_complete.sql`)

| Object | Type | Purpose |
|---|---|---|
| `idx_chunks_hnsw_cosine` | `HNSW (halfvec_cosine_ops, m=16, ef_construction=64)` | Fast approximate nearest-neighbor dense semantic retrieval (`BGE-M3` 1024-dim half-precision vectors). |
| `idx_chunks_tsv` | `GIN (tsv_content)` | Exact/lexical Vietnamese full-text search over accent-stripped `simple` tsvector. |
| `idx_chunks_trgm_unaccent` | `GIN (content_unaccent gin_trgm_ops)` | Fuzzy trigram matching for typos and ASR phonetic variations. |
| `idx_chunks_lecture_timeline` | `B-Tree (lecture_id, start_time_seconds)` | Chronological lecture playback and chunk ordering. |
| `idx_chunks_nav` | `B-Tree (id, prev_chunk_id, next_chunk_id)` | O(1) lookup for 3-way context window expansion. |
| `idx_core_ingest_jobs_active` | Partial `B-Tree` (`QUEUED`, `PROCESSING_STT`, `CHUNKING`, `EMBEDDING`) | Fast startup crash-recovery scans for interrupted jobs. |
| `rag.search_vietnamese_rag_rrf(...)` | SQL Function (`STABLE`) | Executes 3-stream Hybrid Search (`dense_stream` + `lexical_stream` + `fuzzy_stream`) merged via Reciprocal Rank Fusion (`k=60`). |
| `rag.get_expanded_context(p_chunk_id)` | SQL Function (`STABLE`) | Returns `PREVIOUS + CURRENT + NEXT` chunks via doubly-linked IDs. |

---

## 5. Architecture Layer Explanations

### A. Client / Presentation Layer
- **Implemented:**
  - **Thin Test UI (`TEST/server.py`, Port `:8088`):** Decoupled static HTML/JS verification studio (`<60` lines of Python stdlib `http.server`, zero imports from `lecturelens`) communicating purely over `/api/v1/*`.
  - **Swagger UI (`/docs`) & OpenAPI 3 (`/openapi.json`):** Auto-generated interactive API explorer served by FastAPI.
  - **REST API Clients:** Standard HTTP clients (`curl`, Postman, or future external web/mobile apps).
- **Not Implemented in This Repo:** Dedicated React/Next.js frontend, Native Mobile app (Expo SDK 58 was superseded by ADR 0005), Admin Dashboard.

### B. API / Entry Layer
- **Implemented:**
  - **Uvicorn ASGI Server (`:8000`) & FastAPI (`src/lecturelens/main.py`):** Non-blocking HTTP/REST ingress and OpenAPI contract enforcement.
  - **CORSMiddleware:** Configurable cross-origin policy via `settings.CORS_ORIGINS`.
  - **Pydantic v2 (`src/lecturelens/api/schemas.py`):** Strict request/response validation and serialization.
  - **Lifespan Startup Crash Recovery:** Automatically marks any interrupted in-progress ingest jobs as `FAILED` on server boot.
- **Optional:**
  - **X-API-Key Guard (`src/lecturelens/api/security.py`):** Timing-attack resistant (`secrets.compare_digest`) header authentication on all `/api/v1/*` routes except `GET /api/v1/health`. Bypassed in local dev when `API_KEY` is empty.
- **Not Implemented:** Reverse Proxy (Nginx/Traefik), API Gateway, Load Balancer, Rate Limiting.

### C. Backend / Application Layer
- **Implemented:** Clean 4-package modular architecture under `src/lecturelens/` wired with `@lru_cache` dependency injection (`dependencies.py`):
  - **Routers (`api/`):** HTTP boundary handlers (`health.py`, `lectures.py`, `jobs.py`, `rag.py`).
  - **Pipelines (`pipelines/`):** Orchestrators for Async Ingest (`IngestPipelineCoordinator`) and Sync 2-Pass Pre-RAG (`RagPipelineCoordinator`), coordinated by `GLOBAL_GPU_SEMAPHORE = asyncio.Semaphore(1)` + `LOW_VRAM_MODE=true` to stay within 4 GB VRAM.
  - **Core Engines (`core/`):** Audio preprocessing (`FFmpeg`), Energy VAD, `PhoWhisper` ASR, `RecursiveTokenChunker`, `BGE-M3` embedder, `bge-reranker-v2-m3`, `GroundedPromptBuilder`, and `CompositeLLMClient`.
  - **Data Access Stores (`stores/`):** Composite repository layer bridging PostgreSQL (`psycopg2`) and in-memory test fallbacks, plus local filesystem storage (`LocalVolumeAudioStore`).
- **Not Implemented:** External message brokers (Kafka/RabbitMQ) or distributed task queues (Celery/RQ); asynchronous ingestion uses in-process FastAPI `BackgroundTasks`.

### D. Data / Storage Layer
- **Implemented:**
  - **PostgreSQL 16 + `pgvector 0.7+` (`:5432`):** Unified relational + vector + full-text + trigram store partitioned into `core` and `rag` schemas.
  - **Local Volume Store (`/volumes/rag_data`):** Stores raw/normalized audio files, immutable SHA-256 manifests, timestamped transcript JSONs, and chunk artifacts (`audio/`, `transcripts/`, `chunks/`, `ingest/`).
  - **Local Model Weights (`/models:ro`):** Read-only bind mount for offline HuggingFace model weights.
- **Not Implemented:** External Cache (Redis), Object Storage (S3/MinIO), Dedicated Search Engine (Elasticsearch).

### E. External / Host-Local Services Layer
- **Implemented (On-Premise Host):**
  - **Ollama (`http://host.docker.internal:11434`):** Host-local LLM inference runtime serving `Gemma 4` (`gemma4:e2b` / `gemma4:e4b`) via HTTP/REST (`httpx`), with in-process `TransformersGemmaClient` fallback.
- **Setup-Time Only:**
  - **HuggingFace Hub:** Used exclusively offline/at setup time via `scripts/download_models.py` to cache weights into `./models/`. Zero runtime cloud calls.
- **Not Implemented:** Cloud AI APIs (OpenAI/Gemini API), Payment Gateways, Email/SMS Services.

### F. Infrastructure / Deployment Layer
- **Implemented:**
  - **Docker (`python:3.11-slim` + `ffmpeg` + `libsndfile1` + `libpq-dev`)** with built-in container healthcheck (`curl /api/v1/health`).
  - **Docker Compose (`docker-compose.yml`):** Portable 2-container stack (`lecturelens-api` + `lecturelens-db`) on isolated bridge network `lecturelens-net` with named volume `pgdata`.
  - **Optional NVIDIA GPU Overlay (`docker-compose.gpu.yml`):** Tuned for 4 GB VRAM GPUs (`DEVICE=cuda`, `LOW_VRAM_MODE=true`, `6 CPU / 6G RAM / 1 NVIDIA GPU`).
  - **Quality & Observability Tooling:** `pytest` + `pytest-asyncio`, `ruff`, standard Python `logging`, and PostgreSQL `rag.rag_audit_logs` latency telemetry.
- **Not Implemented / Not Specified:** Kubernetes, CI/CD (GitHub Actions), Prometheus/Grafana/ELK.

---

## 6. Detailed Backend Modules Breakdown

| Package / Module | Main Responsibility | Key Components | Input → Output | Dependencies | DB Tables / Storage |
|---|---|---|---|---|---|
| **`api/health.py`** | Public liveness & runtime diagnostics | `GET /api/v1/health` | HTTP GET → Device, VRAM, model & pgvector status JSON | `config`, `dependencies` | Read-only DB ping |
| **`api/lectures.py`** | Audio upload, lecture CRUD, artifacts & reprocess | `POST/GET/DELETE /api/v1/lectures*`, `BackgroundTasks` | Multipart audio (`mp3/wav/m4a/aac/flac`) → `202 Accepted` / JSON / Audio stream | `security`, `stores`, `IngestPipelineCoordinator` | `core.lectures`, `core.ingest_jobs`, `rag.lecture_chunks`, `/volumes/rag_data` |
| **`api/jobs.py`** | Async job polling & integrity manifest lookup | `GET /api/v1/jobs/{job_id}`, `/manifest` | `job_id` → Status, progress (`0..100`), SHA-256 manifest | `security`, `job_store`, `audio_store` | `core.ingest_jobs`, `/volumes/rag_data/ingest` |
| **`api/rag.py`** | Hybrid search, context expansion, RAG Q&A & telemetry | `POST /api/v1/search/hybrid`, `/rag/retrieve`, `/rag/query`, `GET /rag/telemetry` | Query JSON → Ranked chunks / Grounded answer + `[MM:SS]` citations | `security`, `RagPipelineCoordinator`, `chunk_store`, `telemetry_store` | `rag.lecture_chunks`, `rag.rag_audit_logs` |
| **`pipelines/ingest_pipeline.py`** | End-to-end Stage 1 + Stage 2 async orchestration | `IngestPipelineCoordinator`, `GLOBAL_GPU_SEMAPHORE(1)` | Raw audio file → Timestamped transcript + embedded chunks | `core.preprocessing`, `core.vad_chunker`, `core.asr`, `core.text_chunker`, `core.embedder`, `stores.*` | `core.lectures`, `core.ingest_jobs`, `rag.lecture_chunks`, `/volumes/rag_data` |
| **`pipelines/rag_pipeline.py`** | 2-Pass Pre-RAG `[Q1]–[Q6+]` orchestration | `RagPipelineCoordinator` | User question + `lecture_ids` → Grounded answer + latency telemetry | `core.embedder`, `core.reranker`, `core.prompt_builder`, `core.llm_client`, `stores.chunk_store`, `stores.telemetry_store` | `rag.lecture_chunks`, `rag.rag_audit_logs` |
| **`core/*`** | Pure AI/audio processing & LLM clients | `FFmpegAudioPreprocessor`, `PhoWhisperEngine`, `RecursiveTokenChunker`, `BgeM3Embedder`, `BgeRerankerV2M3`, `GroundedPromptBuilder`, `CompositeLLMClient` | Audio/Text/Prompts → Normalized WAV / Transcript / Vectors / Reranked Context / LLM Answer | `torch`, `transformers`, `httpx`, `imageio-ffmpeg`, `soundfile`, `numpy` | `/models:ro`, Host Ollama `:11434` |
| **`stores/*`** | Persistence & Composite fallback abstraction | `CompositeLectureStore`, `CompositeJobStore`, `CompositeChunkStore`, `CompositeTelemetryStore`, `LocalVolumeAudioStore` | Domain models → Persisted SQL rows or disk files | `psycopg2-binary`, Python `pathlib` | `core.*`, `rag.*`, `/volumes/rag_data` |

---

## 7. Technology Stack Inventory

| Category | Technology | Version / Spec | Status | Responsibility |
|---|---|---|---|---|
| **Language** | Python | `>=3.11` (`python:3.11-slim`) | Implemented | Core backend runtime and AI pipeline orchestration |
| **Web Framework** | FastAPI | `>=0.111.0,<1.0.0` | Implemented | Async REST API, dependency injection, OpenAPI/Swagger generation |
| **ASGI Server** | Uvicorn (`standard`) | `>=0.30.0,<1.0.0` | Implemented | High-performance ASGI HTTP server on port `8000` |
| **Validation & Config** | Pydantic / Pydantic-Settings | `>=2.7.0` / `>=2.3.0` | Implemented | Strict request/response schemas and `.env` typed configuration |
| **HTTP Client** | HTTPX | `>=0.27.0` | Implemented | Async/sync HTTP calls to Host Ollama (`:11434`) |
| **Audio Processing** | FFmpeg, `imageio-ffmpeg`, `soundfile` | `>=0.4.9` / `>=0.12.1` | Implemented | 16 kHz mono WAV normalization, audio I/O, Energy VAD |
| **ML / Deep Learning** | PyTorch, HuggingFace `transformers`, `numpy` | `torch>=2.3`, `transformers>=5.22` | Implemented | Local GPU/CPU inference for ASR, embeddings, reranker, fallback LLM |
| **ASR Model** | `PhoWhisper` (`medium` / `base`) | On-premise weights | Implemented | Vietnamese lecture speech-to-text with `[MM:SS]` timestamps |
| **Embedding & Rerank** | `BAAI/bge-m3`, `bge-reranker-v2-m3` | On-premise weights | Implemented | `halfvec(1024)` dense + `JSONB` lexical vectors & cross-encoder reranking |
| **Local LLM Runtime** | Ollama (`Gemma 4 E2B/E4B`) | Host `:11434` | Implemented | Query expansion (`[Q1]`) and grounded cited generation (`[Q5]`) |
| **Database & Vector** | PostgreSQL 16 + `pgvector 0.7+` | `pgvector/pgvector:pg16` | Implemented | Relational metadata (`core`), HNSW vector + GIN lexical/trigram search (`rag`), audit logs |
| **DB Driver** | `psycopg2-binary` | `>=2.9.9` | Implemented | Synchronous PostgreSQL TCP (`:5432`) SQL execution |
| **Containerization** | Docker & Docker Compose | `docker-compose.yml` + `.gpu.yml` | Implemented | Portable CPU/auto deployment and optional NVIDIA 4 GB VRAM GPU overlay |
| **Testing & Linting** | `pytest`, `pytest-asyncio`, `ruff` | Dev extras | Implemented | Unit/integration test suite and Python code linting |
| **Test Client** | Vanilla HTML/JS + Python `http.server` | `TEST/server.py` (`:8088`) | Implemented | Standalone decoupled thin UI for manual API verification |

---

## 8. Synchronous vs. Asynchronous Communication

| Interaction | Mode | Protocol / Mechanism | Details & Why |
|---|---|---|---|
| **Client → FastAPI (Upload Audio)** | **Synchronous** | `HTTP/REST` (`Multipart/form-data`) | Validates extension & `X-API-Key`, writes raw audio + SHA-256 manifest, inserts `QUEUED` rows, immediately returns `202 Accepted` with `{lecture_id, job_id}` so the HTTP request never times out on long audio. |
| **FastAPI → `IngestPipelineCoordinator`** | **Asynchronous** | FastAPI `BackgroundTasks` + `asyncio.Semaphore(1)` | Executes heavy Stage 1 (FFmpeg + VAD + PhoWhisper) and Stage 2 (Chunking + BGE-M3) in the background while serializing GPU access (`LOW_VRAM_MODE=true`) to prevent OOM on 4 GB VRAM hardware. |
| **Client → FastAPI (Job Progress)** | **Synchronous (Polling)** | `HTTP/REST` (`GET /api/v1/jobs/{job_id}`) | Client polls `core.ingest_jobs` for status transitions (`QUEUED` → `PROCESSING_STT` → `STT_COMPLETED` → `CHUNKING` → `EMBEDDING` → `READY`/`FAILED`) and `progress_percentage (0..100)`. |
| **Client → FastAPI (RAG Query)** | **Synchronous** | `HTTP/REST` (`POST /api/v1/rag/query`) | Runs the full 2-Pass Pre-RAG pipeline `[Q1]–[Q6]` in one request-response lifecycle and returns the grounded answer, `[MM:SS]` citations, and latency breakdown. |
| **FastAPI Stores → PostgreSQL (`:5432`)** | **Synchronous** | `TCP / SQL` (`psycopg2-binary`) | Direct SQL queries and stored function invocations (`rag.search_vietnamese_rag_rrf`, `rag.get_expanded_context`) inside `lecturelens-net`. |
| **`CompositeLLMClient` → Host Ollama (`:11434`)** | **Synchronous** | `HTTP/REST` (`httpx`) | Bidirectional request/response over `http://host.docker.internal:11434` for `[Q1]` query expansion and `[Q5]` grounded answer generation. |
| **`LocalVolumeAudioStore` → `/volumes/rag_data`** | **Synchronous** | Local Filesystem Disk I/O | Reads/writes normalized audio, immutable SHA-256 manifests, transcripts, and chunk JSON artifacts. |
| **`scripts/download_models.py` → HuggingFace Hub** | **Offline / Setup-Time** | `HTTPS` (`huggingface-hub`) | One-time model caching into `./models/`; never invoked on the runtime request path. |
