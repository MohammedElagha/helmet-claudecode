# Technology profiles

A profile is a folder `profiles/<name>/` with `profile.json` and `reference.md`. Profiles never change core behavior; they supply detection rules, suggested commands/guard entries/risk patterns and short stack notes.

Included: `laravel`, `node-ts`, `nestjs`, `python`, `go`, `java`, `dotnet`, `frontend`, `sql`, `nosql`, `microservices`, `commerce`.

Compatibility note: profiles are heuristics derived from manifest files. Only the Laravel profile has been exercised against a real project by the author; the others are covered by detection unit tests on minimal fixtures.

## profile.json
```json
{ "name": "go", "kind": "language", "title": "Go",
  "detect": { "files": ["go.mod"], "text": [{ "file": "package.json", "pattern": "\"react\"" }] },
  "suggested": { "commands": { "test": "go test ./..." },
                 "guard": { "readonlyCommands": [], "testCommands": ["go test"], "perfCommands": [] },
                 "riskHighPatterns": ["**/auth/**"] } }
```
Profiles may also carry `suggested.automation` (merged into the `automation` block when it is created): `immutablePaths`, `rulesChecks`, `approvalGates`, `riskSignals`, `gateConditional`. Included today: `laravel` (immutable migrations, debug-call / empty `$guarded` / unescaped Blade checks, destructive artisan gate, route and authorization signals, frontend build condition), `commerce` (stock and order signals) and `sql` (immutable migrations, truncate and ORM-reset gates).

Detection walks at most three directory levels. Commands are only suggested from evidence (for example `package.json` scripts and the lockfile's package manager); otherwise they stay `null`.

## Adding a profile
Copy an existing folder, adjust the rules, add a fixture test in `tests/test_detect.py`, and open a pull request (see [CONTRIBUTING](../CONTRIBUTING.md)).
