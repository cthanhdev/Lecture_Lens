---
trigger: always_on
---

# Session Bootstrap Rule (Knowledge Graph & Primary Workflow Routing)

At the start of **every new chat session**, run all three phases below **before** reading arbitrary source files, planning, or editing code.

## Scope & Exceptions

- **Skip heavy indexing/interviews** only when the user's message is purely conversational (greetings, general Q&A unrelated to the codebase) or when the directory is empty / contains no source code. In those cases, briefly confirm this bootstrap rule is active and respond directly.

## Phase 1 — Codebase Knowledge Graph First (`Graphify` Primary -> `Understand-Anything` Fallback)

1. **If a graph already exists**:
   - **`graphify-out/graph.json` exists**: Query it first via `graphify query "<question>"`, `graphify path "<A>" "<B>"`, `graphify explain "<concept>"`, or `graphify section "<heading>"` (and navigate `graphify-out/wiki/index.md` if present). See `.agents/vendor/graphify-skills/graphify/SKILL.md`. After modifying code files, run `graphify update .` (AST-only, zero LLM cost).
   - **`$UA_DIR/knowledge-graph.json` exists** (`$UA_DIR` = `.understand-anything` if present else `.ua`; `PLUGIN_ROOT` = `.agents/vendor/understand-anything-plugin`): Follow `.agents/vendor/understand-anything-plugin/skills/understand-chat/SKILL.md` — check freshness against `git rev-parse HEAD` and working-tree diff, read `project` metadata and `layers`, and search relevant nodes/edges. If stale, report it and run an incremental update via `.agents/vendor/understand-anything-plugin/skills/understand/SKILL.md` (confirm first if many files changed).
2. **If neither graph exists** (and the workspace contains source code):
   - **Primary — `Graphify`**: If the `graphify` CLI is available on the machine, prefer building `graphify-out/graph.json` first (free local tree-sitter AST extraction for code, fast incremental updates, and directly supports `refactor-tree` god-node analysis).
   - **Fallback — `Understand-Anything`**: If `graphify` CLI is unavailable, or the user explicitly requests an interactive localized dashboard, run `.agents/vendor/understand-anything-plugin/skills/understand/SKILL.md` (pass `--language vi` when conversing in Vietnamese; on large repos, warn about token cost and confirm before full indexing).

## Phase 2 — Workflow & Skill Routing (`Matt Pocock` Primary + Targeted Add-Ons)

Use **Matt Pocock Skills** as the primary engineering workflow backbone (avoid mixing duplicate planning/TDD/debugging flows from other packs). Use **Superpowers**, **Ponytail**, **UI UX Pro Max**, and **`refactor-tree`** strictly for their specialized roles below.

1. **Repo Context Check**: Check for `GLOSSARY.md`, `docs/agents/domain.md`, and `docs/agents/issue-tracker.md`.
   - **If present**: Read `GLOSSARY.md` and `docs/agents/domain.md` (plus `docs/agents/issue-tracker.md` for spec/ticket tasks) to use the project's shared domain vocabulary.
   - **If missing** (in a real project): Notify the user and offer to run `.agents/vendor/mattpocock-skills/engineering/setup-matt-pocock-skills/SKILL.md` once to initialize repo configuration.
2. **Skill Routing**: Consult `.agents/vendor/mattpocock-skills/engineering/ask-matt/SKILL.md`, pick the matching flow below, and **read each selected skill's `SKILL.md` in full** before acting (user-invoked skills marked `disable-model-invocation: true` must be read directly from `.agents/vendor/`):
   - **New feature / design / unclear scope**: `.agents/vendor/mattpocock-skills/engineering/grill-with-docs/SKILL.md` -> `to-spec` -> `to-tickets` -> `implement` / `implement-spec` (optionally add `.agents/vendor/superpowers/skills/subagent-driven-development/SKILL.md`, `dispatching-parallel-agents/SKILL.md`, or `using-git-worktrees/SKILL.md` for parallel/isolated execution).
   - **Bug / regression / performance issue**: `.agents/vendor/mattpocock-skills/engineering/diagnosing-bugs/SKILL.md`.
   - **Concrete coding / behavior change**: `.agents/vendor/mattpocock-skills/engineering/tdd/SKILL.md` + `codebase-design/SKILL.md` + `code-review/SKILL.md` + `.agents/vendor/ponytail/skills/ponytail-review/SKILL.md` + `.agents/vendor/superpowers/skills/verification-before-completion/SKILL.md`.
   - **UX / UI design & frontend**: `.agents/vendor/ui-ux-pro-max/skills/ui-ux-pro-max/SKILL.md` (+ `design-system`, `design`, `ui-styling`), documented in `docs/design/UX.md` & `docs/design/DESIGN.md` per `.agents/rules/ux-ui-design-spec.md`.
   - **Refactoring / architecture health**: `.agents/skills/refactor-tree/SKILL.md` (when refactoring, standardizing, or moving >= 3 files), `.agents/vendor/mattpocock-skills/engineering/improve-codebase-architecture/SKILL.md` + `codebase-design/SKILL.md` + `.agents/vendor/ponytail/skills/ponytail-audit/SKILL.md` + `ponytail-debt/SKILL.md`.
   - **Large multi-session foggy initiative**: `.agents/vendor/mattpocock-skills/engineering/wayfinder/SKILL.md`.
   - **Incoming bug reports / raw issues**: `.agents/vendor/mattpocock-skills/engineering/triage/SKILL.md`.
   - **Deep research / skill authoring**: `.agents/vendor/mattpocock-skills/engineering/research/SKILL.md` / `.agents/vendor/superpowers/skills/writing-skills/SKILL.md`.
   - **PR / session wrap-up**: `.agents/vendor/mattpocock-skills/engineering/pr/SKILL.md`, `retro/SKILL.md`, `.agents/vendor/mattpocock-skills/productivity/handoff/SKILL.md` (always respecting `.agents/rules/git-safety.md`).

## Phase 3 — Concise Startup Report

Before starting task execution, report in 2 short bullets:
1. **Knowledge Graph (`Graphify` / `Understand-Anything`)**: Active graph engine & status (`fresh` / `stale` / `missing`).
2. **Workflow & Skills**: Repo setup status (`configured` / `missing`) and the selected primary skill/flow for this request.
