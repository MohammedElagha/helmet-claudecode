# Automation guide

Helmet 1.1 adds six **optional, individually switchable** automation modules on top of the existing agents, skills, guard and installer. They are plain Python (standard library) scripts in `scripts/`, driven by an `automation` block in `helmet.json`. **Everything is off until you enable it**; a project without the block behaves exactly like Helmet 1.0.

| Module | Automates | Enforced by |
|---|---|---|
| `rules` | project/architecture/domain/path-specific rules: rule documents, protected and immutable paths, regex checks on added lines | guard hook (edit time), post-edit hook, `rules check` |
| `risk` | LOW/MEDIUM/HIGH/CRITICAL/EXTREME assessment from the real Git diff, policy of required checks, approval threshold | `risk assess`, `gate verify` |
| `approval` | AUTONOMOUS / HUMAN_GUIDED modes, approval requests, review checkpoints, task lock, decision log and memory | guard hook (command gates, task lock), `approval` CLI |
| `workflow` | quality markers bound to the exact revision, skip-if-already-passed, retry budget with no-progress detection, optional branch lifecycle and merge gate | `gate` CLI, guard hook (optional branch protection) |
| `deploy` | config-driven pipeline: readiness, authorization, steps, health check, verification, rollback plan | `deploy` CLI |
| `ops` | environment checks, smoke tests, log analysis, resource snapshots, bottleneck candidates | `ops` CLI |

## What is implemented, what is a template
Honest status, verified against the code and tests in this repository (`tests/test_automation.py`).

| Capability | Status |
|---|---|
| Rules: protected paths, immutable-once-committed paths, added-line regex checks, path-scoped rule documents (`rules list`), post-edit feedback | **Implemented, tested** |
| Risk: five levels, diff-based floor, estimate vs diff (stricter wins), size escalation, per-level policy, configurable approval threshold | **Implemented, tested** |
| Approval: modes, requests with classes, per-gate approvals with TTL, checkpoints and task lock, decision memory, timeout policy | **Implemented, tested** (locally; see limitations) |
| Workflow: quality attestations, revision fingerprint, `should-run` dedupe, attempt budget, `run`, `ready`, optional `start`/`finish` with merge gate | **Implemented, tested** |
| Deploy: dry-run default, authorization, production gating, forbidden patterns, destructive-step approval, health check, release record, rollback (`manual` and `command`) | **Implemented, tested against local stub servers and commands only** |
| Ops: env check, HTTP/command smoke tests, log analysis (error signatures, slow endpoints), CPU/memory/disk snapshot with thresholds, `watch` sampling to a JSONL file | **Implemented, tested**; resource snapshot is Linux-complete, partial elsewhere |
| Staging environment | **Template**: a staging environment is a configured environment (`kind: staging`) that you make production-like; Helmet does not provision infrastructure |
| CI/CD | **Templates** (`templates/ci/*.yml`, `scaffold ci`): not verified against your repository; production approval belongs in your CI's environment protection |
| Monitoring and observability | **Not a platform.** No agent, alerting, tracing or metrics backend. `ops` gives local point-in-time checks; point `smoke` commands at your own monitoring |
| Blue/green, canary, auto-scaling, infrastructure provisioning | **Not implemented** |

Provenance: the rules, risk, approval, quality-gate and deploy ideas were extracted from a private project's shell scripts and generalized (see [migration matrix](migration-matrix.md)). That project had no staging environment, rollback automation or monitoring beyond a post-deploy HTTP/worker check; those parts of Helmet are new and are labeled above.

