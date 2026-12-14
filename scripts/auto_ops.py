"""Staging and operations automation: environment checks, smoke tests, log analysis, resource snapshots.

What this IS: local, dependency-free checks driven by automation.ops in helmet.json.
What it is NOT: a monitoring platform. There is no agent, alerting, tracing or metrics backend;
for those use your own tooling and point smoke/commands at it.
CLI: auto_ops.py env-check|smoke|watch <env>    auto_ops.py logs <name|path> [--tail N]
     auto_ops.py resources [--json]             auto_ops.py watch <env> [--count N] [--interval S]
Exit: 0 ok | 1 failed or bottleneck candidates found | 2 usage/config
"""
import argparse
import collections
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

from auto_common import acfg, auto_state, cmd_text, now, repo_root, run_cmd, tail

NORMALIZE = [(re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I), "<uuid>"),
             (re.compile(r"0x[0-9a-f]+", re.I), "<hex>"), (re.compile(r"\b\d{4}-\d\d-\d\d[T ]\d\d:\d\d:\d\d\S*"), "<ts>"),
             (re.compile(r"\d+"), "N")]


def get_env(cfg, name):
    env = (cfg["ops"]["environments"] or {}).get(name)
    if not env:
        print("unknown ops environment '%s' (configured: %s)" % (name, ", ".join(cfg["ops"]["environments"]) or "none"))
    return env


def env_check(cfg, env):
    res = []
    for v in env.get("requiredEnv", []):
        res.append((bool(os.environ.get(v)), "env var %s %s" % (v, "set" if os.environ.get(v) else "NOT SET")))
    for t in env.get("requiredTools", []):
        res.append((bool(shutil.which(t)), "tool %s %s" % (t, "found" if shutil.which(t) else "NOT FOUND")))
    if env.get("minDiskFreeGB") is not None:
        free = shutil.disk_usage(repo_root()).free / 1e9
        res.append((free >= float(env["minDiskFreeGB"]), "disk free %.1f GB (min %s)" % (free, env["minDiskFreeGB"])))
    return res


def http_check(cfg, c):
    host = urllib.parse.urlparse(c["url"]).hostname or ""
    if host not in cfg["network"]["allowedHosts"]:
        return False, "host '%s' not in automation.network.allowedHosts" % host
    t0 = time.time()
    try:
        with urllib.request.urlopen(c["url"], timeout=int(c.get("timeoutSeconds", 5))) as r:
            code, body = r.status, r.read(65536).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        code, body = e.code, ""
    except (urllib.error.URLError, OSError) as e:
        return False, "unreachable: %s" % getattr(e, "reason", e)
    exp = c.get("expectStatus", 200)
    exp = exp if isinstance(exp, list) else [exp]
    ms = int((time.time() - t0) * 1000)
    ok = code in exp and (not c.get("contains") or c["contains"] in body)
    return ok, "%s -> %s in %dms%s" % (c["url"], code, ms, "" if ok else " (expected %s%s)" % (exp, ", containing text" if c.get("contains") else ""))


def smoke(cfg, env, root):
    res = []
    for c in env.get("smoke", []):
        name = c.get("name", c.get("url") or cmd_text(c.get("command", "?")))
        if c.get("url"):
            ok, msg = http_check(cfg, c)
        elif c.get("command"):
            rc, out = run_cmd(c["command"], root, timeout=int(c.get("timeoutSeconds", 60)))
            ok, msg = rc == int(c.get("expectExit", 0)), "exit %d%s" % (rc, "" if rc == 0 else ": " + tail(out, 3))
        else:
            ok, msg = False, "smoke entry needs 'url' or 'command'"
        res.append((ok, "%s: %s" % (name, msg)))
    if not res:
        res.append((False, "no smoke checks configured (automation.ops.environments.<env>.smoke)"))
    return res


def analyze_log(cfg, spec, tail_n):
    path = spec["path"]
    err = re.compile(spec.get("errorPattern", r"(?i)\b(error|critical|fatal|exception)\b"))
    warn = re.compile(spec.get("warnPattern", r"(?i)\bwarn(ing)?\b"))
    slow = re.compile(spec["slowPattern"]) if spec.get("slowPattern") else None
    slow_ms = float(spec.get("slowMs", cfg["ops"]["thresholds"]["slowMs"]))
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    if tail_n:
        lines = lines[-tail_n:]
    errs, warns, sigs, slows = 0, 0, collections.Counter(), collections.defaultdict(list)
    for ln in lines:
        if err.search(ln):
            errs += 1
            sig = ln.strip()[:200]
            for rx, rep in NORMALIZE:
                sig = rx.sub(rep, sig)
            sigs[sig] += 1
        elif warn.search(ln):
            warns += 1
        if slow:
            m = slow.search(ln)
            if m and "ms" in m.groupdict() and float(m.group("ms")) >= slow_ms:
                slows[m.groupdict().get("path") or "?"].append(float(m.group("ms")))
    top_slow = sorted(((sum(v) / len(v), len(v), k) for k, v in slows.items()), reverse=True)[:5]
    return {"lines": len(lines), "errors": errs, "warnings": warns, "topErrorSignatures": sigs.most_common(5),
            "slowEndpoints": [{"path": k, "avgMs": round(a), "count": c} for a, c, k in top_slow], "slowThresholdMs": slow_ms}


