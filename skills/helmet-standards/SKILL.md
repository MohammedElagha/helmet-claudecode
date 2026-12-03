---
name: helmet-standards
description: Shared standards for all Helmet agents - how to read project configuration, follow existing conventions, explore docs-first, and load stack-specific guidance (profiles) on demand. Preloaded by every Helmet subagent.
user-invocable: false
---

# Helmet shared standards

## Project facts come from files, not memory
1. `CLAUDE.md` is the highest authority for the project.
2. `.claude/helmet.json` lists detected stack, commands (`test`, `lint`, `build`, ...), docs paths and enabled profiles. If a command is `null`, it is unknown: do not guess it.
3. Docs-first navigation: read `docs/FEATURES.md` (feature map) and `docs/ARCHITECTURE.md` when they exist, only the sections relevant to the task. Source code wins over docs when they disagree; report the mismatch.

## Profiles (progressive disclosure)
`helmet.json` -> `profiles` lists enabled stack profiles. Each lives in `.claude/helmet/profiles/<name>/reference.md`. Read a profile's reference **only** when working on that stack and the task needs it. Profiles are advice for typical projects, not facts about this one: verify against the code.

## Conventions
- Follow existing patterns, naming and module boundaries. Reuse before adding. No new dependencies or layers without need.
- Keep changes minimal and focused; report unrelated issues instead of fixing them.
- Validate input at boundaries, enforce authorization server-side, never log or print secrets.
- Report only checks you actually ran.

## Safety
Never reset or migrate shared databases, deploy, commit or push unless the user explicitly asked in this conversation. Use isolated test data stores.
