# Troubleshooting

| Symptom | Check |
|---|---|
| `install` reports CONFLICT | A file differs from what Helmet installed. Diff it; use `--force` to replace after a backup. |
| Hooks do not run | Is `python3` on PATH? Use `--python python`. Run `python3 .claude/helmet/bin/helmet.py validate`. |
| `update` fails with no manifest | Helmet was not installed with the script installer in that scope. Run `install`. |
| Guard blocks a legitimate command | Add it to `guard.readonlyCommands`/`testCommands`/`perfCommands` in `.claude/helmet.json`. |
| No context warnings | `context.enabled` true? Warnings fire once per level per session and only for the main thread. |
| Skills not found in plugin mode | Use the namespaced form `/helmet:helmet-init`. |
| Detection missed my stack | `detect --json` shows evidence; add a profile or edit `helmet.json` manually. |
| Uninstall left files | Modified files are kept on purpose; re-run with `--force` after review. |
