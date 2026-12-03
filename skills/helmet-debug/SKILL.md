---
name: helmet-debug
description: Hypothesis-driven root-cause analysis with an anti-loop budget. Use when a test/build fails twice, an error's cause is unclear, or a fix attempt did not work. Prevents repeated blind retries.
user-invocable: true
argument-hint: "<symptom, error text or failing command>"
---

# Debug / root-cause loop

Symptom: $ARGUMENTS

1. **Reproduce** with the narrowest command. Record the exact error. If it does not reproduce, say so and stop guessing.
2. **List 2-4 ranked hypotheses** with the observation that would confirm or kill each.
3. **Test one hypothesis at a time** with the cheapest read-only observation (log, query, small script, targeted test). Record the result.
4. **Change code only after the cause is evidenced.** One minimal change per attempt; re-run the reproduction.
5. **Budget:** at most 3 fix attempts per symptom. Never repeat the same command/fix expecting a different result. After the budget, stop and report: reproduction, what was ruled out, remaining hypotheses, and what information is needed (often from the user).
6. **Confirm** the fix with the reproduction plus the nearest regression test; add a regression test if none exists (via the functional-testing method).

Do not widen scope, disable tests, or catch-and-ignore errors to make a symptom disappear. Note non-obvious traps in `docs/GOTCHAS.md` (via the docs updater).
