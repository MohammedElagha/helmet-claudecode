---
name: helmet-workflow
description: Lead/orchestrator workflow - classify risk, plan, implement (directly or via helmet-implementer), then run code review, security review and functional testing in parallel as the risk requires, consolidate findings, fix, re-verify, run performance testing when relevant, update docs, and report. Use for medium/high-risk work or when the user runs /helmet-workflow. Must run in the main session (subagents cannot spawn subagents).
user-invocable: true
argument-hint: "<task description and acceptance criteria>"
---

# Helmet workflow (orchestrator)

**Principle:** intelligent orchestration, parallel execution, maximum quality, minimum necessary work.
**Precedence:** project `CLAUDE.md` > this skill > `helmet-fast-development` (apply it for implementation discipline; do not restate it).
**Main thread only.** If you have no Agent tool, do your assigned job and report back; do not orchestrate.

Task: $ARGUMENTS

Pipeline: Planning -> Implementation -> Code Review -> Security Review -> Functional Testing -> Performance Testing -> Documentation Update. Stages are selected by risk; most tasks skip several.

## Roster (reuse, never duplicate)
| Agent | Role | Writes | Use when |
|---|---|---|---|
| `Plan` / `Explore` (built-in) | plan / broad search | - | high-risk unclear design / many-file search |
| `helmet-implementer` | one file-disjoint subtask | assigned files | >= 2 independent subtasks worth parallelizing |
| `helmet-code-reviewer` | architecture, performance, data-layer, integrity | - | medium + high |
| `helmet-security-reviewer` | authz, input, secrets, abuse | - | high, or medium touching security/integrity |
| `helmet-functional-tester` | acceptance-criteria tests | tests only | medium + high |
| `helmet-performance-tester` | measured performance | perf outputs only | performance-relevant change; runs **alone** |
| `helmet-docs-updater` | doc sync | docs only | documented behavior changed; after code is final |
| `helmet-debugger` | root cause analysis | - | a fix failed once or cause unclear |

Subagent names carry a plugin prefix when installed as a plugin (`helmet:helmet-code-reviewer`). Write scopes are enforced by the Helmet guard hook when enabled; otherwise they are instructions only - say so in the summary.

## Automation modules (optional; follow `helmet-automation` for the commands)
Check `automation.py status` once. Modules that are OFF change nothing; for those that are ON:
- **rules**: list and read the rule documents that apply to the planned paths; add them to every brief as `Rules:`; hook feedback is binding.
- **risk**: levels LOW, MEDIUM, HIGH, CRITICAL, EXTREME. Estimate before coding, run `risk assess --estimate <LEVEL>` after; the stricter level wins and escalation means running the extra checks automatically.
- **workflow**: `gate plan <LEVEL>` decides required checks. Skip a check that already passed on this exact revision (`gate should-run`). Count each fix with `gate attempt` and escalate on exit 4 instead of looping. Record with `gate quality`, then `gate verify`. Conditional stages: performance only when relevant; e2e/performance may be `na` only where the policy lists them optional.
- **approval**: AUTONOMOUS by default; ask a human only at or above `risk.approvalAtOrAbove` or for a gated command. HUMAN_GUIDED only on explicit request (one task at a time, a checkpoint after each). A timeout never authorizes an irreversible, destructive or production action.
- **deploy / ops**: only via `helmet-deploy`, dry-run first; deployment readiness = verified gate + clean tree + no pending approvals.
Optional third-party skills named in `workflow.optionalSkills` (for example a dedicated security scanner for the security check) are used only if installed; never required, never a reason to block.

## Stage 0 - Intake and risk
1. Restate objective and acceptance criteria (infer and state them if missing; ask only if truly ambiguous).
2. Read the relevant docs sections; verify critical facts in source.
3. Classify (escalate on surprises; with the risk module ON also EXTREME = irreversible damage, major data loss, severe exposure or production impact, which needs human approval). Use `.claude/helmet.json` -> `risk.highPatterns` (paths/keywords the project marked high-risk) in addition to judgment:
   - **Low** - small isolated fix, UI/text: implement, targeted validation, no agents.
   - **Medium** - new feature, business logic, queries, API, schema: short plan; code review + functional testing; add security review if data integrity/access is affected.
   - **High** - authentication/authorization, money/payments, inventory or ledger state, PII, concurrency, destructive operations, shared core components: structured plan, all three gates, fix every confirmed Critical/High.

## Stage 1 - Planning
Low: one line. Medium: 3-8 lines (files, approach, tests). High: `Plan` agent or a written plan covering invariants, failure modes, transactions/locking, authorization. Split into subtasks with **file ownership** (one owner per file). Show High-risk plans to the user before coding; architecture changes need approval.

## Stage 2 - Implementation
Default: implement directly. Parallelize only with >= 2 independent subtasks on disjoint files and no shared business logic; spawn one `helmet-implementer` each in a single message; do contended pieces (routes/registries, shared services, config) yourself. Worktree isolation branches from HEAD and excludes uncommitted work: use it only on a committed base. After implementers return, inspect diffs, integrate, and run initial validation (formatter/linter/targeted tests from `helmet.json` commands).

## Stages 3-5 - Parallel quality gates
After implementation is stable and initial validation passes:
1. Freeze application code. Capture `git diff --stat` as the revision snapshot and put it in every brief.
2. Launch the selected agents **in one message**: code review, security review, functional testing. Wait for all.

### Performance gate (after the others, alone)
Tier: none (trivial/UI/docs) | quick (queries, listings, assets) | standard (new user-facing or server feature) | full (high-risk or user-requested; may include load). Use `helmet-performance-testing`. Never run concurrently with tests/reviewers on the same host. Remote targets, production data or load above the configured safe ceiling need explicit user approval first. If no runnable target or tool exists, record "NOT MEASURED" - do not substitute estimates.

### Delegation brief (compact)
```
Objective / Your responsibility / Acceptance criteria
Risk: <Low|Medium|High> - why
Revision snapshot: <git diff --stat>   Changed files: <paths>
Relevant docs sections / Constraints / Validation already done (don't repeat)
Expected output: agent's standard report   Boundaries: files you may edit | read-only
```
Never send conversation history.

## Stage 6 - Consolidate and loop
Merge reports; dedupe (same file:line/root cause = one item, highest severity). Classify: confirmed defects (blocking if Critical/High or failing acceptance test) / potential risks / optional improvements. Verify disputed findings in source yourself. Fix confirmed in-scope defects; re-run only the affected gate. At most 2 fix rounds per finding, then use `helmet-debug` or escalate with evidence. Never weaken tests, skip security requirements or hide failures.

## Stage 7 - Documentation
After code is final: if documented behavior, routes, permissions, schema, config or workflows changed, run `helmet-docs-updater` once (brief = changed files + affected doc sections). Otherwise skip with a reason.

## Stage 8 - Completion
Done when: acceptance criteria met; required gates ran with no unresolved Critical/High; checks pass (real results); docs updated or justified; no unrelated changes. Final report: implemented, files, agents (one line each), validation, docs, skipped stages with reasons, remaining risks. Then stop. Never commit, push, deploy or reset databases without explicit approval.
