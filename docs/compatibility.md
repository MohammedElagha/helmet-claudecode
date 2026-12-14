# Compatibility (verified claims only)

| Item | Status | Evidence |
|---|---|---|
| Linux (Ubuntu), Python 3, Claude Code 2.1.335 / 2.1.337 | **Verified** | unit tests, installer smoke tests, `claude plugin validate .`, headless `claude --plugin-dir` run |
| OpenCode 2.4.2 (V2 plugin API: `helmet-guard.js`, `.opencode/agents/`, `.agents/skills/`) | **Verified** on Linux | `helmet-guard` loaded in `/plugins`, `helmet-orchestrator` and parallel quality gates executed in live session |
| Google Antigravity CLI (`agy` 1.5.25: `.agents/` & `~/.gemini/config/` agents, skills, `hooks.json`) | **Verified** on Linux | `helmet-workflow` and parallel subagent gates (`code-reviewer`, `security-reviewer`, `functional-tester`) executed in live session |
| OpenAI Codex CLI (0.174.0: `.codex/agents/*.toml`, `.codex/hooks.json`, `.agents/skills/`) | **Verified** on Linux | `codex doctor` clean config load, parallel review and testing subagents executed in live session |
| Multi-agent dynamic detection & format adapters (`scripts/agent_adapters.py`, `guard.py`, `context_monitor.py`) | **Verified** | 48 unit tests (`tests/test_multi_agent.py`), `tools/validate.py`, `tools/scan.py` |
| Script install + `claude --agent helmet-orchestrator` | **Verified** (spawnable agent list) on Linux | headless run |
| Plugin install via `--plugin-dir` | **Verified** on Linux | headless run |
| Plugin install via marketplace from GitHub | **Not verified** | requires the published repository |
| macOS, Windows | Unit tests, repository validation and scan **passed in GitHub Actions** (macos-latest, windows-latest; Python 3.9 and 3.12); not manually tried by the author, and hook behavior inside live sessions is unobserved there | CI run on commit 5577b07 |
| Python 3.8 | Declared minimum; **not tested** | CI covers 3.9 and 3.12 (Ubuntu 22.04, macOS, Windows) |
| Status line, guard behavior inside a live multi-agent session | Unit-tested; **not observed end-to-end** | tests/test_guard.py |
| Profiles other than Laravel | Detection tested on minimal fixtures only | tests/test_detect.py |
| Perf: k6, Playwright, resource sampling | Scripts present; k6/Playwright paths **not exercised** in this repository's tests | - |
| Perf: Laravel DB adapters | Syntax-checked (`php -l`); ran only in the original project's isolated environment | - |
| Automation modules (`scripts/auto_*.py`, `automation.py`) | Unit-tested on Linux with temporary Git repositories, local HTTP stubs and the guard hook protocol; macOS and Windows covered by CI | tests/test_automation.py |
| Automation enforcement inside live Claude Code, Codex, Antigravity and OpenCode sessions | **Not observed.** The hosts reuse the guard wiring listed above; the new checks running through it are unit-tested only | - |
| Post-edit rule hook | Registered for Claude Code and Codex only when you opt in; **not observed live** | tests/test_automation.py (hook protocol) |
| Deploy/ops against real servers, cloud providers or CI systems | **Not verified**: local stubs only; `templates/ci/*.yml` are unverified templates | - |