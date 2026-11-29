<div align="center">

# 🦉 LectureLens Core Backend

### Privacy-First Vietnamese Lecture ASR & 2-Stage Neural RAG Engine
**Standalone Python FastAPI Core Backend — 100% On-Premise Audio Ingest, PhoWhisper ASR, BGE-M3 Hybrid Retrieval & Gemma 4 Grounded Generation.**

<br/>

[![Python 3.11+](https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![PostgreSQL 16 + pgvector](https://img.shields.io/badge/PostgreSQL%2016-pgvector%200.7%2B-4169E1?style=for-the-badge&logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![PhoWhisper](https://img.shields.io/badge/ASR-PhoWhisper-FF6F00?style=for-the-badge)](https://huggingface.co/vinai/phowhisper-medium)
[![BGE-M3](https://img.shields.io/badge/Embeddings-BGE--M3%20%2B%20Reranker-6C63FF?style=for-the-badge)](https://huggingface.co/BAAI/bge-m3)
[![Gemma 4](https://img.shields.io/badge/LLM-Gemma%204%20E2B%2FE4B-111111?style=for-the-badge)](https://ollama.ai/)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache%202.0-blue?style=for-the-badge)](./LICENSE)

<br/>

[Overview](#-overview) • [Architecture](#-architecture) • [API Endpoints](#-public-api-v1) • [Quickstart](#-quickstart) • [Thin Test UI](#-thin-test-client-test) • [Repository Structure](#-repository-structure)

</div>

---

## 📖 Overview

**LectureLens Core Backend** (`src/lecturelens/`) is a self-contained, privacy-first Python backend that converts Vietnamese university lecture audio into timestamped transcripts, dual-vector semantic chunks, and grounded Q&A answers with `[MM:SS]` citations—running **100% locally** with zero cloud leakage ([ADR 0001](./docs/adr/0001-privacy-first-local-ai-architecture.md), [ADR 0005](./docs/adr/0005-standalone-python-core-backend.md)).

### Key Capabilities
- **Stage 1 — Vietnamese ASR (`PhoWhisper`):** FFmpeg 16 kHz mono normalization, energy VAD, and `PhoWhisper-medium` / `PhoWhisper-base` transcription with `[MM:SS]` timestamps ([ADR 0002](./docs/adr/0002-audio-ingest-storage-and-transcript.md)).
- **Stage 2 — Recursive Chunking & Dual Embedding (`BGE-M3`):** Doubly-linked 512-token chunks (`64` overlap) with L2-normalized `halfvec(1024)` dense vectors and `JSONB` lexical weights ([ADR 0004](./docs/adr/0004-recursive-chunking-and-bge-m3-halfvec-indexing.md)).
- **2-Pass Pre-RAG & Grounded Generation (`Gemma 4`):** Query expansion (`[Q1]`), 3-Stream Hybrid RRF (`Dense + TSVector + pg_trgm`) (`[Q2]`), 3-way context expansion (`[Q3]`), Cross-Encoder `bge-reranker-v2-m3` (`[Q4]`), and grounded `Gemma 4` generation (`[Q5+]`).
- **Standalone Persistence & Recovery:** PostgreSQL `core` (`lectures`, `ingest_jobs`) + `rag` (`lecture_chunks`, `query_telemetry`) schemas with automatic in-memory fallback for tests and startup crash recovery for interrupted jobs.
- **4 GB VRAM Friendly:** `GLOBAL_GPU_SEMAPHORE = asyncio.Semaphore(1)` and `LOW_VRAM_MODE=true` sequentially offload models so the full pipeline runs on a 4 GB VRAM GPU or CPU (`DEVICE=auto`).

---

## 🏗️ Architecture

```mermaid
flowchart LR
    Client["Client / Swagger / TEST Thin UI"] --> API["FastAPI Public API (/api/v1/*)"]
    API --> Auth["Optional X-API-Key Guard"]
    API --> Pipe1["Stage 1: FFmpeg + VAD + PhoWhisper ASR"]
    Pipe1 --> Pipe2["Stage 2: RecursiveTokenChunker + BGE-M3"]
    Pipe2 --> DB[("PostgreSQL 16 + pgvector\n(core + rag schemas)")]
    Pipe2 --> Vol["Local Volume Store\n(audio, transcripts, chunks)"]
    API --> RAG["2-Pass Pre-RAG\nGemma 4 Prep -> 3-Stream RRF -> Reranker -> Gemma 4"]
    RAG --> DB
```

---

## 🔌 Public API (`/api/v1`)

Interactive Swagger UI is available at `/docs` and OpenAPI JSON at `/openapi.json`.
When `API_KEY` is set in `.env`, all `/api/v1/*` endpoints except `GET /api/v1/health` require the `X-API-Key` header. See [`docs/API-REFERENCE.md`](./docs/API-REFERENCE.md) for full schemas.

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/v1/health` | Public health, runtime device, VRAM, models, and pgvector status |
| `POST` | `/api/v1/lectures` | Multipart audio upload → `202 Accepted` (`{lecture_id, job_id, status}`) |
| `GET` | `/api/v1/lectures` | List lectures with pagination & optional status filter |
| `GET` | `/api/v1/lectures/{lecture_id}` | Get lecture metadata & latest status |
| `DELETE` | `/api/v1/lectures/{lecture_id}` | Cascade delete chunks, disk artifacts, and lecture/job rows |
| `GET` | `/api/v1/lectures/{lecture_id}/transcript` | Get timestamped transcript JSON |
| `GET` | `/api/v1/lectures/{lecture_id}/chunks` | Get chunked segments and metadata |
| `GET` | `/api/v1/lectures/{lecture_id}/audio` | Stream original/normalized audio file |
| `POST` | `/api/v1/lectures/{lecture_id}/reprocess` | Re-run full pipeline (`stage=all`) or Stage 2 (`stage=stage2`) |
| `GET` | `/api/v1/jobs/{job_id}` | Poll async ingest job status & progress (`0..100`) |
| `GET` | `/api/v1/jobs/{job_id}/manifest` | Get immutable SHA-256 audio manifest |
| `POST` | `/api/v1/search/hybrid` | 3-Stream Hybrid RRF search (`Dense + TSVector + pg_trgm`) |
| `GET` | `/api/v1/chunks/{chunk_id}/context` | Fetch `PREVIOUS + CURRENT + NEXT` 3-way context |
| `GET` | `/api/v1/rag/presets` | List available RAG prompt profiles |
| `POST` | `/api/v1/rag/retrieve` | Retrieve & rerank chunks without LLM generation |
| `POST` | `/api/v1/llm/generate` | Standalone grounded LLM generation |
| `POST` | `/api/v1/rag/query` | Full 2-Pass Pre-RAG `[Q1]–[Q6+]` query with telemetry |
| `GET` | `/api/v1/rag/telemetry` | Recent RAG query audit & latency logs |

---

## 🚀 Quickstart

### 1. Local Python (`.venv`)

```bash
cp .env.example .env
python -m venv .venv
# Windows: .venv\Scripts\activate  |  Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"

# Optional: download local AI weights into ./models/
python scripts/download_models.py

# Run API server
uvicorn lecturelens.main:app --host 127.0.0.1 --port 8000
```

Run the test suite:

```bash
pytest -q
```

### 2. Docker Compose (Portable CPU / Auto Device)

```bash
docker compose up -d --build
```

### 3. Docker Compose with NVIDIA GPU Overlay (4 GB VRAM Tuned)

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
```

Verify database schema & pgvector extensions:

```bash
python scripts/verify_rag_db.py
```

---

## 🧪 Thin Test Client (`TEST/`)

`TEST/` contains a standalone static HTML studio (`<60` lines in `TEST/server.py`, zero imports from `lecturelens`) that talks directly to Core BE over `/api/v1/*`:

```bash
python TEST/server.py
# Open http://127.0.0.1:8088 (configure API_BASE & optional X-API-Key in header)
```

---

## 📁 Repository Structure

```text
├── src/lecturelens/        # Core Python package (config, dependencies, api/, core/, pipelines/, stores/)
├── tests/                  # Pytest unit & integration suites + audio fixture
├── db/                     # PostgreSQL 16 + pgvector core & rag schemas
├── scripts/                # Model downloaders & DB verification utilities
├── TEST/                   # Decoupled static HTML verification studio (port 8088)
├── docs/                   # API reference & Architecture Decision Records (ADRs)
├── pyproject.toml          # PEP 621 package & pytest/ruff configuration
├── Dockerfile              # Multi-stage-ready slim Python 3.11 image
├── docker-compose.yml      # Portable default stack (db + api, DEVICE=auto)
└── docker-compose.gpu.yml  # NVIDIA GPU + 4 GB VRAM resource overlay
```

---

## 📜 Architecture Decision Records (ADRs)

- [ADR 0001 — Privacy-First Local AI Architecture](./docs/adr/0001-privacy-first-local-ai-architecture.md)
- [ADR 0002 — Audio Ingest, Storage & Transcript Schema](./docs/adr/0002-audio-ingest-storage-and-transcript.md)
- [ADR 0003 — Native Mobile Architecture (Expo SDK 58)](./docs/adr/0003-native-mobile-architecture-expo-sdk58.md) *(Superseded by ADR 0005)*
- [ADR 0004 — Recursive Chunking & BGE-M3 Halfvec Indexing](./docs/adr/0004-recursive-chunking-and-bge-m3-halfvec-indexing.md)
- [ADR 0005 — Standalone Python Core Backend](./docs/adr/0005-standalone-python-core-backend.md)

---

## 📄 License

Licensed under the [Apache License 2.0](./LICENSE).
