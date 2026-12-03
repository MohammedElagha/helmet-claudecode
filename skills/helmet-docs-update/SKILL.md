---
name: helmet-docs-update
description: Rules for keeping project documentation accurate after code changes - diff-driven, section-level updates in FEATURES, ARCHITECTURE, API, database, testing and GOTCHAS docs, with no speculation. Preloaded by helmet-docs-updater.
user-invocable: true
argument-hint: "[changed area]"
---

# Documentation update

Paths come from `.claude/helmet.json` -> `docs` (defaults below). Create a missing doc only from `templates/docs/` and only when the change truly needs it.

| Doc | Holds | Update when |
|---|---|---|
| `docs/FEATURES.md` | feature map: feature -> routes/entry points -> files -> rules -> tests | feature behavior, routes, permissions changed |
| `docs/ARCHITECTURE.md` | layers, conventions, key decisions | a layer, convention or decision changed |
| `docs/GOTCHAS.md` | non-obvious traps found while working | a trap was discovered or removed |
| `docs/API.md` | endpoints, auth, request/response shapes | API contract changed |
| `docs/DATABASE.md` | schema, relationships, constraints | migrations/schema changed |
| `docs/TESTING.md` | how to run tests, fixtures, isolation | test setup changed |
| `docs/performance/<feature>/report.md` | measured results | produced by performance testing only |

## Method
1. Read `git diff` (and `git status`) to see what changed. Map each change to a doc section.
2. Edit only the affected sections in place; keep structure, tone and heading anchors.
3. Verify every statement (route paths, names, permissions) against source. If you cannot verify it, leave it out and list it in your report.
4. Keep entries short and factual: no marketing language, no speculation, no stale history, no secrets or real data.
5. Remove or correct statements the change made false.
