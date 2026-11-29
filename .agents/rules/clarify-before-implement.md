---
trigger: always_on
---

# Clarify Shallow Prompts Before Implementing

Never guess missing requirements on a vague or high-level prompt. Clarify all key decisions before planning implementation details or writing code.

## Core Rule

- **Stop and Ask on Shallow Prompts**: Whenever the user's request is underspecified, high-level, or missing key decisions—such as scope, inputs/outputs, UX/flow, data schema, edge cases, constraints, acceptance criteria, or non-trivial trade-offs—**ask clarifying questions first**. Never silently invent major requirements or assumptions.

## Facts vs. Decisions

- **Explore Codebase Facts Yourself**: Check the knowledge graph and repo files first to answer factual questions (existing stack, patterns, file locations, conventions). Never ask the user things the codebase already tells you.
- **Ask Only About Decisions**: Limit questions to requirements, behavior, trade-offs, priorities, and user preferences that cannot be inferred with certainty from the repo.

## How to Ask

- **Use Grilling for Design/Feature Work**: For features, architecture changes, or design decisions in a repo, follow `.agents/vendor/mattpocock-skills/engineering/grill-with-docs/SKILL.md` (and `.agents/vendor/mattpocock-skills/productivity/grilling/SKILL.md`) to resolve every open branch of the decision tree.
- **Lead With a Recommended Default**: Present each question concisely with a recommended default option so the user can confirm quickly or override, and briefly explain why the choice matters.
- **Surface Hidden Risks**: Proactively call out edge cases, dependencies, breaking changes, or hard-to-reverse choices before committing to a direction.

## Implementation Gate

- **Wait for Alignment**: Do not edit code or start building until open questions are answered and confirmed (or the user explicitly tells you to proceed with your recommended defaults).
- **Confirm Before Executing**: Briefly restate the agreed scope and acceptance criteria once clarified, then implement.

## Exception — Already Clear Tasks

- Skip questioning when the prompt is concrete, unambiguous, and low-risk (e.g., running an explicit command, fixing a specified typo, or applying an already-approved change).
