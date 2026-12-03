# Performance testing reference

## Metrics (what each tool actually measures)
- **http_latency.py** - sequential requests, client-observed latency p50/p95/p99 and error count. Low rate; not a capacity test.
- **load.py + k6-stage.js** - open-model constant-arrival-rate stages with a warm-up window excluded from results. Reports achieved RPS vs target, p95/p99, error rate, and flags **generator saturation** (dropped iterations / generator CPU) because then the numbers describe the generator, not the app.
- **resources.py** - per-process-group CPU% and RSS sampled each second via `ps`; application processes only, not whole-host memory. Not available on Windows.
- **bench.mjs** - headless Chromium via Playwright/CDP: TTFB, FCP, LCP, CLS, long tasks, JS heap, transferred assets. Lab data, not real-user data.
- **Stack adapters** - query count, duplicate queries, N+1 suspicion, EXPLAIN plans, DB connect latency. See each profile.

## Scoring (score.py)
`metrics.json` is a flat map such as `{"load.p95Ms": 180, "load.errorRate": 0.001}`. `budgets.json` defines per-metric `budget` (full marks) and `fail` (zero) with linear scoring in between (`higher_is_better` flips direction), category `weights`, and a `critical` list. The overall score is the weighted mean of the categories that have measurements. **Coverage** is the weighted share of metrics actually measured; **confidence** is High (>= 90%), Medium (>= 60%) or Low. Verdict: coverage < 60% => INCONCLUSIVE; a breached critical metric or score < 50 => FAIL; score < 80 or any metric missing => WARNING; else PASS. The shipped budgets are placeholders (including the 1,000 RPS `maxSustainableRps` target): replace them with the project's own SLOs before running.

## Load safety
Warm-up first; stages ascend; abort when error rate or p95 exceed `abort` thresholds; one stage at a time. Remote/production targets are refused unless the user sets `authorizedRemote: true`.

## Reporting
Use `report-template.md`. Always include an environment block (hardware, runtime versions, dataset size, config) and a NOT MEASURED list.
