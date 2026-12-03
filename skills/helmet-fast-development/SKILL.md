---
name: helmet-fast-development
description: Minimum-necessary-work development discipline for implementing features, fixing bugs, and modifying code. Enforces strict scope control, architecture compliance, documentation-first navigation (CLAUDE.md, docs/FEATURES.md when present), targeted exploration, minimal implementation, and risk-based testing, then stops at a clear Definition of Done. Use for any coding task (feature implementation, bug fix, refactor on request, code change) to cut time and tokens without lowering quality, security, or correctness.
---

# Fast Development

**Core principle: Minimum Necessary Work, Maximum Quality.** Save time by eliminating unnecessary work, never by cutting engineering quality.

**Precedence:** project `CLAUDE.md`, mandatory workflows, and quality gates override this skill. Never skip essential validation, weaken tests, or ignore failures to go faster. No arbitrary limits on time, files, or tests — do what the task actually needs.

## Workflow

1. **Scope** — Restate the task and its acceptance criteria. That is the boundary.
2. **Classify risk** — Use the matrix below; it sets planning, exploration, and test depth.
3. **Read rules** — `CLAUDE.md` and existing architecture docs are the architectural authority.
4. **Read docs** — If `docs/FEATURES.md` exists, read only the sections for the affected feature; use it as a map to the exact files. If absent, go straight to targeted search (don't generate docs).
5. **Inspect** — Open only the files/sections needed. Verify implementation-critical details in source (source wins over docs).
6. **Design** — Pick the smallest correct, architecture-compliant solution that reuses existing code.
7. **Implement** — Targeted edits only.
8. **Validate** — Risk-based testing (below).
9. **Docs** — Update only affected documentation sections (see `helmet-docs-update`) if documented behavior changed.
10. **Done** — Check the Definition of Done, summarize, stop.

## Risk Matrix

| Risk | Typical tasks | Planning & analysis | Testing |
|---|---|---|---|
| **Low — Fast path** | Small bug fix, isolated change, UI/text, simple validation | None beyond a one-line intent; inspect only the touched code | Targeted check + directly relevant existing tests |
| **Medium — Standard path** | Business logic, API changes, DB queries, new features | Short plan; analyze directly affected dependencies | Relevant unit/integration tests; add tests for changed behavior and key edge cases |
| **High — Thorough path** | AuthN/AuthZ, payments/billing, concurrency, security, data integrity, destructive ops, critical shared components | Plan before coding; trace affected components; verify invariants and failure modes | Comprehensive relevant tests; full suite when justified or required |

Escalate one level immediately on unexpected dependencies, failures, or security risk.

## Rules

**Scope**
- Change only what the task requires. No opportunistic refactors, cleanups, renames, or "improvements".
- Don't touch unrelated files, features, or business logic.
- Report unrelated issues you notice in the summary; don't fix them.
- Expanding scope requires explicit justification (and approval if non-trivial).

**Architecture**
- Follow existing patterns, module boundaries, naming, and conventions exactly.
- Reuse existing services, components, utilities, and abstractions — don't build parallel ones.
- No new layers, patterns, abstractions, or dependencies unless the task cannot be done without them.
- If an architectural change is truly necessary: explain why and **ask for approval before proceeding**.

**Exploration**
- Docs first, then targeted search (grep/glob for specific symbols), then read only relevant line ranges.
- No full-codebase scans, speculative module reading, or deep dependency tracing without a concrete need.
- Don't re-read files or re-derive facts already in context.
- Expand progressively only when context is insufficient; **stop exploring once you can implement correctly.**

**Implementation**
- Smallest clean, maintainable, correct solution. Correctness and simplicity over sophistication.
- Preserve existing behavior and backward compatibility unless told otherwise.
- Edit in place; never rewrite whole files when targeted edits suffice.
- No speculative requirements or future-proofing.

**Testing**
- Prefer existing tests; run the smallest sufficient scope first (single test/file/filter).
- Add only meaningful tests: changed behavior, regressions, significant risks. No redundant or low-value cases.
- Widen test scope only when failures, dependencies, or risk justify it.
- Don't re-run expensive checks on unchanged code. No mutation/exhaustive regression testing unless required.

**Execution**
- Planning depth matches risk. No long plans for simple tasks.
- Batch and parallelize independent tool calls.
- Use subagents only for a clear speed or context benefit, never by default.
- No unrequested research, reports, or documentation. Skip hypotheticals unrelated to the task.

**Context budget** (Helmet context monitor, see `helmet-context`)
- Treat `[context-monitor]` notices as binding: early warning → read less; compaction recommended → mention `/compact` once at a natural break.
- On CRITICAL: finish the current atomic step, then ask the user once via AskUserQuestion with the listed options. Never run `/compact` or `/clear` yourself.

## Definition of Done

All true:
- Acceptance criteria met and implementation works.
- Existing relevant behavior intact; architecture and conventions respected.
- Appropriate tests/validation pass (report real results; never claim unrun checks passed).
- No unnecessary files or features changed; affected docs updated if required.
- No unresolved critical issues.

Then **stop**: no further searching, optional refactoring, optimization, or extra reports.

## Final Summary (concise)

- **Changes:** what was implemented.
- **Files:** modified/created.
- **Validation:** commands run and results.
- **Risks/notes:** remaining limitations and any unrelated issues spotted (unfixed).
