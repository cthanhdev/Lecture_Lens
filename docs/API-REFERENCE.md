# 🔌 LectureLens Core Backend — Public REST API Reference (`/api/v1`)

Base URL (local default): `http://127.0.0.1:8000`
Interactive OpenAPI Docs: `GET /docs` | OpenAPI Schema: `GET /openapi.json`

---

## 🔐 Authentication (`X-API-Key`)

Authentication is **optional**:
- When `API_KEY` is empty (`""`, default for local development), all endpoints are open.
- When `API_KEY` is configured in `.env`, every `/api/v1/*` endpoint **except** `GET /api/v1/health` requires the `X-API-Key` header (constant-time verified via `secrets.compare_digest`). Missing or invalid keys return `401 Unauthorized`.

---

## 1. System & Health

### `GET /api/v1/health`
Public healthcheck endpoint (used by Docker `HEALTHCHECK` and client diagnostics; never requires `X-API-Key`).

**Response (`200 OK`)**
```json
{
  "status": "ok",
  "version": "2.0.0",
  "resolved_device": "cuda",
  "cuda_available": true,
  "pgvector_connected": true,
  "llm_engine_mode": "auto",
  "models": {
    "phowhisper_medium": true,
    "bge_m3": true,
    "bge_reranker": true,
    "gemma4": true
  }
}
```

---

## 2. Lectures & Ingest Pipeline

### `POST /api/v1/lectures`
Upload an audio file (`mp3`, `wav`, `m4a`, `aac`, `flac`) and enqueue the async Stage 1 (ASR) + Stage 2 (Chunking & BGE-M3) pipeline.

- **Content-Type:** `multipart/form-data`
- **Fields:** `file` (required), `title` (optional string), `language` (optional, default `"vi"`)

**Response (`202 Accepted`)**
```json
{
  "lecture_id": "550e8400-e29b-41d4-a716-446655440000",
  "job_id": "7b1d2e3f-1111-4444-8888-999900001111",
  "status": "QUEUED"
}
```

**Errors:** `400 Bad Request` (unsupported extension), `413 Payload Too Large` (exceeds `MAX_UPLOAD_MB`).

### `GET /api/v1/lectures`
List lectures ordered by `created_at DESC`.
- **Query Params:** `limit` (default `50`), `offset` (default `0`), `status` (optional status filter).

### `GET /api/v1/lectures/{lecture_id}`
Retrieve a single lecture's metadata, duration, chunk count, and `latest_job_id`. Returns `404 Not Found` if missing.

### `DELETE /api/v1/lectures/{lecture_id}`
Cascade delete:
1. `chunk_store.delete_lecture_chunks(lecture_id)`
2. `audio_store.delete_lecture_artifacts(job_ids)` (removes `incoming/`, `audio/`, `transcripts/`, `chunks/`)
3. `lecture_store.delete(lecture_id)` (`ON DELETE CASCADE` removes `core.ingest_jobs` rows)

**Response (`200 OK`)**
```json
{
  "deleted": true,
  "lecture_id": "550e8400-e29b-41d4-a716-446655440000",
  "deleted_chunks": 18,
  "deleted_jobs": 1
}
```

### `GET /api/v1/lectures/{lecture_id}/transcript`
Returns the immutable `transcript.json` produced by Stage 1 (`segments` with `start_time_seconds`, `end_time_seconds`, `timestamp_label`, `text`).

### `GET /api/v1/lectures/{lecture_id}/chunks`
Returns the Stage 2 `chunks.json` payload containing `chunk_index`, `start_timestamp_display`, `end_timestamp_display`, `content`, and `lexical_weights`.

### `GET /api/v1/lectures/{lecture_id}/audio`
Streams the stored audio file (`audio/wav` or original uploaded extension) for playback.

### `POST /api/v1/lectures/{lecture_id}/reprocess`
Re-run processing for an existing lecture.
- **Query / Body:** `stage` (`"all"` | `"stage2"`, default `"all"`).
- Returns `202 Accepted` with a new `{lecture_id, job_id, status: "QUEUED"}`.
- Returns `404 Not Found` if the required `transcript.json` (for `stage2`) or source audio (for `all`) is missing.

---

## 3. Ingest Jobs

### `GET /api/v1/jobs/{job_id}`
Poll job status (`QUEUED`, `PROCESSING_STT`, `STT_COMPLETED`, `CHUNKING`, `EMBEDDING`, `READY`, `FAILED`) and `progress_percentage` (`0..100`).

### `GET /api/v1/jobs/{job_id}/manifest`
Returns the immutable SHA-256 `manifest.json` created during audio registration.

---

## 4. Hybrid Search & 2-Pass Pre-RAG

### `POST /api/v1/search/hybrid`
3-Stream Hybrid RRF search (`Dense halfvec(1024)` + `TSVector` + `pg_trgm` fuzzy).
- **Body:** `{"lecture_id": "<uuid>", "query": "...", "top_k": 5, "mode": "real"}`

### `GET /api/v1/chunks/{chunk_id}/context`
Returns `PREVIOUS`, `CURRENT`, and `NEXT` chunks around `chunk_id`.

### `GET /api/v1/rag/presets`
Returns available prompt profiles (`qa_refine`, `cornell_notes`, `flashcards`, etc.) and `default_query_system_prompt`.

### `POST /api/v1/rag/retrieve`
Executes `[Q1]`–`[Q4]` (Query Prep, BGE-M3 Encode, 3-Stream RRF, 3-Way Context Expansion, Cross-Encoder Reranking) without LLM generation.

### `POST /api/v1/llm/generate`
Executes standalone grounded LLM generation using the configured `Ollama` / `Transformers` / `Mock` engine.

### `POST /api/v1/rag/query`
Executes the full 2-Pass Pre-RAG pipeline (`[Q1]`–`[Q6+]`), persists an audit row to `rag.query_telemetry`, and returns `{answer, prepared_query, citations, stage_outputs, telemetry}`.

### `GET /api/v1/rag/telemetry`
Returns recent query audit logs (`query_text`, `latency_retrieval_ms`, `latency_rerank_ms`, `latency_llm_ms`).
- **Query Params:** `lecture_id` (optional UUID), `limit` (default `20`).
