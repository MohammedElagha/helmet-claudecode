---
name: helmet-performance-testing
description: Measured (never estimated) performance testing: HTTP latency, backend CPU/RAM, DB profiling, browser lab metrics, real-browser E2E, optional k6 load; scored against budgets.
user-invocable: true
argument-hint: "<feature/pages> [tier: quick|standard|full]"
---

# Performance testing

Target: $ARGUMENTS. Principle: **measure first, optimize only what matters, verify with evidence.** Never modify application code. Detailed metric definitions and scoring: `reference.md` in this skill folder (read for standard/full).

Runtime lives in `.claude/helmet/perf/` (copied by the installer; with the plugin, `helmet.py init --perf` copies it). Config: `.claude/helmet/perf/perf.config.json`; budgets: `budgets.json`. Output goes to `.claude/helmet/perf-out/` (git-ignored).

## Tiers (pick the smallest sufficient)
| Tier | When | Run |
|---|---|---|
| none | trivial UI/text/docs | skip, say why |
| quick | queries, listings, assets | `http_latency.py` + the stack adapter's DB profile (if the profile has one) |
| standard | new/changed user-facing or server feature | quick + `bench.mjs` (browser, optional) + resource sampling |
| full | high-risk feature or user request | standard + `load.py` |

## Commands (from the project root)
```bash
python3 .claude/helmet/perf/http_latency.py 50 /path ...      # sequential p50/p95/p99, low rate, stdlib only
python3 .claude/helmet/perf/resources.py out.csv 60           # CPU/RSS per process group (Linux/macOS)
python3 .claude/helmet/perf/load.py [rps ...]                 # progressive k6 stages; needs k6; local only by default
node .claude/helmet/perf/bench.mjs 5 /path                    # Playwright+CDP browser metrics; needs Node + Playwright
node .claude/helmet/perf/e2e.mjs flows.json                  # real-browser E2E flows (pass/fail, step timings, console errors, 4xx/5xx)
PERF_ISOLATED=1 php .claude/helmet/profiles/laravel/perf/profile-request.php /uri   # per-request queries, duplicates, N+1, plans (writes perf-out/profile-*.json)
python3 .claude/helmet/perf/collect.py                         # merge MEASURED results into perf-out/metrics.json (nothing estimated)
python3 .claude/helmet/perf/score.py .claude/helmet/perf-out/metrics.json   # score vs budgets.json
# No Playwright browser download? set PERF_BROWSER_CHANNEL=chrome (system Chrome) or PERF_BROWSER_PATH; playwright-core also works.
```
Stack adapters (for example `.claude/helmet/profiles/laravel/perf/`) add DB/query profiling; see the profile's `reference.md`. Missing tool (k6, Playwright, adapter) = **NOT MEASURED**; never install system tools yourself - tell the user how.

## Rules
1. Define budgets first (`budgets.json` or project SLOs); do not tune them after seeing results.
2. Only real measurements. Anything not run is `NOT MEASURED` with a reason, and coverage reflects it. The 1,000 RPS stage is an **optional configurable target** (`stages` in config), not a requirement.
3. Safety: local/isolated targets, synthetic data, no live payments/email/SMS, auth stays on. Remote targets, production data, or rates above the configured ceiling require explicit user approval, a test window and stop conditions (`authorizedRemote: true` set by the user). Never put credentials in files; use `PERF_AUTH_HEADER` in the environment.
4. Do not run concurrently with tests or other agents on the same host. Repeat runs (>= 5 for browser), separate cold vs warm, report noise and load-generator saturation.
5. Baseline comparison only against a real baseline run on the same dataset/config; otherwise compare to budgets with no invented percentages.
6. Findings need evidence: endpoint/file, measured value, verified cause, fix idea (impact marked *estimated*). Do not flag normal layering.
7. Verdict PASS / WARNING / FAIL / INCONCLUSIVE with confidence; a failed critical threshold overrides a high score. Write the report from `.claude/helmet/perf/report-template.md` to `docs/performance/<feature>/report.md`.
