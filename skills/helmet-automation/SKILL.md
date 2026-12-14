---
name: helmet-automation
description: Set up and operate Helmet's optional automation modules (rules, risk, approval, workflow gates, deploy, ops) - check status, enable or disable modules, assess risk of the real diff, apply approval policy, record quality gates. Use when the user runs /helmet-automation, asks to enable automation, or when a task needs risk assessment, approval handling or gate bookkeeping and a module is ON.
user-invocable: true
argument-hint: "[status | enable <modules> | disable <modules> | <free-form request>]"
---

# Helmet automation

Task: $ARGUMENTS

CLI (stdlib Python, any host): `python3 .claude/helmet/scripts/automation.py <command>` (or `.helmet/...` when Helmet runs without Claude Code; or `python3 bin/helmet.py automation <command>`). Every module is **off** until enabled; with no `automation` block in `helmet.json` nothing changes.

## Setup (only when asked)
1. `automation.py status` - shows the block, mode and which modules are ON.
2. `automation.py init [--enable rules,risk,approval,workflow]` adds the block (profile suggestions merged, modules off unless listed). `enable`/`disable <module...>` toggles. `validate` must pass. `scaffold rules` / `scaffold ci` copy starter rule files / CI templates without overwriting.
3. Enabling `deploy` or `ops` only turns the feature on; real environments, `authorized: true` and `productionEnabled` are the user's decisions in `helmet.json`. Never set them yourself.

## Per task, for each module that is ON
- **rules**: `rules list --paths <planned files>` and read the applicable documents before coding; hook feedback (protected/immutable paths, `rules check` violations) is binding. Fix errors yourself (max 3 attempts); `approval`-severity items are non-blocking: justify them in the report.
- **risk**: before coding estimate LOW/MEDIUM/HIGH/CRITICAL/EXTREME (business criticality, software impact, change size). After coding run `risk assess --estimate <LEVEL>`; the final level is the stricter one. If it escalates, run the extra checks. Sensitive logic (auth, money, stock, PII, concurrency) is never below HIGH.
- **workflow**: `gate plan <LEVEL>` lists required and optional checks; run independent ones in parallel in one message and `performance` alone afterwards. Before launching a check run `gate should-run <check>` (skip when already passed on this exact revision). After a failed fix call `gate attempt <issue> --signature "<short failure text>"`; exit 4 (budget spent or no progress) means stop and escalate with evidence. Record with `gate quality <LEVEL> functional=pass review=pass ...` (`na` only for optional checks, with `--reason name=why`), then `gate verify`. `gate run` executes the configured gate commands. `optionalSkills` in `helmet.json` names third-party skills to prefer for a check when they are installed; never required.
- **approval**: AUTONOMOUS (default) never asks below the configured threshold (`risk.approvalAtOrAbove`, default EXTREME). For a gated action: `approval request <key> "<what and why>" [--class reversible|irreversible|production]`, tell the user in one short paragraph ending with the question, then `approval wait <id>` in the background (or poll `status`) and record their reply with `approval decide <id> approved|rejected|modified "<note>"`. Check `approval memory <keyword>` first. **Timeout is never consent**: `approval resolve <id>` yields HOLD or REJECTED; only a reversible, non-production action with a prior explicit approval may proceed. Skip the action, take the safest authorized alternative, continue other work and report it. You may run `decide` only after the user has actually answered in the conversation.
- **HUMAN_GUIDED** (only when the user explicitly asks; `approval mode set human_guided`): write an ordered plan with acceptance criteria, do one task at a time, run the normal gates, then `approval checkpoint <n> "<title>"` and present a concise report. Code edits stay locked until the user's decision is recorded. Return with `approval mode set autonomous`.
- **deploy / ops**: use `helmet-deploy`.

## Report
Add a **Risk** line (level, reasoning, estimate -> actual-diff reassessment, selected/skipped checks), a **Quality** line (one entry per check: pass / fixed in N attempts / na + reason / NOT MEASURED) and an **Approvals** line (mode, each request or checkpoint and its decision, timeouts) - or "none".
Hooks enforce rules/approval/branch policy only on hosts that run them; elsewhere these are instructions you must follow yourself. Say which applies.
