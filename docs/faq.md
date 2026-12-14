# FAQ

**Does Helmet only work for Laravel?** No. The core is stack-neutral. Laravel is one optional profile and the only one exercised against a real project by the author.

**Will it overwrite my `.claude/` files?** Not without `--force`, and then only after a backup. See [installation](installation.md).

**Does it send data anywhere?** No. See [security](security.md).

**Is 1 000 RPS required?** No. It is an optional placeholder budget you can change in `perf/budgets.json` and `perf.config.json`.

**Why `GOTCHAS.md`?** The template is named `GOTCHAS.md` (common spelling). Rename it in `helmet.json` (`docs.gotchas`) if you prefer another name.

**Plugin or scripts?** See [packaging-decision](packaging-decision.md).

**Can I use only some agents?** Yes: `install --components agents,runtime` or delete files you do not want (a later `update` may re-add them).

**Does upgrading to 1.1 change my existing install?** No behavior changes unless you opt in. `update` adds scripts, two skills and templates; the `automation` block and its post-edit hook appear only with `--automation`, and your `helmet.json` is merged after a backup, never overwritten.

**Can a deployment run because an approval request timed out?** No. A timeout yields HOLD (or REJECTED by policy). Only a reversible, non-production request with a prior explicit approval can be inferred, and production deploys always need a fresh approval plus `authorized: true` and `productionEnabled`.

**Is there a staging environment or monitoring?** Staging is a configured environment you make production-like; `ops` offers local smoke, log and resource checks. Helmet does not provision infrastructure or replace a monitoring platform. See [automation](automation.md#what-is-implemented-what-is-a-template).

**Does it work with Codex, OpenCode or Antigravity?** The CLI does everywhere, and the guard hook of each host evaluates the policies; see the host table in [automation](automation.md#hooks-and-host-support) for what is enforced versus advisory.