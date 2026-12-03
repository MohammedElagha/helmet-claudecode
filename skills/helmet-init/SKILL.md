---
name: helmet-init
description: Detects the project's stack and conventions without inventing anything, then proposes and writes a minimal .claude/helmet.json (and optionally a CLAUDE.md block and docs skeletons). Use once per project, after installing Helmet, or when the stack changes.
user-invocable: true
disable-model-invocation: true
argument-hint: "[--dry-run]"
---

# Helmet init

Goal: a small, accurate `.claude/helmet.json`. Detect facts; never guess.

1. Run detection (read-only): `python3 .claude/helmet/bin/helmet.py detect --json` for a script install, or `python3 "${CLAUDE_PLUGIN_ROOT}/bin/helmet.py" detect --json` with the plugin.
2. Show the user the result: languages, frameworks, databases, test/lint/build commands found in manifests, existing docs, and what was **not** detected.
3. Ask (AskUserQuestion) only about things that change behavior and could not be detected: the test command, whether performance testing should be enabled, and the safe local base URL for perf runs.
4. Write config with `helmet.py init` (add `--dry-run` first when the user passed it). It creates `.claude/helmet.json`, merges settings hooks only if the user approved, and never overwrites existing files without a backup.
5. Offer, do not force: a `CLAUDE.md` block (`helmet.py init --claude-md`) and docs skeletons from `templates/docs/` for files that do not exist.
6. Report what was written, what stayed unknown, and the next step (`/helmet-workflow <task>`).

Rules: no network calls, no dependency installs, no telemetry. Unknown stays `null` in the config.
