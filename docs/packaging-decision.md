# Packaging decision: plugin vs. scripts

Both are shipped from the same files.

| | Native plugin | Script installer |
|---|---|---|
| Distribution/updates | marketplace, versioned by Claude Code | git clone + `update` |
| Skill names | namespaced (`/helmet:helmet-workflow`) | short (`/helmet-workflow`) |
| Hooks | from `hooks/hooks.json` | merged into `settings.json` |
| Agent-scoped hooks | not supported by plugin agents (guard dispatches on `agent_type`) | same guard |
| Status line | cannot be set by a plugin | optional `--statusline` |
| Project config/profiles | created by `helmet init` | created by `install` |
| Conflict handling | Claude Code's | manifest + backups |
| Offline/no plugin system | no | yes |

**Decision:** plugin as the recommended path, script installer as the portable fallback and as the only way to get the status line and a project-local copy. `claude plugin validate .` passes for the plugin manifest. End-to-end plugin loading in a live session was only partially verified; see [compatibility](compatibility.md).
