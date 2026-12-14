## Helmet engineering workflow

This project uses Helmet for Claude Code. Project facts (stack, commands, docs, risk patterns) live in `.claude/helmet.json`; read it instead of guessing commands.

- Classify each task by risk. Low risk: implement directly with targeted checks. Medium/high risk: run `/helmet-workflow <task>` (or start with `claude --agent helmet-orchestrator`) to apply code review, security review and functional testing in parallel, plus performance testing and docs update when relevant.
- Read `docs/FEATURES.md` and `docs/ARCHITECTURE.md` (when present) before analyzing code; keep them in sync after behavior changes.
- Never commit, push, deploy or reset databases without explicit approval. Report only checks that were actually run.
- Watch `[helmet:context]` notices; at CRITICAL ask the user once how to proceed, and never run `/compact` or `/clear` yourself.
- Optional automation (rules, risk, approval, workflow gates, deploy, ops) is off until enabled. Check `python3 .claude/helmet/scripts/automation.py status`; when a module is ON follow `/helmet-automation`. A human approval timeout never authorizes irreversible or production actions.
