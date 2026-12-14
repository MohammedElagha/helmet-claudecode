# Installation reference

Command: `python3 bin/helmet.py <command> [options]` (Python 3.8+, standard library only; Helmet never installs system dependencies).

| Command | Purpose |
|---|---|
| `detect [--root DIR] [--json]` | Read-only stack detection. |
| `init [--root DIR]` | Write `.claude/helmet.json` from detection plus the runtime files; no agents or skills. |
| `install` | Install components (see flags). |
| `update` | Update Helmet-owned files recorded in the manifest. Fails if there is no manifest. |
| `uninstall [--purge]` | Remove files recorded in the manifest that are unmodified; `--purge` also removes state and backups. |
| `validate` | Check an installation (files, JSON, hook commands, frontmatter). |
| `doctor` | Environment diagnostics. |
| `version` | Print the version. |
| `automation <args>` | Automation CLI (`status`, `init`, `enable`, `disable`, `validate`, `scaffold`, `rules`, `risk`, `approval`, `gate`, `deploy`, `ops`); see [automation](automation.md). |

## install flags
| Flag | Meaning |
|---|---|
| `--root DIR` | Project directory (default: current). |
| `--scope project\|global` | Default `project`. `global` writes to `~/.claude` and is refused without `--approve-global`. |
| `--dry-run` | Print what would change; write nothing. |
| `--force` | Overwrite conflicting files after backing them up to `.claude/helmet/backups/<timestamp>/`. |
| `--components LIST` | Any of `agents,skills,runtime,hooks,perf,profiles,statusline`. Default: all but `statusline`. |
| `--profiles auto\|none\|all\|a,b` | Which technology profiles to copy. Default `auto` (detected only). |
| `--statusline` | Add the Helmet status line only if none is configured. |
| `--claude-md` | Add a delimited `<!-- helmet:begin -->` block to `CLAUDE.md`. |
| `--python EXE` | Interpreter used in hook commands (default `python3`; `python` on Windows). |
| `--strict` | Exit 1 if any conflict was skipped. |
| `--automation [MODULES]` | Add the `automation` block to `helmet.json` with every module off, merging profile suggestions; with a comma list (`rules,risk,approval,workflow,deploy,ops`) also enable those modules. Also on `init` and `update`. An existing config is merged after a backup, never overwritten, and the post-edit hook is registered only for projects that opt in. |

## Safety behavior
- Every installed file is recorded with its sha256 in `.claude/helmet/manifest.json`.
- Identical file: left alone. File Helmet installed and you did not modify: updated. File you modified, or one Helmet did not create: reported as a **conflict and skipped** unless `--force` (which backs it up first).
- `settings.json`: Helmet hook entries are merged by exact command after a backup. Your other settings and hooks are untouched. Invalid JSON is never modified.
- `CLAUDE.md`: only the delimited block is managed. Text outside it is never touched.
- `.claude/helmet.json` (your configuration) is never overwritten.
- Re-running `install` is idempotent.
- Nothing is sent over the network.
