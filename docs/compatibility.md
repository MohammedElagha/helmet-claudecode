# Compatibility (verified claims only)

| Item | Status | Evidence |
|---|---|---|
| Linux (Ubuntu), Python 3, Claude Code 2.1.335 | **Verified** by the author | unit tests, installer smoke tests on minimal projects, `claude plugin validate .`, headless `claude --plugin-dir` run listing the skills and the orchestrator's spawnable agents |
| Script install + `claude --agent helmet-orchestrator` | **Verified** (spawnable agent list) on Linux | headless run |
| Plugin install via `--plugin-dir` | **Verified** on Linux | headless run |
| Plugin install via marketplace from GitHub | **Not verified** | requires the published repository |
| macOS, Windows | Unit tests, repository validation and scan **passed in GitHub Actions** (macos-latest, windows-latest; Python 3.9 and 3.12); not manually tried by the author, and hook behavior inside live Claude Code sessions is unobserved there | CI run on commit 5577b07 |
| Python 3.8 | Declared minimum; **not tested** | CI covers 3.9 and 3.12 (Ubuntu 22.04, macOS, Windows) |
| Status line, guard behavior inside a live multi-agent session | Unit-tested; **not observed end-to-end** | tests/test_guard.py |
| Profiles other than Laravel | Detection tested on minimal fixtures only | tests/test_detect.py |
| Perf: k6, Playwright, resource sampling | Scripts present; k6/Playwright paths **not exercised** in this repository's tests | - |
| Perf: Laravel DB adapters | Syntax-checked (`php -l`); ran only in the original project's isolated environment | - |

Helmet claims nothing about other tools or Claude Code versions.
