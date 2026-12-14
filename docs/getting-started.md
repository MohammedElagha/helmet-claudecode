# Getting started

Two ways to get Helmet. Pick one; both come from the same source files.

## A. As a Claude Code plugin
```bash
claude plugin marketplace add MohammedElagha/helmet-claudecode
claude plugin install helmet@helmet
```
Skills are namespaced: `/helmet:helmet-init`, `/helmet:helmet-workflow <task>`. Start the lead agent with `claude --agent helmet:helmet-orchestrator`.
Plugin mode cannot add a status line and cannot copy profiles into your project by itself; run `/helmet:helmet-init` (or `helmet.py init`) to create `.claude/helmet.json`.

## B. With the script installer (no plugin system)
```bash
git clone https://github.com/MohammedElagha/helmet-claudecode.git
python3 helmet-claudecode/bin/helmet.py detect --root /path/to/project      # read-only
python3 helmet-claudecode/bin/helmet.py install --root /path/to/project --dry-run
python3 helmet-claudecode/bin/helmet.py install --root /path/to/project
```
Skills keep their short names: `/helmet-init`, `/helmet-workflow <task>`; start the lead agent with `claude --agent helmet-orchestrator`.

## First run
1. `detect` shows the stack and commands found. Nothing is written.
2. `install` writes agents, skills, runtime scripts, hooks and matching profiles under `.claude/`. Review `.claude/helmet.json` and fill in anything marked `null`.
3. Ask Claude to run `/helmet-init` to confirm the detected facts and fill the gaps interactively.
4. Run `python3 .claude/helmet/bin/helmet.py validate` (script install) to check the installation.

5. Optional: `python3 .claude/helmet/bin/helmet.py update --automation` adds the automation block (all modules off). Enable what you want with `python3 .claude/helmet/scripts/automation.py enable rules risk approval workflow`, then `status` and `validate`. See [automation](automation.md).

Next: [installation](installation.md), [configuration](configuration.md), [workflow](workflow.md), [automation](automation.md).
