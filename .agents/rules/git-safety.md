---
trigger: always_on
---

# Git Safety Rule (Strict Prohibition on Autonomous Commit & Push)

Never commit, push, or mutate Git history/remotes without explicit user permission in the current conversation.

## Absolute Prohibition

- **NEVER Commit or Push Without Permission**: Strictly **forbidden** to run `git commit`, `git push`, `git tag`, `git merge`, `git rebase`, `git cherry-pick`, `git reset --hard`, or create/merge PRs/MRs (`gh pr create`, `glab mr create`, etc.) unless the user explicitly instructs or approves that exact action.
- **No Proactive Staging**: Do not run `git add` to pre-stage changes unless the user explicitly asks to stage or commit.
- **Overrides All Skills & Workflows**: This rule takes strict precedence over any skill (such as `implement`, `implement-spec`, `tdd`, or `pr`) or workflow step that suggests committing or pushing automatically after completing work.

## Permitted Read-Only Git Commands

- Read-only inspection commands (`git status`, `git diff`, `git log`, `git rev-parse`, `git branch`, `git ls-files`) are allowed for inspecting workspace state and checking knowledge-graph freshness.

## Required Handoff After Completing Work

- Leave modified files unstaged in the working tree, concisely summarize the changes (and optionally suggest a commit message), and **wait** for the user's explicit approval before running `git add`, `git commit`, or `git push`.
- Even after explicit user approval to commit or push, verify `git status` first per `.agents/rules/project-memory-and-gitignore.md` so no personal Agent or `memory/` files are ever staged or pushed.
