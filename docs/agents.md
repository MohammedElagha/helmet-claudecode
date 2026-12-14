# Agents

All agents live in `agents/`, declare a `tools:` allowlist and preload skills. They carry no hooks; the guard enforces scopes (see [hooks](hooks.md)).

| Agent | Purpose | Writes | Guard role |
|---|---|---|---|
| `helmet-orchestrator` | Lead; plans, implements, delegates, consolidates. Main thread only. | project files | none (main thread) |
| `helmet-implementer` | One file-disjoint subtask from a brief | assigned files only (by instruction) | none |
| `helmet-code-reviewer` | Architecture, standards, performance, data integrity | nothing | readonly |
| `helmet-security-reviewer` | Authz, input handling, secrets, abuse cases | nothing | readonly |
| `helmet-functional-tester` | Acceptance-criteria tests; runs them | test files | tests |
| `helmet-performance-tester` | Real measurements and scoring | perf outputs | perf |
| `helmet-docs-updater` | Sync docs with final code | docs | docs + readonly |
| `helmet-debugger` | Root-cause analysis after a failed fix | nothing | readonly |

The orchestrator also follows `helmet-automation` for every automation module that is ON (risk levels, approval policy, gates); no automation agent was added.

Names carry a `helmet:` prefix when installed as a plugin. Start the orchestrator as the main agent:
`claude --agent helmet-orchestrator` (script install) or `claude --agent helmet:helmet-orchestrator` (plugin). Without it, use `/helmet-workflow <task>` in a normal session.
