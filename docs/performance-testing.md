# Performance testing

Only real measurements are reported; missing measurements are shown as missing.

## Components (`perf/`)
| File | Role |
|---|---|
| `perf.config.json` | base URL, pages, load endpoints, stages, durations, abort limits, `authorizedRemote` |
| `http_latency.py` | HTTP latency percentiles (stdlib) |
| `resources.py` | CPU/RAM of named processes (reads `/proc` on Linux; other platforms unverified) |
| `load.py` + `k6-stage.js` | staged load via k6 if you have it installed (k6 is AGPL and not bundled) |
| `bench.mjs` + `package.json` | optional Playwright browser lab metrics (Node; Playwright is Apache-2.0, installed by you) |
| `e2e.mjs` | real-browser E2E flows from `perf.config.json -> e2e.flows` or a flows file: per-step timing, console errors, failed requests; exit 1 on failure; `PERF_BROWSER_CHANNEL=chrome` reuses system Chrome |
| `collect.py` | merges the newest measured browser/profile results into `metrics.json` for `score.py`; unmeasured metrics stay absent |
| `budgets.json` + `score.py` | budgets, weights, 0-100 score, verdict |
| `report-template.md` | report skeleton for `docs/performance/` |
| `profiles/laravel/perf/*.php` | optional DB statistics and request profiling for Laravel, isolated DB only |

## Scoring (`score.py`)
Each metric has a budget and a fail limit; categories are weighted; some metrics are critical. Verdict: coverage under 60% -> INCONCLUSIVE; a failed critical metric or score under 50 -> FAIL; score under 80 or missing metrics -> WARNING; otherwise PASS. Confidence: High at 90%+ coverage, Medium at 60%+, otherwise Low. Edit `budgets.json` to your own targets; the shipped `maxSustainableRps` of 1 000 is a placeholder.

## Tiers and authorization
Quick, standard and full tiers are described in `skills/helmet-performance-testing/reference.md`. Load stages above what your machine and environment can safely absorb require your explicit approval; the agent must ask first.
