# Performance Report — <feature> (<date>, revision <git short sha + dirty?>)
**Verdict:** PASS|WARNING|FAIL|INCONCLUSIVE · **Score:** NN/100 (browser NN · backend NN · db NN · load NN) · **Coverage:** NN% · **Confidence:** High|Medium|Low (why)
**Environment:** <local isolated / staging>; runtime + version, DB engine, cache/session/queue, web server/workers, dataset size, cores/RAM. **Differences vs production:** …

| Area | Metric | Measured | Budget | Baseline Δ% |
|---|---|---|---|---|
| Browser (lab) | TTFB / FCP / LCP / CLS / long tasks | | | |
| Assets | requests · transfer KB · JS/CSS KB · unused % | | | |
| Backend | request ms · peak mem · CPU (app process) | | | |
| Database | queries · total ms · duplicates · N+1 · plans | | | |
| DB connections / latency | connect ms · select-1 p50/p95/p99 · usage % | | | |
| HTTP latency | p50/p95/p99 per endpoint | | | |
| Load | stage → achieved RPS · p50/p95/p99 · err% · dropped | | | |

**Max verified sustainable RPS:** N (limiting factor) · **Load generator saturated?** yes/no

## Critical bottlenecks / essential improvements
`[P1] file-or-endpoint` — evidence · verified root cause · fix · expected impact (ESTIMATED until retested)

## NOT MEASURED / limitations
