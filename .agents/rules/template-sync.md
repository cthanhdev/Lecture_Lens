---
trigger: always_on
---

# RULE&SKILL Template Sync Rule

At the start of **every new chat session** in a target project, check whether the upstream `RULE&SKILL` template has newer rules or skills before proceeding.

## Scope & Exceptions

- **Skip** this check when working inside the `RULE&SKILL` source repository itself, in an empty scratch directory, or on purely conversational messages unrelated to project work.

## 1. Portable Source Resolution (No Machine Hardcoding)

Never hardcode a machine-specific absolute path inside `.agents/` or project code. Resolve the `RULE&SKILL` source in this order:

1. **Project-local pointer**: `.agents/.source` (single line containing a local directory path or Git repository URL; kept local and ignored by Git).
2. **Environment variable**: `RULE_SKILL_SOURCE` (local directory path or Git repository URL).

- If neither `.agents/.source` nor `RULE_SKILL_SOURCE` is set (or the configured path/URL is unreachable), briefly inform the user and offer to save the `RULE&SKILL` path/URL to `.agents/.source` (or read `RULE_SKILL_SOURCE`), then continue without blocking the session.

## 2. Check for Updates at Session Start

- Compare the project's `.agents/rules/`, `.agents/skills.json`, `.agents/vendor/`, and `AGENTS.md` against the resolved `RULE&SKILL` source (using Git commit/status if the source is a Git repo, or file timestamps/hashes if it is a local directory; optionally track the last synced state in `.agents/.sync-state.json`).
- **If up to date**: Note briefly in the startup report (`Template sync: up to date`) and proceed.
- **If updates are available**:
  1. List the exact new, modified, or removed rule/skill files compared to the project copy.
  2. **Ask the user for confirmation** before overwriting `.agents/` or `AGENTS.md` (to protect any project-specific customizations).
  3. On confirmation, sync the updated files from `RULE&SKILL` into the project (preserving `.agents/.source`, `.ua/`, `memory/`, and `docs/`), update `.agents/.sync-state.json`, and report the exact synced files per `.agents/rules/change-reporting.md`.