def resources(cfg):
    th = cfg["ops"]["thresholds"]
    snap, flags = {}, []
    du = shutil.disk_usage(repo_root())
    snap["diskPercent"] = round(100.0 * du.used / du.total, 1)
    if snap["diskPercent"] >= th["diskPercent"]:
        flags.append("disk at %s%% (>= %s%%)" % (snap["diskPercent"], th["diskPercent"]))
    if hasattr(os, "getloadavg"):
        per = os.getloadavg()[0] / (os.cpu_count() or 1)
        snap["loadPerCpu"] = round(per, 2)
        if per >= th["loadPerCpu"]:
            flags.append("load %.2f per CPU (>= %s)" % (per, th["loadPerCpu"]))
    try:
        mem = {}
        with open("/proc/meminfo") as f:
            for ln in f:
                k, v = ln.split(":", 1)
                mem[k] = int(v.split()[0])
        used = 100.0 * (1 - mem["MemAvailable"] / mem["MemTotal"])
        snap["memoryPercent"] = round(used, 1)
        if used >= th["memoryPercent"]:
            flags.append("memory at %.1f%% (>= %s%%)" % (used, th["memoryPercent"]))
    except (OSError, KeyError, ValueError):
        snap["memoryPercent"] = None  # not available on this platform
    return snap, flags


def show(results):
    for ok, msg in results:
        print("%s %s" % ("ok  " if ok else "FAIL", msg))
    return 0 if all(ok for ok, _ in results) else 1


def main(argv=None):
    ap = argparse.ArgumentParser(prog="ops")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for c in ("env-check", "smoke"):
        sub.add_parser(c).add_argument("env")
    w = sub.add_parser("watch")
    w.add_argument("env")
    w.add_argument("--count", type=int, default=1)
    w.add_argument("--interval", type=float, default=30)
    lg = sub.add_parser("logs")
    lg.add_argument("target")
    lg.add_argument("--tail", type=int, default=0)
    lg.add_argument("--json", action="store_true")
    r = sub.add_parser("resources")
    r.add_argument("--json", action="store_true")
    n = ap.parse_args(argv)
    cfg = acfg()
    root = repo_root()
    if n.cmd == "resources":
        snap, flags = resources(cfg)
        print(json.dumps({"snapshot": snap, "bottleneckCandidates": flags}, indent=2) if n.json else "%s\n%s" % (snap, "\n".join("BOTTLENECK? " + f for f in flags) or "no threshold exceeded"))
        return 1 if flags else 0
    if n.cmd == "logs":
        spec = cfg["ops"]["logs"].get(n.target) or {"path": n.target}
        if not os.path.isfile(spec["path"]):
            print("log file not found: " + spec["path"])
            return 2
        rep = analyze_log(cfg, spec, n.tail)
        if n.json:
            print(json.dumps(rep, indent=2))
        else:
            print("lines=%(lines)d errors=%(errors)d warnings=%(warnings)d" % rep)
            for sig, c in rep["topErrorSignatures"]:
                print("  %4dx %s" % (c, sig))
            for s in rep["slowEndpoints"]:
                print("  slow: %(path)s avg %(avgMs)dms (%(count)d requests >= %(thr)dms)" % dict(s, thr=rep["slowThresholdMs"]))
        return 1 if rep["errors"] else 0
    env = get_env(cfg, n.env)
    if not env:
        return 2
    if n.cmd == "env-check":
        return show(env_check(cfg, env))
    if n.cmd == "smoke":
        return show(smoke(cfg, env, root))
    rc = 0
    out = os.path.join(auto_state(), "ops-%s.jsonl" % n.env)
    for i in range(max(1, n.count)):
        res = smoke(cfg, env, root)
        snap, flags = resources(cfg)
        with open(out, "a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now(), "smoke": [[ok, m] for ok, m in res], "resources": snap, "flags": flags}) + "\n")
        rc |= show(res) | (1 if flags else 0)
        if i + 1 < n.count:
            time.sleep(n.interval)
    print("samples appended to " + os.path.relpath(out, root))
    return rc


if __name__ == "__main__":
    sys.exit(main())
