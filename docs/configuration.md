# Configuration: `.claude/helmet.json`

Created by `helmet init`/`install`; never overwritten afterwards. Unknown facts are `null`, not guessed.

```jsonc
{
  "schema": 1,
  "helmetVersion": "1.0.0",
  "profiles": ["node-ts"],
  "commands": { "test": "npm test", "lint": null, "build": null, "format": null, "dev": null },
  "docs": { "dir": "docs", "features": "docs/FEATURES.md", "architecture": "docs/ARCHITECTURE.md",
            "gotchas": "docs/GOTCHAS.md", "api": "docs/API.md", "database": "docs/DATABASE.md", "testing": "docs/TESTING.md" },
  "risk": { "highPatterns": ["**/auth/**", "**/middleware/**", "**/migrations/**"] },
  "guard": { "readonlyCommands": [], "testCommands": [], "perfCommands": [], "scopes": {} },
  "context": { "enabled": true },
  "perf": { "enabled": false, "config": ".claude/helmet/perf/perf.config.json" }
}
```

| Key | Used by | Notes |
|---|---|---|
| `commands.*` | all skills/agents | The only commands agents should run for test/lint/build. `null` means "ask, do not invent". |
| `docs.*` | docs-updater, workflow | Paths of the documentation set. Missing files are created from templates only when you ask. |
| `risk.highPatterns` | workflow | Globs that raise a change to high risk. |
| `guard.readonlyCommands` | guard | Extra commands read-only agents may run (exact match or prefix with arguments, no shell operators). |
| `guard.testCommands` | guard | Commands the functional tester may run. |
| `guard.perfCommands` | guard | Commands the performance tester may run. |
| `guard.scopes.docs/tests/perf` | guard | Replace the default writable globs for that role. |
| `context.*` | context monitor | See [context-monitor](context-monitor.md). |
| `automation.*` | automation modules | Optional; every module is off by default. See [automation](automation.md#configuration-reference-helmetjson---automation) and [examples/automation](../examples/automation/helmet.json). `risk.highPatterns` above is still honored as a HIGH signal. |

Globs: `*` within a path segment, `**` across segments.
