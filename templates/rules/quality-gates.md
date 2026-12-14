# Quality gates (always)

- Assess risk before coding and reassess against the real diff afterwards: `automation.py risk assess --estimate <LEVEL>`.
- Run the checks the policy requires for the final level (`automation.py gate plan <LEVEL>`); run independent checks in parallel, performance alone afterwards.
- Do not re-run a check that already passed on this exact revision (`gate should-run <check>`).
- Record results with `gate quality <LEVEL> check=pass ...`; any new change invalidates them.
