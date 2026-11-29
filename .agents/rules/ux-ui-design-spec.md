---
trigger: always_on
---

# UX & UI Design Spec Rule (`UX.md` & `DESIGN.md`)

All UX and UI work must be documented and agreed upon in Markdown design specs first, implemented strictly to those specs, and kept synchronized on every design change.

## Scope

- Applies to any task that designs, creates, or modifies **UX** (user flows, screens, interactions, information architecture) or **UI** (visual design, styling, layout, components).
- Skip creating `docs/design/` in dedicated agent-template repositories where `.agents/` itself is the project source.

## Required Design Spec Files (Single Source of Truth)

- **`docs/design/UX.md`** *(required for all UX and UI work)*:
  - Captures everything discussed and agreed upon for UX: user journeys & flows, screen/page inventory, layout structure, interaction rules, UI states (`default`, `loading`, `empty`, `error`, `success`), edge cases, accessibility/responsive behavior, and resolved UX decisions.
- **`docs/design/DESIGN.md`** *(required for all UI work, always paired with `docs/design/UX.md`)*:
  - Captures the UI design system: visual direction/theme, color palette & semantic tokens, typography (fonts, sizes, weights, hierarchy), spacing/grid/breakpoints, border radius/shadows/elevation, component specs & variants, motion/transitions, and visual do's/don'ts.

## Mandatory Workflow (Doc First -> Strict Implementation -> Sync)

1. **Clarify & Align First**: Follow `.agents/rules/clarify-before-implement.md` to ask and resolve open UX/UI decisions with the user before writing specs or code. Consult `.agents/vendor/ui-ux-pro-max/skills/ui-ux-pro-max/SKILL.md` (and `design-system`, `design`, `ui-styling`) for style, palette, typography, accessibility, and stack guidance.
2. **Write or Update `.md` Before Coding**: Before creating or editing UX/UI code, create or update `docs/design/UX.md` (and `docs/design/DESIGN.md` for UI work) with all agreed decisions. If those files already exist, read them in full before touching UI/UX code.
3. **Strict 100% Adherence**: Implement UX and UI strictly according to `docs/design/UX.md` and `docs/design/DESIGN.md`. Never silently invent unapproved colors, typography, spacing scales, component patterns, or user flows. If a needed detail is missing or conflicts, ask the user before improvising.
4. **Keep In Sync on Changes**: Whenever the user requests or approves any UX or UI change later, update `docs/design/UX.md` and/or `docs/design/DESIGN.md` first (or in the same change) so documentation and implementation never drift.

## Git Tracking

- Keep `docs/` (including `docs/design/UX.md` and `docs/design/DESIGN.md`) ignored in `.gitignore` per `.agents/rules/project-memory-and-gitignore.md`, unless the user explicitly asks to track design docs in a specific repository.
