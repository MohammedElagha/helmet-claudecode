# Capability migration matrix

Source: a private Laravel e-commerce project's `.claude/` setup. Status: **generalized** (same idea, stack assumptions removed), **reimplemented** (new code), **new**, or **not ported** (project-specific).

## Agents
| Original | Helmet | Status |
|---|---|---|
| code-reviewer | helmet-code-reviewer | generalized |
| security-reviewer | helmet-security-reviewer | generalized |
| functional-tester | helmet-functional-tester | generalized |
| performance-tester | helmet-performance-tester | generalized |
| docs-updater | helmet-docs-updater | generalized |
| laravel-implementer | helmet-implementer | generalized |
| development-orchestrator | helmet-orchestrator | generalized |
| - | helmet-debugger | new |

## Skills
| Original | Helmet | Status |
|---|---|---|
| development-workflow | helmet-workflow | generalized |
| fast-development | helmet-fast-development | generalized |
| laravel-project-standards | helmet-standards + `profiles/laravel` | generalized + profile |
| laravel-code-review / security-review / functional-testing / performance-testing | helmet-code-review / security-review / functional-testing / performance-testing | generalized |
| laravel-ecommerce-standards | `profiles/commerce` | generalized to a profile |
| project-docs-update | helmet-docs-update | generalized |
| - | helmet-init, helmet-debug, helmet-context | new |

## Hooks and runtime
| Original | Helmet | Status |
|---|---|---|
| agent-guard.sh | scripts/guard.py (config-driven roles) | reimplemented |
| context monitor (monitor.py) | scripts/context_monitor.py | reimplemented (active context, per-session state) |
| statusline.sh | scripts/statusline.py | reimplemented, opt-in |

## Performance
| Original | Helmet | Status |
|---|---|---|
| k6-stage.js, bench.mjs, report template | perf/ | carried over, generalized |
| score.mjs | perf/score.py | reimplemented |
| db/*.php | profiles/laravel/perf/ | generalized, isolation guard added |
| setup-env, serve, profile, run-load, db-stats, resources, shipping-profile scripts; scale-dataset; shipping summary | - | not ported (project-specific) |

## Automation (1.1)
Source: the same private project's rules, risk, approval, quality-gate and deploy scripts (shell, Laravel-specific). The source had **no** staging environment, rollback automation or monitoring beyond a post-deploy HTTP/worker check.
| Original | Helmet | Status |
|---|---|---|
| rules-guard.sh (edit/command guard, main-branch rule, run-migration guard, HUMAN_GUIDED lock) | `scripts/auto_hook.py` chained into `guard.py`; `automation.rules`, `approval`, `workflow.branching` | generalized; stack rules became config and profile suggestions |
| rules-check.sh (added-line checks, Pint) | `scripts/auto_rules.py` (`rules.checks`, protected/immutable paths); formatter runs via `workflow.gate` commands | generalized |
| `.claude/rules/*.md` with `paths:` | `templates/rules/*.md`, `rules list`, `scaffold rules` | generalized (starter set only) |
| risk-assess.sh (LOW-CRITICAL from diff) | `scripts/auto_risk.py` (+ EXTREME, policy, size, estimate vs diff) | generalized |
| approval.sh (modes, requests, checkpoints, timeout, memory) | `scripts/auto_approval.py` (JSONL state, key-bound approvals, classes, `onTimeout`) | reimplemented; timeout semantics tightened (production and irreversible never inferred) |
| feature-branch.sh (start/check/quality/finish, quality marker) | `scripts/auto_gate.py` | generalized; marker bound to a revision fingerprint |
| - | `gate should-run`, `gate attempt` (retry budget, no-progress), `gate plan` | new |
| deploy.sh + deploy skill (SSH, Apache vhost, MySQL, systemd worker) | `scripts/auto_deploy.py` + `helmet-deploy` (readiness, authorization, steps, health, rollback) | generalized policy; provider mechanics **not ported** |
| development-workflow skill (risk, quality, approval sections) | additions to `helmet-workflow`, `helmet-automation`, orchestrator rule 10 | generalized |
| optional external security/complexity skills | `workflow.optionalSkills` | generalized, never required |
| context monitor | already in Helmet 1.0 | unchanged |
| - | `scripts/auto_ops.py` (env-check, smoke, logs, resources, watch) | new |
| - | `templates/ci/*.yml`, `scaffold ci`, rollback strategies, health allowlist | new (templates) |

## New in Helmet
Installer/detector (`bin/helmet.py`), 12 profiles, doc templates, plugin manifests, validation tools, CI.
