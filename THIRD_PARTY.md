# Third-party notices

Helmet bundles **no** third-party code or binaries. It can drive these optional tools if you install them yourself:

| Tool | Used by | License | Notes |
|---|---|---|---|
| [k6](https://github.com/grafana/k6) | `perf/load.py`, `perf/k6-stage.js` | AGPL-3.0 | Not bundled or redistributed; Helmet only invokes a binary you installed. Review the license for your use. |
| [Playwright](https://github.com/microsoft/playwright) | `perf/bench.mjs` | Apache-2.0 | Installed by you via `npm`; see `perf/package.json`. |
| Node.js, PHP, Python | runtimes | various | Not bundled. |

The Python standard library is the only dependency of Helmet's own scripts.
