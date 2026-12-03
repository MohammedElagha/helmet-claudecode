---
name: helmet-context
description: How to respond to [helmet:context] notices from the context monitor - active-context thresholds, the one-time CRITICAL question, handoff notes, and what never to do. Use when a context notice appears or the user asks about context usage.
user-invocable: true
---

# Context management

The monitor measures **active context** (the size of the current prompt context), not cumulative tokens billed, not system RAM, and not project knowledge on disk. Thresholds default to 100k / 120k / 140k / 150k and scale down automatically for smaller windows; override them in `.claude/helmet.json` -> `context`. State is per session; each level warns once per compaction cycle.

| Notice | You do |
|---|---|
| warn | read less; prefer targeted searches over whole files |
| compact | at a natural break, tell the user once that `/compact` is advisable |
| critical | finish the current atomic step, then ask the user ONCE via AskUserQuestion with the four options in the notice |
| max | one line; do not re-ask if the user already chose to continue |

Never run `/compact` or `/clear` yourself - they are user actions. For "Save progress, fresh session", write task, done/remaining steps and changed files to `.claude/helmet/state/handoff.md`. After a resume or compaction, read that file if it exists.

Check status any time: `python3 .claude/helmet/bin/helmet.py doctor` shows hook wiring; the status line shows `ctx Nk/Nk (P%)` when enabled.
