# Node.js / TypeScript profile

Detect the package manager from the lockfile (`package-lock.json` npm, `pnpm-lock.yaml` pnpm, `yarn.lock` yarn, `bun.lockb` bun). Read `scripts` in `package.json` for the real commands.

## Review traps
- Unhandled promise rejections, missing `await`, swallowed errors in async handlers.
- `any` and unchecked casts at trust boundaries; validate external input with a schema library already used by the project.
- Prototype pollution via unsafe merges; `eval`/`new Function`; shell commands built from input (`child_process`).
- Blocking the event loop (sync fs, heavy CPU, large JSON parsing) on request paths.
- Dependency hygiene: lockfile committed, no wildcard versions for security-critical packages.

## Testing
Use the framework the project already uses (Jest, Vitest, node:test). Mock network/third-party services; use an isolated test data store.

## Performance
Measure with `http_latency.py` / `load.py`; sample the `node` process with `resources.py`. Look for event-loop delay and heap growth.
