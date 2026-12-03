# Go profile

## Review traps
- Ignored errors; `defer` in loops; goroutine leaks (no cancellation/`context`); data races on shared maps/slices.
- `http.Client` without timeouts; unbounded request bodies; missing `rows.Close()`/`resp.Body.Close()`.
- SQL built with `fmt.Sprintf`; use placeholders.
- Interfaces defined at the consumer; avoid over-abstraction.

## Testing
`go test ./...`; add `-race` when the project's CI does. Table-driven tests are the idiom. `go vet ./...` is the baseline static check.

## Performance
`pprof` or benchmarks are the project's call; Helmet's load/latency tools measure from the outside. Sample the service binary name by adding it to `processes` in `perf.config.json`.
