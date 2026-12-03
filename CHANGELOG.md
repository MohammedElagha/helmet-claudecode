# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses [Semantic Versioning](https://semver.org/).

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
