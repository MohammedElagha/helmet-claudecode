<p align="center"><img src="assets/banner.svg" alt="Helmet for Claude Code" width="720"></p>

# Helmet for Claude Code (Multi-Agent)

**Ship faster. Stay secure. Engineer better.**

Helmet is an open-source multi-agent engineering toolkit for [Claude Code](https://claude.com/claude-code), **OpenCode (2.x)**, **Google Antigravity (`agy`)**, and **OpenAI Codex**: a set of agents, skills and optional hooks/plugins that add risk-based, parallel quality gates (code review, security review, functional testing, performance testing, documentation sync) to any project, with **optional automation modules** for rules, risk assessment, human approval, workflow gates, deployment and operations. It is stack-neutral; technology knowledge lives in optional profiles.

[![CI](https://github.com/MohammedElagha/helmet-claudecode/actions/workflows/ci.yml/badge.svg)](https://github.com/MohammedElagha/helmet-claudecode/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) ![Version](https://img.shields.io/badge/version-1.1.1-green.svg) ![Tests](https://img.shields.io/badge/tests-105%20passing-brightgreen.svg) ![Agents](https://img.shields.io/badge/agents-Claude%20Code%20%7C%20Codex%20%7C%20OpenCode%20%7C%20Antigravity-informational.svg) ![Python](https://img.shields.io/badge/python-3.8%2B%20stdlib-blue.svg)

**Supported coding agents:** Claude Code, OpenAI Codex, OpenCode 2.x, Google Antigravity (`agy`). **Six optional automation modules:** `rules`, `risk`, `approval`, `workflow`, `deploy`, `ops` (all off until enabled).

> **New in 1.1.1** (stability update): semantic risk assessment from diff content, reviewers can run tests and allowlisted command chains, real-browser E2E and a measured performance pipeline (`e2e.mjs`, `collect.py`), three bug fixes. See the [changelog](CHANGELOG.md#111---2026-12-14).

## Contents
[What you get](#what-you-get) - [Quick start](#quick-start) - [How it works](#how-it-works) - [Automation](#automation-optional-v11) - [Commands](#commands) - [Configuration](#configuration) - [Safety and privacy](#safety-and-privacy) - [Compatibility](#compatibility) - [Documentation](#documentation) - [Contributing](#contributing)

## What you get
| Layer | Contents |
|---|---|
| Agents (8) | orchestrator, implementer, code reviewer, security reviewer, functional tester, performance tester, docs updater, debugger |
| Skills (13) | init, standards, fast-development, workflow, code/security review, functional/performance testing, debug, docs update, context, automation, deploy |
| Profiles (12) | laravel, node-ts, nestjs, python, go, java, dotnet, frontend, sql, nosql, microservices, commerce |
| Hooks (optional) | subagent guard, context monitor, status line (Claude Code `settings.json`, OpenCode V2 `helmet-guard.js`, Antigravity `.agents/hooks.json`, Codex `.codex/hooks.json`) |
| Automation (optional) | rules, risk, approval, workflow, deploy, ops modules; `automation.py` CLI; rule and CI templates; profile suggestions |
| Utilities | dynamic agent & stack detector/installer, perf measuring and scoring scripts, doc templates |

## Quick start
**Claude Code Plugin:**
```bash
claude plugin marketplace add MohammedElagha/helmet-claudecode
claude plugin install helmet@helmet
```
Then run `/helmet:helmet-init` in your project.

**Script installer (Python 3.8+, standard library only — supports Claude Code, OpenCode 2.x, Antigravity `agy`, Codex):**
```bash
git clone https://github.com/MohammedElagha/helmet-claudecode.git
python3 helmet-claudecode/bin/helmet.py detect  --root /path/to/project   # read-only
python3 helmet-claudecode/bin/helmet.py install --root /path/to/project --dry-run
python3 helmet-claudecode/bin/helmet.py install --root /path/to/project --agents auto --agents-md
```
Then invoke `helmet-init` (or `/helmet-init`), and `helmet-workflow <task>` (or select `helmet-orchestrator`) for medium/high-risk work. See [getting started](docs/getting-started.md).

**Update an existing install** (keeps your `helmet.json`; modified files are never overwritten without `--force`):
```bash
git -C helmet-claudecode pull
python3 helmet-claudecode/bin/helmet.py update --root /path/to/project
python3 helmet-claudecode/bin/helmet.py doctor --root /path/to/project   # diagnose
```
**Enable automation** (optional, per module): add `--automation rules,risk,approval,workflow` to `install`, or run `python3 .claude/helmet/scripts/automation.py enable <module...>` in the project. See [Automation](#automation-optional-v11).

## How it works
```mermaid
flowchart LR
  T[Task] --> R{Risk}
  R -->|low| D[Implement + targeted checks]
  R -->|medium| M[Implement] --> CR[Code review] & FT[Functional tests]
  R -->|high| H[Implement] --> CR2[Code review] & SR[Security review] & FT2[Functional tests]
  CR & FT & CR2 & SR & FT2 --> F[Fix confirmed findings]
  F --> P[Performance test, if relevant]
  P --> DOC[Docs update] --> S[Summary with real results]
  D --> S
```
Details: [workflow](docs/workflow.md), [architecture](docs/architecture.md). The optional automation layer is described [below](#automation-optional-v11).

## Automation (optional, v1.1)
Six modules automate the engineering lifecycle. **All are off until you enable them**; a project without an `automation` block behaves exactly like Helmet 1.0. Each module is stack-neutral, configurable in `helmet.json`, and usable on its own.

| Module | Purpose and benefit |
|---|---|
| `rules` | Applies project, architecture, domain and path-specific rules: rule documents that load for matching files, protected paths (secrets), immutable-once-committed paths (e.g. migrations), regex checks on *added* lines, post-edit feedback. Fewer rule violations reach review. |
| `risk` | LOW / MEDIUM / HIGH / CRITICAL / EXTREME from the **actual Git diff**, including what the changed lines do (rate limiting, authorization, locking, raw SQL, destructive or command-execution code raise the level; comment-only and plain template text lower it), plus your estimate (the stricter wins) and a configurable policy of required checks per level. Checks and approvals scale with risk instead of being all-or-nothing. |
| `approval` | `AUTONOMOUS` (default) or `HUMAN_GUIDED`; approval requests, review checkpoints with a task lock, decision log and memory. Configurable threshold and timeout. **A timeout is never consent.** |
| `workflow` | Quality attestations bound to the exact revision, skip-if-already-passed, retry budget with no-progress detection, optional feature-branch lifecycle with a merge gate (never pushes). Prevents infinite fix loops and repeated checks. |
| `deploy` | Config-driven pipeline: readiness, authorization, steps, health check, verification, release record, rollback plan. Dry-run by default; production needs explicit authorization **and** a fresh human approval. |
| `ops` | Environment checks, smoke tests, log analysis (error signatures, slow endpoints), CPU/memory/disk snapshots with bottleneck candidates. Local point-in-time checks, not a monitoring platform. |

**Activate**
```bash
python3 bin/helmet.py install --root /path/to/project --automation rules,risk,approval,workflow   # new install
python3 bin/helmet.py update  --root /path/to/project --automation                                # upgrade an existing install (block added, all modules off)
python3 .claude/helmet/scripts/automation.py status | enable <module...> | disable <module...> | validate
```
**Use** (manually, or automatically through the `helmet-workflow` / `helmet-orchestrator` stages and the guard hook):
```bash
automation.py risk assess --estimate MEDIUM      # final level = stricter of estimate and real diff
automation.py gate plan HIGH                     # required checks, parallel group, checks that run alone afterwards
automation.py gate quality HIGH functional=pass review=pass security=pass e2e=na --reason e2e="no UI change"
automation.py gate verify                        # marker matches this revision and covers the policy
automation.py approval request force-push "why"  # then: approval decide <id> approved|rejected|modified
automation.py deploy plan staging                # dry-run; add --execute only when authorized
automation.py ops smoke staging && automation.py ops logs ./app.log --tail 500
```
```mermaid
flowchart LR
  T[Task] --> RU[Rules apply by path] --> E[Estimate risk] --> I[Implement]
  I --> A[Assess risk on real diff] -->|escalated| X[Run extra checks]
  A --> G[Gate plan: parallel checks, performance alone]
  X --> G
  G --> Q[Record quality, verify revision] --> RD{Deploy?}
  RD -->|no| S[Summary]
  RD -->|yes| P[Deploy plan, dry-run] --> AU{Authorized and approved?}
  AU -->|no, or timeout| H[HOLD, report] --> S
  AU -->|yes| EX[Run, health check, verify] -->|failure| RB[Rollback plan] --> S
  EX --> S
```
**Autonomous vs human-guided.** AUTONOMOUS runs plan, code, gates and (optional) merge without asking; only gated commands (force push, hard reset, drop database, profile- and project-defined patterns) and levels at or above `risk.approvalAtOrAbove` (default EXTREME) need a human. HUMAN_GUIDED (only on explicit request) does one task at a time and locks code edits at each checkpoint until you approve, reject or modify.

**Deployment safety.** Real execution needs `--execute`, `authorized: true` on that environment (a human decision), passing readiness, no forbidden pattern, approvals for destructive steps, and for production also `deploy.productionEnabled: true` and a fresh approval. Health and smoke checks only contact `network.allowedHosts` (default localhost).

**Host support.** Rule, approval-gate, task-lock and branch-policy enforcement runs in the existing guard hook on Claude Code, Codex, Antigravity and OpenCode, plus a post-edit rule hook on Claude Code and Codex; the CLI and `--agents-md` instructions work everywhere. The checks are unit-tested at the hook-protocol level; live enforcement was observed on Claude Code only (headless sessions on a Laravel project), not on Codex, Antigravity or OpenCode.

**Subagent guard.** Reviewers may run the configured test commands as evidence. Chains of allowlisted commands (`a && b`, `a; b`, `a | head|tail|wc|grep|cut|nl`) are accepted; redirects, substitution, variables and background jobs stay blocked. Write scopes are unchanged.

**Not included.** No monitoring backend, alerting, tracing, blue/green/canary, infrastructure provisioning or staging provisioning (staging is a configured environment you make production-like); CI files are unverified templates (`scaffold ci`). Hooks are a safety net, not a sandbox, and Helmet cannot tell a human reply from an agent's claim: add host permission rules and CI environment protection for hard guarantees. Full guide, configuration reference, implemented-vs-template table and limitations: [docs/automation.md](docs/automation.md).

## Commands
All verified on Linux with Python 3.

| Command | Does |
|---|---|
| `python3 bin/helmet.py detect [--json]` | read-only detection of agents (`claude`, `opencode`, `agy`, `codex`), stack, commands and docs |
| `python3 bin/helmet.py init [--agents ...]` | write `helmet.json` (`.claude/helmet.json` or `.helmet/helmet.json`) + runtime files from detection |
| `python3 bin/helmet.py install [--agents auto\|all\|list] [--dry-run] [--force] [--components ...] [--profiles ...] [--statusline] [--claude-md] [--agents-md]` | install for detected or specified agents |
| `python3 bin/helmet.py install ... --automation [modules]` | also add the `automation` block (modules off unless listed: `rules,risk,approval,workflow,deploy,ops`); same flag on `init` and `update` |
| `python3 bin/helmet.py automation <args>` | automation CLI: `status`, `init`, `enable`, `disable`, `validate`, `scaffold rules\|ci`, `rules`, `risk`, `approval`, `gate`, `deploy`, `ops` |
| `python3 bin/helmet.py update` / `uninstall [--purge]` | update / remove Helmet-owned files |
| `python3 bin/helmet.py validate` / `doctor` / `version` | check / diagnose / print version |
| `python3 -m unittest discover -s tests` | run the repository's tests |
| `python3 tools/validate.py` / `python3 tools/scan.py` | repository checks / secrets and privacy scan |
| `python3 tools/build_zip.py` | build `dist/helmet-claudecode-<version>.zip` from tracked files |

Full flag reference: [installation](docs/installation.md). The installer never overwrites modified or unmanaged files without `--force` (which backs them up first), merges hook configs safely with backups, and refuses `--scope global` without `--approve-global`.

## Configuration
Project facts live in `.claude/helmet.json` (when Claude Code is enabled) or `.helmet/helmet.json` (for OpenCode/Antigravity/Codex-only installs): commands, docs paths, risk patterns, guard allowlists, context thresholds. Unknown values stay `null`; Helmet does not guess. Optional automation lives under the `automation` key ([reference](docs/automation.md#configuration-reference-helmetjson---automation)). See [configuration](docs/configuration.md) and [examples](examples/).

## Safety and privacy
No telemetry and no credentials stored. Helmet itself makes no network calls except the health and smoke checks you configure, which may only contact `automation.network.allowedHosts` (default: localhost). Performance tooling (HTTP latency, DB profiling, browser metrics, E2E flows, scoring) targets localhost by default; load testing anything else needs explicit authorization, and the 1 000 RPS stage is an optional, configurable target. The guard is a safety net, not a sandbox. Read [docs/security.md](docs/security.md).

## Compatibility
Hosts verified on Linux: **Claude Code (2.1.335 / 2.1.337)**, **OpenCode (2.4.2, V2 plugin API)**, **Google Antigravity CLI (`agy` 1.5.25)**, **OpenAI Codex CLI (0.174.0)** (1.0/1.1.0 verification; not repeated for 1.1.1).

**1.1.1 evidence:** 105 unit tests, `tools/validate.py` (0 errors) and `tools/scan.py` (0 findings) pass. Live checks on a Laravel project (Claude Code, isolated temp database, local server): a plain rate-limit change rated HIGH while comment-only and plain template-text edits rated LOW; reviewer test/chain permissions behaved as designed; real-browser E2E (system Chrome) passed good flows and failed a deliberately broken one; per-request DB metrics were collected and scored; a HUMAN_GUIDED checkpoint was approved by a human and the task lock lifted; the merge gate blocked a stale quality marker and merged after re-verification. macOS and Windows pass the unit tests, validation and scan in GitHub Actions but were not tried manually.

**Known limitations:** deploy and ops were never run against a real environment; k6 load tests were not run in 1.1.1 validation (k6 not installed, so load metrics were unmeasured); semantic risk is regex-based, not data-flow analysis, so domain code (stock, pricing) needs project signals; automation hook enforcement was observed live only on Claude Code; CI templates are unverified. Details and gaps: [docs/compatibility.md](docs/compatibility.md).

## Documentation
[Getting started](docs/getting-started.md) - [Installation](docs/installation.md) - [Configuration](docs/configuration.md) - [Architecture](docs/architecture.md) - [Agents](docs/agents.md) - [Skills](docs/skills.md) - [Workflow](docs/workflow.md) - [Automation](docs/automation.md) - [Hooks](docs/hooks.md) - [Context monitor](docs/context-monitor.md) - [Profiles](docs/profiles.md) - [Performance testing](docs/performance-testing.md) - [Security](docs/security.md) - [Troubleshooting](docs/troubleshooting.md) - [Packaging decision](docs/packaging-decision.md) - [Compatibility](docs/compatibility.md) - [Migration matrix](docs/migration-matrix.md) - [FAQ](docs/faq.md)

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and [CHANGELOG.md](CHANGELOG.md). Licensed under [MIT](LICENSE); third-party notes in [THIRD_PARTY.md](THIRD_PARTY.md).
