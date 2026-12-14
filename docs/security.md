# Security and privacy model

## Data handling
- Helmet sends no telemetry and makes **no network calls of its own**. The installer, hooks and perf scripts use only local files; perf load scripts contact only the base URL you configure, and the optional deploy/ops health and smoke checks contact only hosts in `automation.network.allowedHosts` (default: localhost).
- Nothing in this repository requires or stores credentials or tokens. State written at runtime lives in `.claude/helmet/state/` (git-ignore it) and holds token counts and session ids, not prompts.
- `tools/scan.py` scans the repository for secret patterns and private references; CI runs it.

## Installer protections
- Dry-run mode; manifest with sha256; modified or unmanaged files are skipped unless `--force`, which backs them up first.
- Global scope (`~/.claude`) is refused without `--approve-global`.
- `settings.json` is backed up before a merge; invalid JSON is never rewritten.
- Uninstall removes only unmodified files recorded in the manifest.

## What the guard enforces
It restricts Bash commands and write paths of Helmet subagents by role (see [hooks](hooks.md)). It does **not**:
- sandbox the process or network, or restrict tools other than Bash/Edit/Write/MultiEdit/NotebookEdit;
- apply to the main thread or non-Helmet agents;
- parse arbitrary shell; it rejects operators and uses allowlists instead;
- protect against a malicious allowlisted command (for example a test runner executing hostile test code).

Agents also have `tools:` allowlists in their frontmatter, which Claude Code enforces.

## Automation safety
- Every automation module is off until enabled; deploy commands are dry-run unless `--execute` is given.
- Real deployments need `authorized: true` on the environment (a human edit of `helmet.json`); production also needs `deploy.productionEnabled` and a fresh, key-bound human approval. An approval timeout yields HOLD or REJECTED, never approval; irreversible and production requests are never inferred from precedent.
- `deploy.forbiddenPatterns` refuses steps that mention protected resources; secrets are checked by variable name only and never printed.
- Limits: command-pattern gates are a safety net and can be evaded by shell indirection; Helmet cannot distinguish a human's reply from an agent's claim that a human replied. Use host permission rules (for example Claude Code `permissions.ask`/`deny`) and CI environment protection for hard guarantees.

## Performance testing safety
Perf tooling targets `http://127.0.0.1:8080` by default and refuses non-local base URLs unless `authorizedRemote` is `true`. The Laravel database adapters refuse to boot unless `PERF_ISOLATED=1` (or `PERF_ALLOW_REMOTE_DB=1`). Do not load-test production or third-party systems, or live payment flows, without explicit authorization. The 1 000 RPS stage is an optional, configurable target, not a requirement.

## Reporting
See [SECURITY.md](../SECURITY.md).
