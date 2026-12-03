---
name: helmet-code-review
description: Stack-neutral code review checklist - correctness, architecture compliance, performance, data-layer design and data integrity. Preloaded by helmet-code-reviewer; also usable directly on a diff.
user-invocable: true
argument-hint: "[files or diff range]"
---

# Code review checklist

Scope: the diff and what it touches. Read enabled profile references (`.claude/helmet/profiles/*/reference.md`) for stack-specific traps only if relevant.

1. **Correctness** - does it meet the acceptance criteria? Edge cases: empty/null, boundaries, concurrency, partial failure, retries/idempotency, time zones, rounding.
2. **Architecture** - follows existing layering and naming; no duplicated logic; no business logic in transport/view layers; no new dependency without need; public contracts (API, events, schema) stay backward compatible or the break is intentional.
3. **Performance** - N+1 and repeated queries, unbounded result sets (pagination/limits), work inside loops, missing indexes for new filters/joins, blocking I/O on hot paths, memory growth, redundant network calls, cache correctness.
4. **Data layer** - migrations are reversible or safely forward-only; constraints match rules; transactions wrap multi-step writes; locking/isolation fits the concurrency; no data loss on deploy.
5. **Integrity** - totals/counters/ledgers stay consistent; state transitions validated; no negative or overflowed quantities; money uses exact types.
6. **Errors and observability** - failures surfaced not swallowed; logs carry context and no secrets.
7. **Tests** - changed behavior is covered; tests assert behavior, not implementation.

Severity: **Critical** (data loss/security/outage), **High** (wrong behavior in common paths), **Medium** (edge-case bug, notable perf cost), **Low** (maintainability). Report only issues with file:line evidence and a failure scenario.