## Install and activate
```bash
# new install, automation block written with every module OFF
python3 bin/helmet.py install --root /path/to/project --automation
# or write the block and enable modules in one step
python3 bin/helmet.py install --root /path/to/project --automation rules,risk,approval,workflow

# existing Helmet install: safe upgrade (config is merged with a backup, never overwritten)
python3 bin/helmet.py update --root /path/to/project --automation

# afterwards, from the project (runtime copy installed under .claude/helmet/)
python3 .claude/helmet/scripts/automation.py status
python3 .claude/helmet/scripts/automation.py enable rules risk approval workflow
python3 .claude/helmet/scripts/automation.py disable deploy
python3 .claude/helmet/scripts/automation.py validate
python3 .claude/helmet/scripts/automation.py scaffold rules      # starter rule documents, never overwrites
python3 .claude/helmet/scripts/automation.py scaffold ci         # CI workflow templates, never overwrites
```
`python3 bin/helmet.py automation <args>` is the same CLI. Profile suggestions (for example Laravel's immutable migrations and debug-call checks) are merged into the block when it is created. The hook entries (`auto_hook.py post-edit`) are registered only for projects that opt in; the pre-tool checks reuse the existing guard registration. In plugin mode the guard and post-edit hook ship in `hooks/hooks.json` and stay no-ops until you add the block.

Agents use the same tool through the `/helmet-automation` skill (setup and per-task use) and `/helmet-deploy` (deployment and operations, manual only). `helmet-workflow` and the orchestrator follow them for every module that is ON.

## Configuration reference (`helmet.json` -> `automation`)
Unset keys use defaults (`scripts/auto_common.py`). Full example: [examples/automation/helmet.json](../examples/automation/helmet.json).

| Key | Default | Meaning |
|---|---|---|
| `mode` | `AUTONOMOUS` | `AUTONOMOUS` or `HUMAN_GUIDED` (can be switched at runtime with `approval mode set`) |
| `modules.<name>` | all `false` | switch each module |
| `network.allowedHosts` | `localhost, 127.0.0.1, ::1` | the only hosts health checks and smoke tests may contact |
| `rules.dir` | `.claude/rules` | rule documents; `paths:` frontmatter scopes a document |
| `rules.protectedPaths` / `protectedExceptions` | `.env`, `.env.*`, `*.pem`, `id_rsa*` / `.env.example`, `.env.sample` | edits blocked |
| `rules.immutablePaths` | `[]` | globs that may not be edited once they exist on the base ref (for example migrations) |
| `rules.checks[]` | `[]` | `{id, paths, pattern, severity: error\|warn\|approval, message, exceptPaths}` regex on added lines |
| `risk.base` / `risk.exclude` | `main` / docs, `.claude/**`, markdown | diff base; files ignored for risk |
| `risk.useDefaultSignals`, `risk.signals[]` | `true`, `[]` | built-in generic signals (manifests MEDIUM; migrations, auth, payments, CI/infra HIGH) plus yours: `{match: [globs], level, reason}` or `{all: [globs], level, reason}` |
| `risk.size` | 20 files / 400 lines | larger changes bump the level one step (up to CRITICAL) |
| `risk.policy.<LEVEL>` | see below | `{required: [...], optional: [...]}` checks per level |
| `risk.approvalAtOrAbove` | `EXTREME` | levels at or above this need a human |
| `approval.timeoutSeconds` | `3600` | request deadline (no deadline in HUMAN_GUIDED) |
| `approval.onTimeout` | `hold` | `hold` or `reject`; **`proceed` does not exist** |
| `approval.gateAction` | `block` | `block`, or `ask` to use the host's permission prompt (Claude Code `permissionDecision: ask`; not verified live) |
| `approval.useDefaultGates`, `approval.gates[]` | `true`, `[]` | command gates `{id, pattern, class, message}`; defaults cover force push, hard reset, git clean -f, history rewrite, broad recursive delete, drop database |
| `approval.inferFromMemory` | `true` | allow inferred PROCEED for a *reversible, non-production* request with a prior explicit approval |
| `approval.memoryFile` | `.claude/helmet/decisions.md` | decision log (commit it to share precedent) |
| `approval.checkpointAllow` | docs, `.claude/**`, markdown | paths still editable while a checkpoint locks the task |
| `workflow.base` | `main` | base branch |
| `workflow.branching` | disabled | `{enabled, enforce, protected, prefix}`: `gate start/finish`; `enforce` blocks code edits and commits on protected branches |
| `workflow.gate` | project `lint`+`test` | `{useProjectCommands, commands[], conditional[{when, run}]}` executed by `gate run`; strings run in a shell, arrays run as argv |
| `workflow.maxAttempts` | `3` | retry budget per issue key |
| `workflow.sequential` | `performance` | checks that run alone after the parallel group |
| `workflow.optionalSkills` | `{}` | `{check: [skill names]}` third-party skills to prefer when installed; never required |
| `deploy.productionEnabled` | `false` | global switch for `kind: production` |
| `deploy.forbiddenPatterns[]` | `[]` | regexes; a step mentioning one is refused (for example a production database name) |
| `deploy.environments.<name>` | none | `kind`, `authorized`, `requiredEnv`, `requiredTools`, `preflight[]`, `steps[]`, `health`, `verify[]`, `rollback`, `release` |
| `ops.environments.<name>` | none | `requiredEnv`, `requiredTools`, `minDiskFreeGB`, `smoke[]` |
| `ops.logs.<name>` | none | `{path, errorPattern, warnPattern, slowPattern (named groups ms, path), slowMs}` |
| `ops.thresholds` | load 1.5/CPU, memory 90 %, disk 90 %, slow 1000 ms | bottleneck candidate thresholds |

Default per-level policy: LOW none; MEDIUM `functional`, `review`; HIGH those plus `security`, with `e2e`/`performance` optional; CRITICAL and EXTREME require all five. `na` is accepted only for optional checks and needs a stated reason.

## Risk-based automation
1. Before coding, estimate the level (business criticality, software impact, change size).
2. After coding: `risk assess --estimate <LEVEL>` reads the actual diff against `risk.base` plus untracked files. The result is the stricter of estimate and diff floor; `ESCALATED` means run the extra checks.
3. `gate plan <LEVEL>` lists required checks, which can run in parallel and which run alone afterwards.
4. `gate quality <LEVEL> functional=pass review=pass ...`, then `gate verify`: passes only when the marker matches this exact revision (HEAD plus diff plus untracked content), covers the policy and is not below the diff floor.

```text
$ python3 .claude/helmet/scripts/automation.py risk assess --estimate LOW
RISK=HIGH
- source change
- schema or migration change (db/migrations/001.sql)
- authentication or authorization (app/auth/Login.php)
- ESCALATED: diff floor HIGH is above the estimate LOW; run the extra checks
required checks: functional, review, security | optional (na allowed with a reason): e2e, performance | human approval: no
```
The quality marker is an attestation by the orchestrating agent, not proof. CI stays the authority.

## Human-in-the-loop
- **AUTONOMOUS** (default): no questions below the threshold. Only a gated command, or a level at or above `risk.approvalAtOrAbove`, needs a human.
- **HUMAN_GUIDED** (on explicit request): `approval mode set human_guided`; one task at a time; after each, `approval checkpoint <n> "<title>"` locks code edits (task lock, enforced by the guard) until `approval decide <id> approved|rejected|modified`.
- Flow for a gated action: `approval request <key> "<what/why>" [--class reversible|irreversible|production]` -> tell the human -> `approval wait <id>` (background) -> `approval decide <id> ...`. Approvals are bound to the key (gate id or `deploy:<env>`) and expire after the TTL.
- **A timeout is never consent.** `approval resolve <id>` after the deadline returns HOLD (default) or REJECTED. Only a `reversible`, non-`production` request with a prior *explicit* approval of the same key in `decisions.md` may be inferred PROCEED; irreversible and production requests never are; a prior explicit rejection is honored.
- Decision log: every `decide` appends `date | explicit|inferred | decision | key: text` to `approval.memoryFile`; `approval memory <keyword>` queries it.

## Workflow automation
Parallel execution and conditional stages are decided by the orchestrator using `gate plan` (independent checks in one message, `performance` alone afterwards, optional checks `na` with a reason). To avoid waste and loops: `gate should-run <check>` skips a check that already passed on this exact revision; `gate attempt <issue> --signature "<failure>"` counts fix rounds and returns exit 4 when the budget (`workflow.maxAttempts`) is spent or the same failure repeats, which means stop and escalate with evidence. Optional branch lifecycle (`workflow.branching.enabled`): `gate start <name>` creates `feature/<name>` from the base, `gate finish` runs rules, gate commands and `gate verify`, then merges `--no-ff`. Helmet never pushes.

## Deployment, staging and operations
```jsonc
"deploy": { "productionEnabled": false, "forbiddenPatterns": ["prod_db"],
  "environments": {
    "staging": { "kind": "staging", "authorized": true, "requiredEnv": ["DEPLOY_TOKEN"],
      "steps": [{ "name": "build", "run": "make build" }, { "name": "release", "run": "make deploy-staging" }],
      "health": { "url": "http://127.0.0.1:8081/health", "expectStatus": 200, "retries": 5, "intervalSeconds": 3 },
      "verify": ["make smoke"], "rollback": { "strategy": "command", "commands": ["make rollback REL={previous}"] } },
    "production": { "kind": "production", "authorized": false, "steps": ["make deploy-prod"],
      "rollback": { "strategy": "manual", "instructions": "Re-run the previous release job in CI." } } } }
```
```bash
automation.py deploy plan staging                       # dry-run: readiness, authorization, steps (no side effects)
automation.py deploy run staging --execute             # preflight, steps, health, verify, release record
automation.py deploy health staging
automation.py deploy rollback staging [--execute]      # plan by default; {previous} = previous recorded release
automation.py ops env-check staging && automation.py ops smoke staging
automation.py ops logs ./app.log --tail 500            # error signatures (ids normalized), slow endpoints
automation.py ops resources                            # BOTTLENECK? lines when a threshold is exceeded
automation.py ops watch staging --count 5 --interval 30
```
Real execution requires **all** of: `--execute`; `authorized: true` on the environment (set by a human in `helmet.json`; the default scaffold leaves it unset); passing readiness (clean tracked tree, plus a verified quality gate when the `workflow` module is ON; `--skip-ready` is ignored for production); no forbidden pattern in any command; approval for any step matching an approval gate or marked `"destructive": true`; and for `kind: production` also `deploy.productionEnabled: true` plus a fresh human approval of key `deploy:<env>` (class production). A production rollback needs `rollback:<env>`. Failed deploys print the rollback plan; automatic rollback runs only when `rollback.auto` is true and the same authorization holds. Health and smoke checks contact only `network.allowedHosts`. Commands are strings (shell) or arrays (argv); secrets are checked by name only and never printed.

## Hooks and host support
| Host | Pre-tool enforcement (rules, approval gates, task lock, branch policy) | Post-edit rule feedback |
|---|---|---|
| Claude Code | yes, via the existing guard hook | yes (`auto_hook.py post-edit`) |
| Codex | yes, via the guard hook entry in `.codex/hooks.json` | yes (entry added when you opt in) |
| Antigravity | yes, via the guard hook group (JSON allow/deny) | no |
| OpenCode | yes, via the guard plugin | no |

These integrations reuse the host wiring added in 1.0.x and are unit-tested at the hook-protocol level only; the guard hook wiring itself is the one described in [compatibility](compatibility.md), but **the new automation checks running through it have not been observed in a live session of any host.** Everywhere, the CLI works the same and `--agents-md` writes an `AGENTS.md` block telling agents to use it. Where a host runs no hooks, the policies are instructions the agent must follow, not enforcement.

## Limitations
- Hooks are a safety net, not a sandbox. Shell-level obfuscation can evade command-pattern gates, and an agent could in principle run `approval decide` itself; Helmet cannot tell a human reply from an agent's claim. For hard guarantees add host permission rules (for example Claude Code `permissions.ask`/`deny` on deploy commands) and CI environment protection with required reviewers.
- Risk levels come from path and size signals plus the agent's own estimate; tune `risk.signals` for your domain.
- Resource snapshots use `/proc/meminfo` and `os.getloadavg` (Linux and macOS load; memory is Linux only). Log analysis is regex-based.
- Deploy and ops were exercised only against local stubs. Run `deploy plan` and a staging dry run in your environment before trusting a pipeline.

## Semantic risk (1.1.1)
Besides paths, `risk assess` scans the added and removed diff lines (untracked files included) for behavior signals: rate limiting, authorization checks, auth/hashing/tokens, transactions and locking, raw SQL, destructive operations, command execution, unescaped output and hard-coded credentials (HIGH). Changes limited to comments, whitespace or plain template text are LOW. Tune with `risk.semantic` (`enabled`, `useDefaults`, `signals: [{pattern, level, reason, files}]`) and `risk.lowPatterns` (globs treated as cosmetic). Limits: regex heuristics, not data-flow analysis; add project signals for domain-specific code (stock, pricing).

## Subagent guard (1.1.1)
Reviewers (`helmet-code-reviewer`, `helmet-security-reviewer`) may run the configured `guard.testCommands` as evidence; the performance tester may also run them. Plain `a && b`, `a; b` and `a | head|tail|wc|grep|cut|nl` chains are allowed when every part is individually allowlisted. Redirects, substitution, variables, background jobs and any other pipe target stay blocked; write scopes are unchanged.
