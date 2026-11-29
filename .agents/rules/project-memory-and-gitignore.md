---
trigger: always_on
---

# Project Memory & Local-Only Gitignore Rule

Maintain a local `memory/` directory to record project architecture and completed work across sessions, and keep `memory/` plus all personal Agent files strictly local (never committed or pushed).

## Scope

- Applies whenever creating a new project or starting a session in an existing project.
- Skip creating `memory/` or `.gitignore` in empty non-project scratch directories, purely conversational chats, or dedicated agent-template repositories where `.agents/` itself is the project source.

## 1. Local `memory/` Directory Setup & Usage

- **Check & Initialize**: At project creation or session start, check whether `memory/` exists at the project root. If missing, create `memory/` with these concise starter files:
  - `memory/architecture.md` — Project overview, tech stack, module/folder map, data flow, and implemented architecture.
  - `memory/progress.md` — Log of completed work, implemented features, major fixes, and current status / next steps.
  - `memory/notes.md` — Key decisions, edge cases, gotchas, and lessons learned (never store secrets, tokens, or credentials).
- **Read at Session Start**: When `memory/` exists, read its files early in the session to understand the project's architecture and prior work before making changes.
- **Update After Meaningful Work**: After implementing a feature, changing architecture, fixing a significant bug, or finalizing a major decision, concisely update `memory/architecture.md`, `memory/progress.md`, and/or `memory/notes.md` so the next session stays in sync.

## 2. Local-Only `.gitignore` Enforcement

- **Ensure `.gitignore` Entries**: At project creation or first check in a project, inspect the project root `.gitignore` (create it if missing) and ensure these local-only entries are ignored:

```gitignore
# Local AI agent config, project memory & docs (personal machine only — do not push)
memory/
docs/
doc/
.agents/
.agent/
AGENTS.md
GEMINI.md
CLAUDE.md
.ua/
.understand-anything/
graphify-out/
refactor-tree/
.scratch/
```

- **Never Commit or Push**: Never stage, commit, or push `memory/`, `docs/`, `doc/`, `.agents/`, `.agent/`, `AGENTS.md`, `GEMINI.md`, `CLAUDE.md`, `.ua/`, `.understand-anything/`, `graphify-out/`, `refactor-tree/`, or `.scratch/`. Before any `git add`, `git commit`, or `git push`, verify with `git status` that none of them are tracked or staged.
- **Safety Check on Existing Team Repos**:
  - If a file such as `AGENTS.md` or `CLAUDE.md` is already tracked in Git by a team, inform the user instead of silently untracking or deleting team-shared files.
  - If `docs/` already contains team-tracked files in Git (`git ls-files docs/` is non-empty), do **not** add bare `docs/` to `.gitignore`; ignore only local agent/design subfolders (`docs/design/` and `docs/agents/`) and inform the user.
