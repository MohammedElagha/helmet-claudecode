# Workflow and risk gates

Pipeline: Planning -> Implementation -> Code Review -> Security Review -> Functional Testing -> Performance Testing -> Documentation Update. Stages are chosen by risk; most tasks skip several.

| Change | Gates |
|---|---|
| UI text, cosmetic, isolated fix | targeted checks only, no agents |
| Code/query/performance change | code review |
| New or changed business functionality | code review + functional testing |
| Auth, permissions, money, inventory, data migrations, PII, concurrency (`risk.highPatterns` match) | code review + security review + functional testing; fix every confirmed Critical/High |
| Performance-relevant | add performance testing, run **after** and never concurrently with the others |

Code review, security review and functional testing run in parallel. Then: deduplicate findings -> fix confirmed ones -> re-run only the affected checks -> docs update once code is final -> summary. A fix that fails once goes to `helmet-debugger` (maximum three attempts before escalating to you). The summary lists only checks that were actually run.

With the optional automation modules ON, the same pipeline gains automatic rule discovery, five risk levels (LOW to EXTREME) assessed before coding and again on the real diff, a policy-driven check plan, skip-if-already-passed, a retry budget that escalates instead of looping, approval handling and deployment readiness. See [automation](automation.md).

Briefs to agents are compact: objective, acceptance criteria, risk, changed files, relevant docs sections, constraints, validation results.
