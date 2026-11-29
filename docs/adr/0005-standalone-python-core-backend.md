# ADR 0005: Standalone Python Core Backend (`src/lecturelens/`)

## Status
Accepted (Supersedes [ADR 0003](./0003-native-mobile-architecture-expo-sdk58.md))

## Context
LectureLens previously operated as a multi-service monorepo containing a discontinued React Native / Expo mobile client (`mobile/`), an archived Vite web client (`legacy/`), a planned Spring Boot API Gateway, and an internal FastAPI AI service (`backend/ai_service/`). Maintaining dead frontend assets and an unused gateway proxy created repository bloat (650+ tracked files, skewed language metrics) and required internal-only secrets (`INTERNAL_API_SECRET_KEY`) and callback URLs (`SPRING_BASE_URL`) that prevented the AI backend from running standalone.

## Decision
1. **Consolidate into a Standalone Python Core Backend (`src/lecturelens/`)** packaged with `pyproject.toml` (`lecturelens-core`, Python 3.11+) and tested from root `tests/`.
2. **Expose a Unified Public REST API (`/api/v1/*`)** directly from FastAPI with OpenAPI/Swagger (`/docs`), CORS middleware, and optional `X-API-Key` header authentication (`API_KEY=""` disables auth in local development).
3. **Own Domain Persistence Directly in PostgreSQL (`core` + `rag` schemas)**:
   - Add `core.lectures` and `core.ingest_jobs` (`db/init/00_core_lectures_jobs.sql` and `db/rag_schema_complete.sql`).
   - Replace `SpringJobReporter` callbacks with `JobStore` and `LectureStore` (with `InMemory` fallback for unit tests).
   - Run `mark_interrupted_jobs_failed()` during FastAPI `lifespan` startup for crash recovery.
4. **Decouple `TEST/` into a Thin Static Client** (`TEST/server.py` <60 lines on port `8088`, zero imports from `lecturelens`) calling `/api/v1/*` over HTTP/CORS.
5. **Portable Docker + GPU Overlay**: Default `docker-compose.yml` runs `db` (`pgvector:pg16`) + `api` with `DEVICE=auto`; `docker-compose.gpu.yml` adds NVIDIA GPU reservation and 4 GB VRAM tuning.
6. **Remove Discontinued Frontend & Legacy Directories** (`mobile/`, `legacy/`, `package.json`, `backend/`, and UI design assets).

## Consequences
- **Positive:** Single-command local or Docker startup, ~75 clean tracked files, accurate Python/PLpgSQL repository footprint, zero dependency on Java/Node runtimes, and full API self-documentation at `/docs`.
- **Negative:** End-user mobile/web UI is out of scope for this repository; external clients consume `/api/v1/*` directly.
