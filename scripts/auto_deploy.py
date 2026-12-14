"""Deployment automation: config-driven pipeline with readiness, health check, verification, rollback.

Nothing here knows a stack or provider: environments, steps, health URLs and rollback commands are
yours, in automation.deploy.environments.<name>. Safety model:
  * every command is DRY-RUN unless --execute is passed;
  * executing needs environments.<name>.authorized == true (default: not authorized);
  * kind "production" additionally needs deploy.productionEnabled == true AND a fresh human approval
    (approval key deploy:<name>, class production). A timeout never counts as approval;
  * steps matching approval gates (force push, drop database ...) or flagged "destructive" need their own approval;
  * deploy.forbiddenPatterns refuses any step that mentions e.g. a production database name;
  * health checks only contact hosts in automation.network.allowedHosts (default: localhost).
CLI: auto_deploy.py plan|preflight|run|health|rollback|releases <env> [--execute] [--skip-ready]
Exit: 0 ok | 1 failed | 2 usage/config | 3 blocked (authorization/approval/readiness)
"""
import argparse
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

import auto_approval
import auto_gate
from auto_common import acfg, auto_state, cmd_text, git, read_json, repo_root, run_cmd, tail, write_json


def releases_path():
    return os.path.join(auto_state(), "releases.json")


def norm_steps(env):
    out = []
    for i, s in enumerate(env.get("steps", []), 1):
        if isinstance(s, dict) and "run" in s:
            out.append({"name": s.get("name", "step-%d" % i), "run": s["run"], "destructive": bool(s.get("destructive"))})
        else:
            out.append({"name": "step-%d" % i, "run": s, "destructive": False})
    return out


def get_env(cfg, name):
    env = (cfg["deploy"]["environments"] or {}).get(name)
    if not env:
        print("unknown environment '%s' (configured: %s)" % (name, ", ".join(cfg["deploy"]["environments"]) or "none"))
    return env


def local_checks(cfg, env, root, skip_ready):
    """No command execution: env var names, tools, forbidden patterns, readiness."""
    probs = []
    for v in env.get("requiredEnv", []):
        if not os.environ.get(v):
            probs.append("required environment variable not set: %s" % v)
    for t in env.get("requiredTools", []):
        if not shutil.which(t):
            probs.append("required tool not found: %s" % t)
    texts = [cmd_text(s["run"]) for s in norm_steps(env)] + [cmd_text(c) for c in env.get("preflight", []) + env.get("verify", [])]
    for pat in cfg["deploy"]["forbiddenPatterns"]:
        for t in texts:
            if re.search(pat, t):
                probs.append("a command matches forbidden pattern /%s/" % pat)
                break
    if not skip_ready:
        ok, ready = auto_gate.verify(cfg) if cfg["modules"].get("workflow") else (True, [])
        if not ok:
            probs += ["readiness: " + r for r in ready]
        if git(["status", "--porcelain", "--untracked-files=no"], root)[1]:
            probs.append("readiness: uncommitted tracked changes")
    return probs


def authorization(cfg, name, env, store, steps):
    """Return (ok, [reasons]) for executing against this environment."""
    why = []
    if env.get("authorized") is not True:
        why.append("environment '%s' is not authorized: set deploy.environments.%s.authorized=true in helmet.json (a human decision)" % (name, name))
    if env.get("kind") == "production":
        if not cfg["deploy"]["productionEnabled"]:
            why.append("production deployments are disabled: deploy.productionEnabled=false")
        if not store.approved("deploy:" + name):
            why.append("no fresh human approval: approval.py request deploy:%s \"<what/why>\" --class production, wait for the human, then decide" % name)
    for s in steps:
        g = auto_approval.match_gate(cfg, cmd_text(s["run"]))
        key = g["id"] if g else ("deploy:%s:%s" % (name, s["name"]) if s["destructive"] else None)
        if key and not store.approved(key):
            why.append("step '%s' needs approval (%s)" % (s["name"], g["message"] if g else "marked destructive"))
    return not why, why


def check_health(cfg, env):
    h = env.get("health")
    if not h or not h.get("url"):
        return True, "no health check configured"
    host = urllib.parse.urlparse(h["url"]).hostname or ""
    if host not in cfg["network"]["allowedHosts"]:
        return False, "host '%s' is not in automation.network.allowedHosts" % host
    last = ""
    for i in range(int(h.get("retries", 3))):
        try:
            with urllib.request.urlopen(h["url"], timeout=int(h.get("timeoutSeconds", 5))) as r:
                code, body = r.status, r.read(65536).decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            code, body = e.code, ""
        except (urllib.error.URLError, OSError) as e:
            code, body, last = None, "", "unreachable: %s" % getattr(e, "reason", e)
        if code is not None:
            exp = h.get("expectStatus", 200)
            exp = exp if isinstance(exp, list) else [exp]
            if code in exp and (not h.get("contains") or h["contains"] in body):
                return True, "GET %s -> %s" % (h["url"], code)
            last = "GET %s -> %s (expected %s)" % (h["url"], code, exp)
        if i + 1 < int(h.get("retries", 3)):
            time.sleep(float(h.get("intervalSeconds", 2)))
    return False, last


