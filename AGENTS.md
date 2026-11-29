# 🤖 LectureLens Agent Constitution & Engineering Guidelines

Tài liệu này là **Hiến Chương Kỹ Thuật (Constitution)** bắt buộc dành cho tất cả các AI Agents (Antigravity, Claude, Copilot, Cursor,...) khi tham gia đọc, thiết kế, tái cấu trúc hoặc sinh mã nguồn trong kho lưu trữ **LectureLens Core Backend**.

---

## 0. 📌 Session Bootstrap & Global Agent Rules (`RULE&SKILL`)

At the start of **every new chat session**, read and strictly enforce `.agents/rules/session-bootstrap.md` before exploring arbitrary files, planning, or editing code.

- **Startup rule**: `.agents/rules/session-bootstrap.md` (Graphify primary -> Understand-Anything fallback; Matt Pocock primary workflow + targeted Superpowers/Ponytail/UI-UX/`refactor-tree` add-ons).
- **Coding rule**: `.agents/rules/portable-code.md` (write portable cross-machine code by default; tune to user-provided machine specs only when explicitly requested for performance).
- **Clarification rule**: `.agents/rules/clarify-before-implement.md` (ask clarifying questions whenever a prompt is shallow or ambiguous before planning details or implementing).
- **Memory & Gitignore rule**: `.agents/rules/project-memory-and-gitignore.md` (create/maintain local `memory/` and ignore `memory/`, `docs/design/` on team repos, `graphify-out/`, `refactor-tree/`, and local-only Agent files in `.gitignore`).
- **UX/UI Design Spec rule**: `.agents/rules/ux-ui-design-spec.md` (for UX/UI work, document agreed decisions in `docs/design/UX.md` and `docs/design/DESIGN.md` first, implement strictly to spec, keep synced, and stay local via `.gitignore`).
- **Git safety rule**: `.agents/rules/git-safety.md` (strictly forbidden to `git commit`, `git push`, or mutate Git history/remotes without explicit user permission; overrides any skill).
- **Change reporting rule**: `.agents/rules/change-reporting.md` (report every change concretely — exact files, before/after delta, reason, impact, verification — and keep memory/specs updated clearly without vagueness).
- **Template sync rule**: `.agents/rules/template-sync.md` (at session start, check `RULE&SKILL` via `.agents/.source` or `RULE_SKILL_SOURCE` for updates, list deltas, and ask before syncing).
- **Minimal-code rule**: `.agents/rules/ponytail.md` (Ponytail discipline: write the smallest complete change, reuse existing code, never cut validation/security/accessibility; clarify first on vague prompts).
- **Registered skills**: `.agents/skills.json` (points to `understand-anything-plugin`, `mattpocock-skills`, `ponytail`, `ui-ux-pro-max`, `graphify-skills`, and `superpowers`, plus `.agents/skills/refactor-tree`).

---

## 1. ⚡ Tech Stack Thực Tế Của Dự Án (Actual Tech Stack)

> [!IMPORTANT]
> **🐍 BẢN CHẤT DỰ ÁN: STANDALONE PYTHON FASTAPI CORE BACKEND (`src/lecturelens/`)**
> - **ADR 0005** hợp nhất dự án thành Pure Python Core Backend, loại bỏ hoàn toàn FE cũ (`mobile/`, `legacy/`) và Spring Boot Gateway.
> - **Privacy-First (ADR 0001)**: 100% On-Premise AI (FFmpeg + PhoWhisper + BGE-M3 + BGE-Reranker-v2-m3 + Gemma 4), không gửi dữ liệu ra đám mây bên thứ ba.

- **Package & Tooling**: `pyproject.toml` (PEP 621, `lecturelens-core`, Python `>=3.11`, `pytest`, `ruff`).
- **Public REST API (`src/lecturelens/api/`)**: FastAPI `/api/v1/*` (`health`, `lectures`, `jobs`, `rag`), CORS middleware, Swagger `/docs`, optional `X-API-Key` (`API_KEY=""` tắt ở local dev).
- **Persistence (`src/lecturelens/stores/` & `db/`)**:
  - PostgreSQL 16 + `pgvector` 0.7+ với hai schema: `core` (`lectures`, `ingest_jobs`) và `rag` (`lecture_chunks`, `query_telemetry`).
  - Mọi store (`AudioStore`, `LectureStore`, `JobStore`, `ChunkStore`, `TelemetryStore`) đều có `InMemory` fallback cho test và `Postgres` / `Composite` adapter cho runtime.
  - **Startup Crash Recovery**: `main.py` lifespan gọi `job_store.mark_interrupted_jobs_failed()`.
- **Core AI Engines (`src/lecturelens/core/`)**:
  - `preprocessing.py` (FFmpeg 16kHz mono), `vad_chunker.py`, `asr.py` (`PhoWhisperEngine` — kiểm tra file tồn tại trước `_ensure_loaded()`), `text_chunker.py` (`[I5]` `RecursiveTokenChunker` 512/64), `embedder.py` (`[I6]` `BgeM3Embedder` dense `halfvec(1024)` + `lexical_weights`), `reranker.py` (`BgeRerankerV2M3`), `llm_client.py` (`OllamaGemmaClient` / `TransformersGemmaClient`), `prompt_builder.py`.
- **Pipelines (`src/lecturelens/pipelines/`)**:
  - `ingest_pipeline.py` (Stage 1 ASR + Stage 2 Chunking/Embedding, `GLOBAL_GPU_SEMAPHORE = asyncio.Semaphore(1)`, `LOW_VRAM_MODE` sequential unloading, `run_stage2()` reprocess).
  - `rag_pipeline.py` (2-Pass Pre-RAG `[Q1]`–`[Q6+]`).
- **Thin Test UI (`TEST/`)**: `TEST/server.py` (<60 dòng, cổng `8088`, không import `lecturelens`) phục vụ `TEST/templates/index.html` gọi trực tiếp `/api/v1/*`.
- **Docker**: `Dockerfile`, `docker-compose.yml` (portable default `DEVICE=auto`), `docker-compose.gpu.yml` (NVIDIA GPU + 4 GB VRAM overlay).

---

## 2. 🛡️ Ràng Buộc Kỹ Thuật Bắt Buộc (Non-Negotiable Invariants)

1. **Zero Cloud AI Leakage (ADR 0001)**: Tuyệt đối không tích hợp OpenAI, Anthropic, Google Cloud STT hay bất kỳ dịch vụ cloud bên thứ ba nào.
2. **Portable by Default**: `DEVICE=auto` phải kiểm tra `torch.cuda.is_available()` thực tế; không hardcode đường dẫn máy cá nhân hoặc secret trong code/Dockerfile.
3. **Verification Gate**: Trước khi báo cáo hoàn thành bất kỳ thay đổi code nào, chạy `.venv\Scripts\pytest.exe -q` và đảm bảo `0 failed`.
4. **Git Safety**: Tuyệt đối không tự chạy `git add`, `git commit`, hoặc `git push` khi chưa có sự đồng ý rõ ràng từ người dùng.
