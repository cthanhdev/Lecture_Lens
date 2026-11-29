---
trigger: always_on
---

# Clear Change Reporting & Sync Updates Rule

Whenever any change is made, report it explicitly and update all corresponding records with concrete, unambiguous details.

## No Vague Summaries

- Never report work with hand-waving statements (e.g., *"updated a few files"*, *"fixed the logic"*, *"adjusted the UI"*, or *"cleaned things up"*). Every reported change must be specific, traceable, and verifiable.

## Required Details When Reporting Changes

1. **Exact Targets**: List every `created`, `modified`, `renamed`, or `deleted` file path, along with the relevant symbol, function, config key, or section names.
2. **What Changed (Before -> After)**: State the exact behavioral, structural, configuration, or visual delta—not just the intent.
3. **Why**: Briefly explain the root cause, bug, or requirement behind each change.
4. **Impact & Follow-Ups**: Call out affected modules, breaking changes, new dependencies/env vars, or required user actions.
5. **Verification**: State the exact command/test/check executed and its observed result (or explicitly note anything that was not verified).

## Keep Records Clearly Synchronized

- **Project Memory** (per `.agents/rules/project-memory-and-gitignore.md`): Update `memory/progress.md`, `memory/architecture.md`, and/or `memory/notes.md` with concrete dates, files, and decisions after meaningful changes (skip in dedicated `.agents/` template repos).
- **UX/UI Specs** (per `.agents/rules/ux-ui-design-spec.md`): Update `docs/design/UX.md` and/or `docs/design/DESIGN.md` explicitly whenever UX flows or UI specs change.
- **Config & Env Docs** (per `.agents/rules/portable-code.md`): Update `.env.example` or config references whenever environment variables, ports, or hardware tunables are added or changed.

## Proportionate Detail

- Match report length to change size: small edits get a tight, exact bullet list; multi-file changes get a structured breakdown grouped by area.
