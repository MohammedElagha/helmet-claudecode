# Hooks

All hooks are optional, local, and send nothing externally. In plugin mode they come from `hooks/hooks.json`; in script mode they are merged into `.claude/settings.json` by exact command.

| Event | Script | Purpose |
|---|---|---|
| SessionStart, UserPromptSubmit, PostToolUse, Stop | `context_monitor.py` | [context monitor](context-monitor.md) |
| PreToolUse (`Bash\|Edit\|Write\|MultiEdit\|NotebookEdit`) | `guard.py` | subagent scope enforcement |
| statusLine (script install, `--statusline`) | `statusline.py` | shows context and writes metrics; never replaces an existing status line |

## Guard
Acts only when the hook input's `agent_type` is a Helmet subagent (the `helmet:` prefix is stripped). Everyone else is allowed untouched.
- **readonly** roles: Bash limited to read-only git commands and `guard.readonlyCommands`; no file writes.
- **docs**: also readonly Bash; writes only to `docs/**/*.md` and `README.md` (configurable).
- **tests**: Bash limited to `guard.testCommands`; writes only to test paths.
- **perf**: Bash limited to `guard.perfCommands`; writes only to perf output paths.
- Commands containing shell operators (`; & | < > $` backtick, newline) are rejected for restricted roles, as are `--fix`, `--output`, `-o`, `-c`, `--env`, `--configuration`, `--bootstrap` style flags unless the command matches `guard.allowFlags`.
- Commands match by exact string or prefix followed by a space.
- Writes outside the project root or containing `..` are blocked.
- The guard **fails open** on its own internal errors so it cannot wedge a session.

The guard is a safety net against mistakes, not a sandbox: it cannot stop a determined agent that has other tools. See [security](security.md).
