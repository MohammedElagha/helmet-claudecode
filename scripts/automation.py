#!/usr/bin/env python3
"""Helmet automation CLI (stdlib only). One entry point for every automation module.

  automation.py [--root DIR] status | validate | init [--enable m,..] | enable m.. | disable m.. | scaffold rules|ci
  automation.py [--root DIR] rules|risk|approval|gate|deploy|ops <args...>

Modules (all OFF until enabled): rules, risk, approval, workflow, deploy, ops.
Also reachable as:  python3 bin/helmet.py automation <same arguments>
"""
import datetime
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from auto_common import DEFAULTS, MODULES, acfg, deep_merge, read_json, validate_config  # noqa: E402
from helmet_common import config_path  # noqa: E402

DISPATCH = {"rules": "auto_rules", "risk": "auto_risk", "approval": "auto_approval", "gate": "auto_gate", "deploy": "auto_deploy", "ops": "auto_ops"}
USER_KEYS = ["mode", "modules", "network", "rules", "risk", "approval", "workflow", "deploy", "ops"]


def template(profiles):
    """The automation block written by `init`: modules OFF, profile suggestions merged in."""
    d = DEFAULTS
    t = {
        "mode": d["mode"],
        "modules": dict(d["modules"]),
        "network": d["network"],
        "rules": {"protectedPaths": d["rules"]["protectedPaths"], "immutablePaths": [], "checks": []},
        "risk": {"base": "main", "signals": []},
        "approval": {"timeoutSeconds": 3600, "onTimeout": "hold", "gates": []},
        "workflow": {"base": "main", "branching": {"enabled": False, "enforce": False, "protected": ["main", "master"], "prefix": "feature/"},
                     "gate": {"useProjectCommands": True, "commands": [], "conditional": []}, "maxAttempts": 3},
        "deploy": {"productionEnabled": False, "forbiddenPatterns": [], "environments": {}},
        "ops": {"environments": {}, "logs": {}},
    }
    pdir = os.path.join(HERE, "..", "profiles")
    for p in profiles or []:
        s = (read_json(os.path.join(pdir, p, "profile.json"), {}) or {}).get("suggested", {}).get("automation", {})
        t["rules"]["immutablePaths"] += s.get("immutablePaths", [])
        t["rules"]["checks"] += s.get("rulesChecks", [])
        t["approval"]["gates"] += s.get("approvalGates", [])
        t["risk"]["signals"] += s.get("riskSignals", [])
        t["workflow"]["gate"]["conditional"] += s.get("gateConditional", [])
    for k in ("immutablePaths",):
        t["rules"][k] = list(dict.fromkeys(t["rules"][k]))
    return t


def load_raw():
    p = config_path()
    return p, (read_json(p, None) if os.path.exists(p) else None)


def save(path, data):
    if os.path.exists(path):
        rel = os.path.dirname(path)
        bdir = os.path.join(rel, "helmet" if os.path.basename(rel) == ".claude" else "", "backups", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
        os.makedirs(bdir, exist_ok=True)
        shutil.copy2(path, os.path.join(bdir, "helmet.json"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2)
        f.write("\n")


def cmd_init(args):
    enable = []
    if "--enable" in args:
        i = args.index("--enable")
        enable = [m for m in (args[i + 1] if i + 1 < len(args) else "").split(",") if m]
    bad = [m for m in enable if m not in MODULES]
    if bad:
        print("unknown module(s): %s (valid: %s)" % (", ".join(bad), ", ".join(MODULES)))
        return 2
    path, cfg = load_raw()
    if cfg is None and os.path.exists(path):
        print("%s is not valid JSON; not touching it." % path)
        return 2
    cfg = cfg or {"schema": 1}
    if "automation" in cfg:
        print("automation block already present in %s (kept; use enable/disable to change modules)" % path)
    else:
        cfg["automation"] = template(cfg.get("profiles"))
        print("added automation block to %s (all modules OFF)" % path)
    for m in enable:
        cfg["automation"].setdefault("modules", {})[m] = True
    save(path, cfg)
    if enable:
        print("enabled: " + ", ".join(enable))
    return 0


def cmd_toggle(args, value):
    bad = [m for m in args if m not in MODULES]
    if bad or not args:
        print("usage: %s <module...>  (valid: %s)" % ("enable" if value else "disable", ", ".join(MODULES)))
        return 2
    path, cfg = load_raw()
    if cfg is None:
        print("no helmet.json found; run `helmet.py init` and `automation init` first")
        return 2
    if "automation" not in cfg:
        cfg["automation"] = template(cfg.get("profiles"))
    for m in args:
        cfg["automation"].setdefault("modules", {})[m] = value
    save(path, cfg)
    print("%s: %s" % ("enabled" if value else "disabled", ", ".join(args)))
    return 0


def cmd_status():
    cfg = acfg()
    path, raw = load_raw()
    print("config: %s%s" % (path, "" if raw is not None else " (missing)"))
    print("automation block: %s" % ("present" if raw and "automation" in raw else "absent (defaults: everything off)"))
    print("mode: %s" % cfg["mode"])
    for m in MODULES:
        print("  %-9s %s" % (m, "ON" if cfg["modules"].get(m) else "off"))
    dep = cfg["deploy"]["environments"]
    print("deploy environments: %s | production enabled: %s" % (", ".join("%s(%s%s)" % (k, v.get("kind"), ", authorized" if v.get("authorized") is True else "") for k, v in dep.items()) or "none", cfg["deploy"]["productionEnabled"]))
    return 0


def cmd_validate():
    probs = validate_config(acfg())
    print("\n".join("PROBLEM " + p for p in probs) or "automation config ok")
    return 1 if probs else 0


def cmd_scaffold(args):
    what = args[0] if args else ""
    root = os.environ.get("HELMET_PROJECT_DIR") or os.getcwd()
    src_root = os.path.join(HERE, "..", "templates")
    if what == "rules":
        src, dst = os.path.join(src_root, "rules"), os.path.join(root, *acfg()["rules"]["dir"].split("/"))
    elif what == "ci":
        src, dst = os.path.join(src_root, "ci"), os.path.join(root, ".github", "workflows")
    else:
        print("usage: scaffold rules|ci")
        return 2
    if not os.path.isdir(src):
        print("templates not found at %s" % src)
        return 2
    os.makedirs(dst, exist_ok=True)
    for fn in sorted(os.listdir(src)):
        target = os.path.join(dst, fn)
        if os.path.exists(target):
            print("kept     %s (exists)" % os.path.relpath(target, root))
        else:
            shutil.copy2(os.path.join(src, fn), target)
            print("created  %s" % os.path.relpath(target, root))
    return 0


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args[:1] == ["--root"] and len(args) >= 2:
        root = os.path.abspath(args[1])
        os.environ["HELMET_PROJECT_DIR"] = root
        os.environ["CLAUDE_PROJECT_DIR"] = root
        os.chdir(root)
        args = args[2:]
    if not args or args[0] in ("-h", "--help"):
        print(__doc__)
        return 0
    cmd, rest = args[0], args[1:]
    if cmd in DISPATCH:
        mod = __import__(DISPATCH[cmd])
        return mod.main(rest) or 0
    if cmd == "status":
        return cmd_status()
    if cmd == "validate":
        return cmd_validate()
    if cmd == "init":
        return cmd_init(rest)
    if cmd in ("enable", "disable"):
        return cmd_toggle(rest, cmd == "enable")
    if cmd == "scaffold":
        return cmd_scaffold(rest)
    print("unknown command '%s'\n%s" % (cmd, __doc__))
    return 2


if __name__ == "__main__":
    sys.exit(main())