def run_steps(title, cmds, root):
    for c in cmds:
        name = c["name"] if isinstance(c, dict) else None
        cmd = c["run"] if isinstance(c, dict) else c
        print("== %s: %s" % (title, name or cmd_text(cmd)))
        rc, out = run_cmd(cmd, root)
        if rc != 0:
            print(tail(out, 20))
            print("FAILED (exit %d)" % rc)
            return False
    return True


def record_release(env_name, env, root):
    rc, rel = run_cmd(env.get("release", "git rev-parse HEAD"), root)
    rel = rel.strip().splitlines()[-1] if rc == 0 and rel.strip() else None
    if rel:
        d = read_json(releases_path(), {})
        lst = d.setdefault(env_name, [])
        if not lst or lst[-1] != rel:
            lst.append(rel)
        write_json(releases_path(), d)
    return rel


def do_rollback(cfg, name, env, root, execute, store):
    rb = env.get("rollback") or {"strategy": "none"}
    strat = rb.get("strategy", "none")
    rel = read_json(releases_path(), {}).get(name, [])
    previous = rel[-2] if len(rel) >= 2 else ""
    if strat == "none":
        print("no rollback configured for '%s' (deploy.environments.%s.rollback.strategy)" % (name, name))
        return 2
    if strat == "manual":
        print("manual rollback: " + (rb.get("instructions") or "(no instructions configured)"))
        return 0
    cmds = [[a.replace("{previous}", previous) for a in c] if isinstance(c, list) else c.replace("{previous}", previous) for c in rb.get("commands", [])]
    if any("{previous}" in cmd_text(c) for c in rb.get("commands", [])) and not previous:
        print("rollback needs a previous release but none is recorded (releases: %s)" % (", ".join(rel) or "none"))
        return 3
    print("rollback plan (previous release: %s):" % (previous or "n/a"))
    for c in cmds:
        print("  - " + cmd_text(c))
    if not execute:
        print("dry-run: add --execute to run")
        return 0
    if env.get("authorized") is not True:
        print("blocked: environment '%s' is not authorized" % name)
        return 3
    if env.get("kind") == "production" and not store.approved("rollback:" + name):
        print("blocked: production rollback needs approval key rollback:%s (approval.py request rollback:%s \"...\" --class production)" % (name, name))
        return 3
    return 0 if run_steps("rollback", cmds, root) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="deploy")
    ap.add_argument("action", choices=["plan", "preflight", "run", "health", "rollback", "releases"])
    ap.add_argument("env")
    ap.add_argument("--execute", action="store_true", help="really run commands (default: dry-run)")
    ap.add_argument("--skip-ready", action="store_true", help="skip readiness checks (never honored for production)")
    n = ap.parse_args(argv)
    cfg = acfg()
    root = repo_root()
    env = get_env(cfg, n.env)
    if not env:
        return 2
    store = auto_approval.Store(cfg)
    steps = norm_steps(env)
    skip = n.skip_ready and env.get("kind") != "production"

    if n.action == "releases":
        print("\n".join(read_json(releases_path(), {}).get(n.env, [])) or "(none recorded)")
        return 0
    if n.action == "health":
        ok, msg = check_health(cfg, env)
        print(("ok: " if ok else "FAILED: ") + msg)
        return 0 if ok else 1
    if n.action == "rollback":
        return do_rollback(cfg, n.env, env, root, n.execute, store)

    probs = local_checks(cfg, env, root, skip)
    ok_auth, why = authorization(cfg, n.env, env, store, steps)
    print("environment: %s (%s)" % (n.env, env.get("kind")))
    print("authorized to execute: %s" % ("yes" if ok_auth else "NO"))
    for w in why:
        print("  - " + w)
    for p in probs:
        print("  ! " + p)
    if n.action == "plan" or not n.execute:
        for c in env.get("preflight", []):
            print("preflight: " + cmd_text(c))
        for s in steps:
            print("step %-12s %s%s" % (s["name"], cmd_text(s["run"]), "  [destructive]" if s["destructive"] else ""))
        print("health: %s" % ((env.get("health") or {}).get("url") or "none"))
        print("rollback: %s" % (env.get("rollback") or {}).get("strategy", "none"))
        print("DRY-RUN: nothing was executed" + ("" if n.action == "plan" else " (add --execute)"))
        return 0 if not probs else 1
    if not ok_auth or probs:
        print("blocked: nothing was executed")
        return 3
    if n.action == "preflight":
        return 0 if run_steps("preflight", env.get("preflight", []), root) else 1
    if not run_steps("preflight", env.get("preflight", []), root) or not run_steps("deploy", steps, root):
        print("deploy failed; rollback plan:")
        do_rollback(cfg, n.env, env, root, bool((env.get("rollback") or {}).get("auto")), store)
        return 1
    ok, msg = check_health(cfg, env)
    print(("health ok: " if ok else "health FAILED: ") + msg)
    if ok:
        ok = run_steps("verify", env.get("verify", []), root)
    if not ok:
        print("verification failed; rollback plan:")
        do_rollback(cfg, n.env, env, root, bool((env.get("rollback") or {}).get("auto")), store)
        return 1
    print("deployed; release " + str(record_release(n.env, env, root)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
