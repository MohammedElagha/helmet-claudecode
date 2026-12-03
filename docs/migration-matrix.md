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

## New in Helmet
Installer/detector (`bin/helmet.py`), 12 profiles, doc templates, plugin manifests, validation tools, CI.
