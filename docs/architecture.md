# Architecture

Helmet is four layers plus supporting utilities. Everything is plain files; the only executable code is Python (standard library) and optional perf adapters.

```mermaid
flowchart TD
  subgraph Core
    A[Agents] --- S[Skills]
    O[Orchestrator] --> A
  end
  subgraph Profiles
    P[Technology profiles<br/>detect rules, commands, risk patterns, reference.md]
  end
  subgraph Config
    C[.claude/helmet.json]
  end
  subgraph Utilities
    H[Hooks: guard, context monitor, status line]
    F[Perf adapters and scoring]
    I[Detector / installer]
  end
  I -->|detects| P
  I -->|writes| C
  S -->|read facts| C
  S -->|optional reference| P
  H -->|read| C
  A -->|tool calls| H
  F -->|read| C
```

## Layers
1. **Core** (`agents/`, `skills/`): stack-neutral roles and checklists. They never assume a framework; they read `.claude/helmet.json`.
2. **Profiles** (`profiles/<name>/`): `profile.json` (detection rules, suggested commands, guard defaults, risk patterns) and `reference.md` (stack notes loaded only when relevant). Profiles are optional, additive and loaded on demand.
3. **Project configuration** (`.claude/helmet.json`): facts for this project. Written by `init`; edited by you.
4. **Utilities**: hooks (`scripts/`), perf adapters (`perf/`), the installer (`bin/helmet.py`).

## Optional automation layer (1.1)
Six modules (`rules`, `risk`, `approval`, `workflow`, `deploy`, `ops`) sit beside the core, implemented as stdlib scripts in `scripts/auto_*.py` behind one CLI (`scripts/automation.py`). They read the `automation` block of `helmet.json`, keep state under `.claude/helmet/state/automation/` (git-ignored), and reuse the existing guard hook: for callers that are not Helmet subagents, `guard.py` asks `auto_hook.pre_check` before allowing the call. No module is active until enabled, and there is no new orchestration framework: the orchestrator and skills decide what to run, the scripts record, gate and enforce.
```mermaid
flowchart TD
  CFG[helmet.json automation] --> CLI[automation.py CLI]
  CLI --> RU[rules] & RI[risk] & AP[approval] & WF[workflow gate] & DE[deploy] & OP[ops]
  G[guard.py hook] -->|main thread| HK[auto_hook pre_check]
  HK --> RU
  HK --> AP
  HK --> WF
  DE -->|production| AP
  DE --> WF
  ST[(state: approvals, quality marker, releases)] --- AP & WF & DE
  SK[helmet-workflow / helmet-automation / helmet-deploy skills] --> CLI
```

## Progressive disclosure
Agents preload one short standards skill. Detailed material (`reference.md`, profile notes, `helmet-performance-testing/reference.md`) is read only when a task needs it.

## Request flow
```mermaid
sequenceDiagram
  participant U as User
  participant M as Main agent / orchestrator
  participant G as Guard hook
  participant R as Reviewer subagents
  U->>M: task
  M->>M: classify risk, plan, implement
  par parallel gates by risk
    M->>R: code review
    M->>R: security review
    M->>R: functional testing
  end
  R->>G: tool call (PreToolUse)
  G-->>R: allow or block by role
  R-->>M: findings
  M->>M: fix confirmed findings, re-verify
  M->>R: performance test (alone), docs update
  M-->>U: summary with real results
```

## Constraints Helmet works within
- Subagents cannot spawn subagents, so orchestration runs in the main thread (`claude --agent ...` or `/helmet-workflow`).
- Plugin-provided agents cannot declare hooks, so one global guard dispatches on the `agent_type` field of the hook input.
- Plugins cannot set a status line; only the script installer adds it (opt-in).
- Worktree isolation branches from `HEAD` and does not include uncommitted work.
