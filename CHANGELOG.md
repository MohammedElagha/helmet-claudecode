# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

## [1.1.1] - 2026-12-14

Stability and reliability update found by running 1.1.0 live on a Laravel project.

### Fixed
- Risk: untracked (new) files were counted as 0 lines, so size escalation never fired.
- Installer: `.claude/helmet/.gitignore` now ignores `__pycache__/` and `*.pyc`.
- Quality marker: the revision fingerprint is a content hash of the files changed since the merge-base (independent of HEAD and commit state), so committing verified content no longer invalidates it.
- `bench.mjs`: unused-JS/CSS coverage crashed on current Playwright (V8 block coverage format).

### Added
- Semantic risk: the diff's added/removed lines are scanned for behavior signals (rate limiting, authorization, auth/hashing, transactions/locking, raw SQL, destructive ops, command execution, unescaped output, hard-coded credentials); comment/whitespace/plain-template-text changes are LOW. Config: `risk.semantic`, `risk.lowPatterns`.
- Perf: `perf/e2e.mjs` (real-browser E2E flows), `perf/collect.py` (measured results to `metrics.json`), `profile-request.php` also writes `perf-out/profile-*.json`; `PERF_BROWSER_CHANNEL` / `PERF_BROWSER_PATH` reuse a system browser; `playwright-core` accepted.

### Changed
- Guard: reviewers can run configured test commands; allowlisted `&&`, `;` and `| head|tail|wc|grep|cut|nl` chains are accepted (every part must be allowlisted; redirects, substitution, variables, background jobs and other pipes stay blocked). Write scopes unchanged.
- Shorter skill and agent descriptions (less always-loaded context).

### Compatibility
- Backward compatible. Risk levels can rise (semantic signals) or fall (cosmetic-only changes) versus 1.1.0; disable with `risk.semantic.enabled=false`.
- Not verified here: deploy/ops (no authorized test environment), k6 load (k6 not installed), other agent hosts.

## [1.1.0] - 2026-12-14

### Added
- Optional automation layer, off by default and individually switchable (`helmet.json` -> `automation`): `rules`, `risk`, `approval`, `workflow`, `deploy`, `ops`; one CLI (`scripts/automation.py`, also `bin/helmet.py automation`).
- Rules: path-scoped rule documents, protected and immutable-once-committed paths, regex checks on added lines, post-edit feedback hook, starter templates (`scaffold rules`).
- Risk: LOW, MEDIUM, HIGH, CRITICAL and EXTREME from the actual Git diff plus an estimate (stricter wins), generic signals, size escalation, per-level check policy, configurable approval threshold.
- Approval: AUTONOMOUS and HUMAN_GUIDED modes, key-bound approval requests with classes and TTL, review checkpoints with a task lock, decision log and memory, timeout policy where a timeout never authorizes an action.
- Workflow gates: quality attestations bound to the exact revision, `should-run` deduplication, retry budget with no-progress detection, parallel/sequential plan, optional branch lifecycle with merge gate, deploy-readiness check.
- Deploy: config-driven, dry-run-by-default pipeline with authorization, production gating (explicit enablement plus fresh approval), forbidden patterns, destructive-step approval, health check against an allowlist, release record and rollback strategies; CI/CD workflow templates (`scaffold ci`).
- Ops: environment checks, HTTP/command smoke tests, log analysis, CPU/memory/disk snapshots with bottleneck candidates, sampling to JSONL.
- Skills `helmet-automation` and `helmet-deploy`; `helmet-workflow` and `helmet-orchestrator` follow the modules that are ON.
- `--automation [modules]` on `install`, `update` and `init`; profile suggestions for laravel, commerce and sql; `examples/automation`; `docs/automation.md`.
- 48 new tests (96 total).

### Changed
- `guard.py` additionally evaluates the main thread through `auto_hook.pre_check` (no-op unless a module is enabled; fails open on internal errors).
- Security documentation: health and smoke checks may contact `automation.network.allowedHosts` (default localhost) when configured; Helmet itself otherwise makes no network calls.
- AGENTS.md and CLAUDE.md blocks mention the optional automation CLI.

### Compatibility
- Backward compatible: without an `automation` block nothing changes; existing `helmet.json` is never overwritten (merged with a backup only when you pass `--automation`).
- Not verified live: automation enforcement inside Claude Code, Codex, Antigravity and OpenCode sessions; deploy/ops against real systems; CI templates.

## [1.0.0] - 2026-12-03

### Added
- Claude Code plugin (`helmet`) and a script installer (`bin/helmet.py`) built from the same sources.
- Eight agents: orchestrator, implementer, code reviewer, security reviewer, functional tester, performance tester, docs updater, debugger.
- Eleven skills: init, standards, fast-development, workflow, code-review, security-review, functional-testing, performance-testing, debug, docs-update, context.
- Config-driven PreToolUse guard (`scripts/guard.py`) that restricts Helmet subagents by role.
- Context monitor measuring active context with per-session state, plus an optional status line.
- Performance tooling: HTTP latency probe, resource sampler, progressive k6 load runner, Playwright browser bench, budget scoring with coverage and confidence.
- Twelve technology profiles: laravel, node-ts, nestjs, python, go, java, dotnet, frontend, sql, nosql, microservices, commerce.
- Stack detection that reports evidence and leaves unknown values empty.
- Documentation templates, migration matrix, validation tools, tests and CI.
