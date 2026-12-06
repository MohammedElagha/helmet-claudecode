<p align="center"><img src="assets/banner.svg" alt="Helmet for Claude Code" width="720"></p>

# Helmet for Claude Code (Multi-Agent)

**Ship faster. Stay secure. Engineer better.**

Helmet is an open-source multi-agent engineering toolkit for [Claude Code](https://claude.com/claude-code), **OpenCode (2.x)**, **Google Antigravity (`agy`)**, and **OpenAI Codex**: a set of agents, skills and optional hooks/plugins that add risk-based, parallel quality gates (code review, security review, functional testing, performance testing, documentation sync) to any project. It is stack-neutral; technology knowledge lives in optional profiles.

[![CI](https://github.com/MohammedElagha/helmet-claudecode/actions/workflows/ci.yml/badge.svg)](https://github.com/MohammedElagha/helmet-claudecode/actions/workflows/ci.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Contents
[What you get](#what-you-get) - [Quick start](#quick-start) - [How it works](#how-it-works) - [Commands](#commands) - [Configuration](#configuration) - [Safety and privacy](#safety-and-privacy) - [Compatibility](#compatibility) - [Documentation](#documentation) - [Contributing](#contributing)

## What you get
| Layer | Contents |
|---|---|
| Agents (8) | orchestrator, implementer, code reviewer, security reviewer, functional tester, performance tester, docs updater, debugger |
| Skills (11) | init, standards, fast-development, workflow, code/security review, functional/performance testing, debug, docs update, context |
| Profiles (12) | laravel, node-ts, nestjs, python, go, java, dotnet, frontend, sql, nosql, microservices, commerce |
| Hooks (optional) | subagent guard, context monitor, status line (Claude Code `settings.json`, OpenCode V2 `helmet-guard.js`, Antigravity `.agents/hooks.json`, Codex `.codex/hooks.json`) |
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
Details: [workflow](docs/workflow.md), [architecture](docs/architecture.md).

## Commands
All verified on Linux with Python 3.

| Command | Does |
|---|---|
| `python3 bin/helmet.py detect [--json]` | read-only detection of agents (`claude`, `opencode`, `agy`, `codex`), stack, commands and docs |
| `python3 bin/helmet.py init [--agents ...]` | write `helmet.json` (`.claude/helmet.json` or `.helmet/helmet.json`) + runtime files from detection |
| `python3 bin/helmet.py install [--agents auto\|all\|list] [--dry-run] [--force] [--components ...] [--profiles ...] [--statusline] [--claude-md] [--agents-md]` | install for detected or specified agents |
| `python3 bin/helmet.py update` / `uninstall [--purge]` | update / remove Helmet-owned files |
| `python3 bin/helmet.py validate` / `doctor` / `version` | check / diagnose / print version |
| `python3 -m unittest discover -s tests` | run the repository's tests |
| `python3 tools/validate.py` / `python3 tools/scan.py` | repository checks / secrets and privacy scan |
| `python3 tools/build_zip.py` | build `dist/helmet-claudecode-<version>.zip` from tracked files |

Full flag reference: [installation](docs/installation.md). The installer never overwrites modified or unmanaged files without `--force` (which backs them up first), merges hook configs safely with backups, and refuses `--scope global` without `--approve-global`.

## Configuration
Project facts live in `.claude/helmet.json` (when Claude Code is enabled) or `.helmet/helmet.json` (for OpenCode/Antigravity/Codex-only installs): commands, docs paths, risk patterns, guard allowlists, context thresholds. Unknown values stay `null`; Helmet does not guess. See [configuration](docs/configuration.md) and [examples](examples/).

## Safety and privacy
No telemetry, no network calls from Helmet itself, no credentials stored. Performance tooling targets localhost by default; load testing anything else needs explicit authorization, and the 1 000 RPS stage is an optional, configurable target. The guard is a safety net, not a sandbox. Read [docs/security.md](docs/security.md).

## Compatibility
Verified on Linux with **Claude Code (2.1.335 / 2.1.337)**, **OpenCode (2.4.2, V2 plugin API)**, **Google Antigravity CLI (`agy` 1.5.25)**, and **OpenAI Codex CLI (0.174.0)**: 48 unit tests, `tools/validate.py`, `tools/scan.py`, `claude plugin validate`, and live multi-agent sessions running parallel quality gates. macOS and Windows pass the unit tests, validation and scan in GitHub Actions but were not tried manually by the author. Details and gaps: [docs/compatibility.md](docs/compatibility.md).

## Documentation
[Getting started](docs/getting-started.md) - [Installation](docs/installation.md) - [Configuration](docs/configuration.md) - [Architecture](docs/architecture.md) - [Agents](docs/agents.md) - [Skills](docs/skills.md) - [Workflow](docs/workflow.md) - [Hooks](docs/hooks.md) - [Context monitor](docs/context-monitor.md) - [Profiles](docs/profiles.md) - [Performance testing](docs/performance-testing.md) - [Security](docs/security.md) - [Troubleshooting](docs/troubleshooting.md) - [Packaging decision](docs/packaging-decision.md) - [Compatibility](docs/compatibility.md) - [Migration matrix](docs/migration-matrix.md) - [FAQ](docs/faq.md)

## Contributing
See [CONTRIBUTING.md](CONTRIBUTING.md), [SECURITY.md](SECURITY.md) and [CHANGELOG.md](CHANGELOG.md). Licensed under [MIT](LICENSE); third-party notes in [THIRD_PARTY.md](THIRD_PARTY.md).
