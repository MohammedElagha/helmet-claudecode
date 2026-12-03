# Contributing

Thanks for helping improve Helmet for Claude Code.

## Ground rules
- Keep the core **stack-neutral**. Stack knowledge belongs in `profiles/<name>/`.
- Do not claim support for a technology or platform you have not verified; say what was tested.
- No telemetry, no network calls, no bundled third-party binaries. Python code uses the standard library only.
- Never commit secrets, private project names, personal paths or real data. `python3 tools/scan.py` must pass.

## Setup and checks
```bash
python3 -W ignore::ResourceWarning -m unittest discover -s tests -t tests -v
python3 tools/validate.py
python3 tools/scan.py
claude plugin validate .      # optional, needs Claude Code
```

## Adding a profile
1. Create `profiles/<name>/profile.json` (keys: `name`, `kind`, `title`, `detect`, `suggested`) and `reference.md` (advice, not facts about a project).
2. Add a detection fixture to `tests/test_detect.py`.
3. List it in `docs/profiles.md`.

## Changing agents or skills
Update the doc in `docs/agents.md` / `docs/skills.md`, keep descriptions specific (they drive auto-delegation), and note the change in `CHANGELOG.md`.

## Pull requests
Small, focused changes with tests. Describe what you verified and on which OS. Commit messages: imperative mood, one logical change each.
