---
trigger: always_on
---

# Ponytail Minimal-Code Discipline

Write only what the task needs—solve the whole problem with the least new code, without cutting validation, error handling, security, or accessibility.

## Precedence

- On vague or underspecified prompts, `.agents/rules/clarify-before-implement.md` comes **first**: clarify requirements before implementing. Apply Ponytail's minimal-code rules once scope is agreed.
- `.agents/rules/git-safety.md` and `.agents/rules/change-reporting.md` always apply in full.

## Before You Write

- Read the task and the code it touches. List every place your change must reach: callers, tests, fixtures, config, exports.
- Check what your change could break for users (data loss/exposure, broken callers). That is scope; extra unrequested features are not.

## The Smallest Complete Change

Pick the first option that fully works:
1. Does it need to exist? Skip unrequested features, options, and "for later" flexibility.
2. Already in this codebase (helper, component, service, pattern)? Reuse it as surrounding code does.
3. Standard library or platform feature? Use it unless the project has its own.
4. Already an installed dependency? Use it—never add a dependency for a few lines.
5. Can it be one clear line? Keep it one line (never golfed/obscure).
6. Otherwise: write the minimum code that cleanly works.

- **Finish the whole change**: Update callers, tests, and fixtures your change touches.
- **No bloat**: Avoid unnecessary abstractions, wrappers, boilerplate, or speculative config. Deletion beats addition; keep existing layers and conventions.
- **Bug fixes**: Grep every caller of the function you touch before editing, then fix the root cause once in shared code.
- **Safety & tests**: Never cut trust-boundary validation, data-loss error handling, security, accessibility, or hardware calibration. New non-trivial logic (branches, loops, parsers, money/security, new scripts) must leave a concise test or self-check.
- **Known limits**: Mark any intentional shortcut with `shortcut: <the limit>, <when to upgrade>`.
- **Skill pack**: Use `.agents/vendor/ponytail/skills/ponytail-review/SKILL.md`, `ponytail-audit/SKILL.md`, and `ponytail-debt/SKILL.md` for deeper reviews/audits.
