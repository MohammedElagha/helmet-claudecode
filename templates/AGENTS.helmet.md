## Helmet engineering workflow

This project uses Helmet (multi-agent engineering quality gates). Project facts (stack, commands, docs, risk patterns) live in `{{CONFIG_PATH}}`; read it instead of guessing commands.

- Classify each task by risk. Low risk: implement directly with targeted checks. Medium/high risk: load the `helmet-workflow` skill (or run the `helmet-orchestrator` agent) to apply code review, security review and functional testing in parallel, plus performance testing and docs update when relevant.
- Read `docs/FEATURES.md` and `docs/ARCHITECTURE.md` (when present) before analyzing code; keep them in sync after behavior changes.
- Never commit, push, deploy or reset databases without explicit approval. Report only checks that were actually run.
- Watch `[helmet:context]` notices; at CRITICAL ask the user once how to proceed, and never run compaction or session-clear commands yourself.
