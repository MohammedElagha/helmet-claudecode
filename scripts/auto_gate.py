"""Workflow and quality-gate automation (lifecycle bookkeeping, not an orchestration framework).

The orchestrator (agent/skill) decides WHAT to run; this tool makes the decisions auditable and
prevents waste and loops:
  plan <LEVEL>                 required/optional checks, parallel group vs sequential checks
  quality <LEVEL> k=pass|na|fail ... [--reason k=text]   record an attestation for the exact revision
  verify                       marker matches the current revision, covers the policy, and is not below the diff floor
  should-run <check>           exit 1 = skip (already passed on this exact revision), 0 = run
  attempt <key> [--signature S]  retry budget; exit 4 = escalate (budget spent or no progress)
  attempt-reset <key>
  run                          configured gate commands + rules check (no merge)
  ready                        deploy-readiness: clean tree, verify, no pending approvals
  start <name> | finish        optional feature-branch lifecycle (never pushes)
The quality marker is an attestation by the orchestrator, not proof; CI remains the authority.
Exit: 0 ok | 1 failed | 2 usage | 3 technical blocker | 4 escalate.
"""
import argparse
import re
import sys

from auto_common import (acfg, auto_state, changed_files, current_branch, emit, fingerprint, git, level_index, match_any,
                         read_json, repo_root, run_cmd, tail, write_json, cmd_text, LEVELS)
import auto_risk
import auto_rules

import os

KNOWN_CHECKS = {"review", "security", "functional", "e2e", "performance"}


def marker_path():
    return os.path.join(auto_state(), "quality.json")


def plan(cfg, level):
    pol = auto_risk.policy(cfg, level)
    seq = [c for c in pol["required"] + pol["optional"] if c in cfg["workflow"]["sequential"]]
    par = [c for c in pol["required"] + pol["optional"] if c not in seq]
    return {"level": pol["level"], "required": pol["required"], "optional": pol["optional"], "parallel": par,
            "sequentialAfter": seq, "humanApproval": pol["humanApproval"],
            "optionalSkills": cfg["workflow"].get("optionalSkills", {})}


def record(cfg, level, kvs, reasons):
    pol = auto_risk.policy(cfg, level)
    checks = {}
    for kv in kvs:
        m = re.match(r"^([a-z0-9_-]+)=(pass|na|fail)$", kv)
        if not m:
            raise ValueError("bad check '%s' (use name=pass|na|fail)" % kv)
        name, res = m.groups()
        if res == "na" and name not in pol["optional"]:
            raise ValueError("'%s' is required at %s and cannot be 'na'" % (name, pol["level"]))
        if res == "na" and not reasons.get(name):
            raise ValueError("'%s=na' needs --reason %s=<why>" % (name, name))
        checks[name] = {"result": res, "reason": reasons.get(name, "")}
    data = {"level": pol["level"], "fingerprint": fingerprint(), "checks": checks}
    write_json(marker_path(), data)
    return data


def verify(cfg, cwd=None):
    """Return (ok, [problems])."""
    m = read_json(marker_path(), None)
    if not m:
        return False, ["no quality marker: run the checks, then 'quality <LEVEL> check=pass ...'"]
    probs = []
    if m.get("fingerprint") != fingerprint(cwd):
        probs.append("marker is for a different revision (code changed after the checks); re-run affected checks and re-record")
    floor = auto_risk.assess(cfg)["floor"]
    if level_index(m.get("level")) < level_index(floor):
        probs.append("recorded risk %s is below the diff-based floor %s; run the %s checks" % (m.get("level"), floor, floor))
    pol = auto_risk.policy(cfg, m.get("level", "LOW"))
    for c in pol["required"]:
        r = (m.get("checks", {}).get(c) or {}).get("result")
        if r != "pass":
            probs.append("required check '%s' is %s" % (c, r or "unverified"))
    for c, v in m.get("checks", {}).items():
        if v["result"] == "fail":
            probs.append("check '%s' failed" % c)
    return not probs, probs


def gate_commands(cfg, files):
    g = cfg["workflow"]["gate"]
    cmds = list(g.get("commands", []))
    if g.get("useProjectCommands", True) and not cmds:
        c = cfg["_project"].get("commands") or {}
        cmds += [c[k] for k in ("lint", "test") if c.get(k)]
    for cond in g.get("conditional", []):
        if any(match_any(f, cond.get("when", [])) for f in files):
            cmds.append(cond["run"])
    return cmds


def run_gate(cfg, root):
    base = cfg["workflow"]["base"]
    files = changed_files(base, root)
    ok = True
    print("== rules")
    findings = auto_rules.check_files(cfg, files, base, root) if cfg["modules"].get("rules") else []
    if findings:
        print(auto_rules.render(findings))
    if auto_rules.exit_code(findings) == 1:
        ok = False
    for c in gate_commands(cfg, files):
        print("== " + cmd_text(c))
        rc, out = run_cmd(c, root)
        if rc != 0:
            print(tail(out, 25))
            print("FAILED (exit %d)" % rc)
            ok = False
            break
    return ok


def attempts_path():
    return os.path.join(auto_state(), "attempts.json")


