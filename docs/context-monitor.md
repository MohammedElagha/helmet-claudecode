# Context monitor

A hook (`scripts/context_monitor.py`) that warns before the session's **active** context grows too large. It is optional and sends nothing anywhere.

## What it measures
The tokens of the most recent main-thread assistant turn (input + cache-read + cache-creation), read from the session transcript tail, after the last compaction. Cumulative usage and subagent (sidechain) turns are ignored. If the status line has recently written exact metrics (`state/<session>.metrics.json`, max age 90 s), those win.

## Levels
Defaults: warn 100 000, compact 120 000, critical 140 000, max 150 000 tokens. They are scaled down when `window * 0.75` is smaller, so they land before auto-compaction on small windows. Window size: from metrics if present, else `default_window` (200 000).

| Level | Message |
|---|---|
| warn | short notice to wrap up the current unit of work |
| compact | recommend compacting at a natural break |
| critical | the agent asks **once** via AskUserQuestion: "Compact and resume" (3-line resume note, then you run `/compact`), "Continue without compaction", "Save progress, fresh session" (writes the handoff note, then you run `/clear`), or "Finish current operation, then compact" |
| max | stop starting new work; write a handoff |

Each level is announced **once per session**; state is per session in `.claude/helmet/state/`. State resets after a compaction or when usage falls below 50% (`reset_below_ratio`) of the warn threshold. Helmet never runs `/compact` or `/clear` itself. Handoff notes go to `.claude/helmet/state/handoff.md`.

## Configuration
```json
{ "context": { "enabled": true, "thresholds": { "warn": 80000, "compact": 100000, "critical": 120000, "max": 135000 },
               "default_window": 200000, "autocompact_safety_ratio": 0.75, "state_retention_days": 7 } }
```
Disable with `"enabled": false`.

## Limits
Token counts come from the transcript and are an approximation of what the model sees. Behavior was verified with unit tests against synthetic transcripts, not against every Claude Code version.
