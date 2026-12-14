---
name: helmet-deploy
description: Config-driven deployment, staging verification and operations checks - dry-run plan, readiness, health check, smoke tests, log and resource analysis, rollback plan. Real deployments need explicit authorization and, for production, a fresh human approval. Use only when the user runs /helmet-deploy or explicitly asks to deploy, verify staging, or analyze logs/resources.
user-invocable: true
disable-model-invocation: true
argument-hint: "<plan|run|health|rollback|smoke|logs|resources> <environment> [--execute]"
---

# Helmet deploy and operations

Task: $ARGUMENTS

Explicit invocation of this skill authorizes **planning and read-only checks**. It does **not** authorize a real deployment: that needs the user's explicit instruction for that environment in this conversation, `authorized: true` on the environment in `helmet.json` (a human decision), and for `kind: production` also `deploy.productionEnabled: true` and a fresh approval. Never edit those settings yourself.

Tool: `python3 .claude/helmet/scripts/automation.py deploy|ops ...` (modules `deploy` / `ops` must be ON; see `helmet-automation`).

## Flow
1. **Plan (default, no side effects):** `deploy plan <env>` prints readiness problems, authorization state, steps, health URL and rollback strategy. Read it to the user. Stop here unless they asked to execute.
2. **Readiness:** the workflow gate must be verified for the current revision (`gate verify`), the tree clean, no pending approvals. Fix and re-check (max 3 attempts); never use `--skip-ready` for production.
3. **Approval (production, or any step matching an approval gate or marked `destructive`):** `approval request deploy:<env> "<release, what changes, rollback>" --class production`; ask the user; wait; record only their real answer. Timeout or silence = HOLD: do not deploy, report it.
4. **Execute:** `deploy run <env> --execute`. It runs preflight, steps, health check and verify commands and records the release. Never edit steps on the fly; never touch resources outside the configured environment.
5. **On failure:** stop. The tool prints the rollback plan; `deploy rollback <env>` is a dry-run, `--execute` runs it (production rollback needs `rollback:<env>` approval). Report the exact failing step and output; do not retry blindly.
6. **After deploy:** `deploy health <env>`, `ops smoke <env>`, `ops logs <name|path> --tail 500`, `ops resources`. Treat `BOTTLENECK?` lines and repeated error signatures as findings to report, not facts about root cause.

## Staging
A staging environment is just another configured environment (`kind: staging`) that should mirror production (same steps, config shape and data schema, not production data). Run `ops env-check <env>` then `ops smoke <env>`; promote only after both pass.

## Never
Deploy to production on a timeout, inferred approval or your own judgment; load-test or scan anything outside configured allowed hosts; print secrets or environment values (names only); run destructive database commands without their gate approval; claim a deploy, health check or smoke test passed when it was only planned.
Report: environment, release id, steps run, health/smoke results (real output), anything skipped or held and why.
