---
name: helmet-functional-testing
description: Focused functional-verification method - derive expected behavior from acceptance criteria, reuse existing tests, fixtures and helpers, add only necessary tests, run the smallest sufficient scope on an isolated data store. Preloaded by helmet-functional-tester.
user-invocable: true
argument-hint: "<feature or acceptance criteria>"
---

# Functional testing

1. **Criteria first** - list acceptance criteria and the risks (permissions, boundaries, failure paths) before looking at tests.
2. **Reuse** - find existing tests, factories/fixtures and helpers (`.claude/helmet.json` -> `commands.test`, plus the test dirs in `guard.scopes.tests`). Extend an existing test file before creating a new one.
3. **Add only what is needed** - one test per behavior or risk: happy path, one meaningful failure path, authorization, boundary values. Skip redundant cases. Assert observable behavior (responses, persisted state), not internals.
4. **Isolation** - use the configured test database/fixtures only. Never point tests at shared, staging or production data; never call live third-party services (stub them).
5. **Run the smallest scope** - single test, then file, then suite only if cross-cutting. Use the configured command; do not guess commands. If none is configured, report that and stop.
6. **Failures** - decide: test bug (fix the test), environment problem (report), or application defect (report with expected vs actual and suspected location; do not change application code).
7. **Report** - real results only. List what was not tested and why (for example "concurrency not testable on the SQLite test database").

Stack hints live in the enabled profiles' reference files.