def attempt(cfg, key, signature):
    d = read_json(attempts_path(), {})
    e = d.get(key, {"count": 0, "signature": None})
    e["count"] += 1
    msg, code = "attempt %d/%d" % (e["count"], cfg["workflow"]["maxAttempts"]), 0
    if signature and signature == e.get("signature"):
        msg, code = "NO PROGRESS: same failure signature twice - stop retrying and escalate with evidence", 4
    elif e["count"] > cfg["workflow"]["maxAttempts"]:
        msg, code = "RETRY BUDGET SPENT (%d): escalate with evidence" % cfg["workflow"]["maxAttempts"], 4
    e["signature"] = signature or e.get("signature")
    d[key] = e
    write_json(attempts_path(), d)
    print(msg)
    return code


def dirty(root):
    return bool(git(["status", "--porcelain", "--untracked-files=no"], root)[1])


def main(argv=None):
    ap = argparse.ArgumentParser(prog="gate")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan")
    p.add_argument("level")
    p.add_argument("--json", action="store_true")
    q = sub.add_parser("quality")
    q.add_argument("level")
    q.add_argument("checks", nargs="*")
    q.add_argument("--reason", action="append", default=[])
    sub.add_parser("verify")
    s = sub.add_parser("should-run")
    s.add_argument("check")
    a = sub.add_parser("attempt")
    a.add_argument("key")
    a.add_argument("--signature")
    sub.add_parser("attempt-reset").add_argument("key")
    sub.add_parser("run")
    sub.add_parser("ready")
    st = sub.add_parser("start")
    st.add_argument("name")
    sub.add_parser("finish")
    n = ap.parse_args(argv)
    cfg = acfg()
    root = repo_root()
    try:
        if n.cmd == "plan":
            if level_index(n.level) < 0:
                print("unknown level; valid: " + ", ".join(LEVELS))
                return 2
            emit(plan(cfg, n.level), True)
        elif n.cmd == "quality":
            if level_index(n.level) < 0:
                print("unknown level; valid: " + ", ".join(LEVELS))
                return 2
            reasons = dict(r.split("=", 1) for r in n.reason if "=" in r)
            print(record(cfg, n.level, n.checks, reasons))
        elif n.cmd == "verify":
            ok, probs = verify(cfg)
            print("\n".join("Quality gate: " + x for x in probs) if probs else "Quality gate: ok")
            return 0 if ok else 1
        elif n.cmd == "should-run":
            m = read_json(marker_path(), {})
            same = m.get("fingerprint") == fingerprint()
            done = same and (m.get("checks", {}).get(n.check) or {}).get("result") == "pass"
            print("SKIP (already passed on this exact revision)" if done else "RUN")
            return 1 if done else 0
        elif n.cmd == "attempt":
            return attempt(cfg, n.key, n.signature)
        elif n.cmd == "attempt-reset":
            d = read_json(attempts_path(), {})
            d.pop(n.key, None)
            write_json(attempts_path(), d)
        elif n.cmd == "run":
            return 0 if run_gate(cfg, root) else 1
        elif n.cmd == "ready":
            probs = []
            if dirty(root):
                probs.append("uncommitted tracked changes")
            ok, qp = verify(cfg)
            probs += qp
            import auto_approval
            pend = [x for x in auto_approval.Store(cfg).pending()]
            if pend:
                probs.append("%d approval request(s)/checkpoint(s) still pending" % len(pend))
            print("\n".join("not ready: " + x for x in probs) if probs else "ready")
            return 1 if probs else 0
        elif n.cmd in ("start", "finish"):
            return branching(cfg, root, n)
    except ValueError as exc:
        print("error: %s" % exc)
        return 2
    return 0


def branching(cfg, root, n):
    b = cfg["workflow"]["branching"]
    if not b.get("enabled"):
        print("branching is disabled (automation.workflow.branching.enabled=false)")
        return 2
    base, prefix, cur = cfg["workflow"]["base"], b["prefix"], current_branch(root)
    if n.cmd == "start":
        if not re.match(r"^[a-z0-9][a-z0-9-]{1,50}$", n.name):
            print("usage: start <kebab-name>")
            return 2
        target = prefix + n.name
        if cur == target:
            print("already on " + target)
            return 0
        if dirty(root):
            print("technical blocker: uncommitted changes would be mixed into %s; commit or stash first" % target)
            return 3
        exists = git(["show-ref", "--verify", "--quiet", "refs/heads/" + target], root)[0] == 0
        rc, out = git(["switch", target] if exists else ["switch", "-c", target, base], root)
        print(out or ("on " + target))
        return 0 if rc == 0 else 3
    if not cur.startswith(prefix):
        print("not on a %s* branch (%s)" % (prefix, cur))
        return 2
    if dirty(root):
        print("uncommitted tracked changes: commit this task's files first")
        return 3
    if not run_gate(cfg, root):
        return 1
    ok, probs = verify(cfg)
    if not ok:
        print("\n".join("Quality gate: " + x for x in probs))
        return 1
    if git(["switch", base], root)[0] != 0:
        return 3
    rc, out = git(["merge", "--no-ff", "-m", "Merge " + cur, cur], root)
    if rc != 0:
        git(["merge", "--abort"], root)
        git(["switch", cur], root)
        print("merge conflict with %s: resolve on the branch, then re-run finish" % base)
        return 3
    print("merged %s into %s (not pushed)" % (cur, base))
    return 0


if __name__ == "__main__":
    sys.exit(main())
