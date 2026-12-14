"""Shared helpers for Helmet automation modules (stdlib only, Python 3.8+).

Configuration lives under the ``automation`` key of helmet.json. Every module is
OFF unless enabled, so projects that never opt in see no behavior change.
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helmet_common import ensure_state_dir, load_config, match_any, project_dir, state_dir  # noqa: E402,F401

LEVELS = ["LOW", "MEDIUM", "HIGH", "CRITICAL", "EXTREME"]
MODULES = ["rules", "risk", "approval", "workflow", "deploy", "ops"]

DEFAULTS = {
    "mode": "AUTONOMOUS",
    "modules": {m: False for m in MODULES},
    "network": {"allowedHosts": ["localhost", "127.0.0.1", "::1"]},
    "rules": {
        "protectedPaths": [".env", ".env.*", "**/*.pem", "**/id_rsa*"],
        "protectedExceptions": [".env.example", ".env.sample"],
        "immutablePaths": [],
        "checks": [],
        "dir": ".claude/rules",
    },
    "risk": {
        "base": "main",
        "exclude": ["docs/**", ".claude/**", ".helmet/**", "**/*.md"],
        "useDefaultSignals": True,
        "signals": [],
        "lowPatterns": [],
        "semantic": {"enabled": True, "useDefaults": True, "signals": []},
        "size": {"files": 20, "lines": 400},
        "approvalAtOrAbove": "EXTREME",
        "policy": {
            "LOW": {"required": [], "optional": []},
            "MEDIUM": {"required": ["functional", "review"], "optional": []},
            "HIGH": {"required": ["functional", "review", "security"], "optional": ["e2e", "performance"]},
            "CRITICAL": {"required": ["functional", "review", "security", "e2e", "performance"], "optional": []},
            "EXTREME": {"required": ["functional", "review", "security", "e2e", "performance"], "optional": []},
        },
    },
    "approval": {
        "timeoutSeconds": 3600,
        "onTimeout": "hold",
        "gateAction": "block",
        "inferFromMemory": True,
        "memoryFile": ".claude/helmet/decisions.md",
        "useDefaultGates": True,
        "gates": [],
        "checkpointAllow": ["docs/**", ".claude/**", ".helmet/**", "**/*.md"],
    },
    "workflow": {
        "base": "main",
        "branching": {"enabled": False, "enforce": False, "protected": ["main", "master"], "prefix": "feature/"},
        "gate": {"useProjectCommands": True, "commands": [], "conditional": []},
        "maxAttempts": 3,
        "sequential": ["performance"],
        "optionalSkills": {},
    },
    "deploy": {"productionEnabled": False, "forbiddenPatterns": [], "environments": {}},
    "ops": {
        "environments": {},
        "logs": {},
        "thresholds": {"loadPerCpu": 1.5, "memoryPercent": 90, "diskPercent": 90, "slowMs": 1000},
    },
}

# Generic, stack-neutral commands that always need a human when the approval module is on.
DEFAULT_GATES = [
    {"id": "force-push", "class": "irreversible", "message": "force push rewrites shared history",
     "pattern": r"git\s+push\b.*(--force\b|--force-with-lease\b|\s-f(\s|$)|\s\+\S)"},
    {"id": "hard-reset", "class": "irreversible", "message": "git reset --hard discards work",
     "pattern": r"git\s+reset\s+--hard"},
    {"id": "git-clean", "class": "irreversible", "message": "git clean -f deletes untracked files",
     "pattern": r"git\s+clean\s+-[a-z]*f"},
    {"id": "history-rewrite", "class": "irreversible", "message": "history rewrite", "pattern": r"git\s+filter-(branch|repo)"},
    {"id": "recursive-delete", "class": "irreversible", "message": "recursive delete of a broad or critical path",
     "pattern": r"\brm\s+-[a-z]*r[a-z]*\s+(/|~|\.|\.\.|\$HOME)(\s|$)"},
    {"id": "drop-database", "class": "irreversible", "message": "dropping a database or schema",
     "pattern": r"(?i)\bdrop\s+(database|schema)\b"},
]


def deep_merge(base, over):
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def acfg(project=None):
    """Effective automation config (defaults + helmet.json -> automation)."""
    cfg = load_config(project)
    raw = cfg.get("automation") if isinstance(cfg.get("automation"), dict) else {}
    out = deep_merge(DEFAULTS, raw)
    out["_project"] = cfg
    return out


def enabled(cfg, module):
    return bool((cfg.get("modules") or {}).get(module))


def level_index(level):
    try:
        return LEVELS.index(str(level).upper())
    except ValueError:
        return -1


def max_level(a, b):
    return a if level_index(a) >= level_index(b) else b


def now():
    t = os.environ.get("HELMET_TEST_NOW")
    return int(t) if t else int(time.time())


def git(args, cwd=None):
    try:
        p = subprocess.run(["git"] + list(args), cwd=cwd or project_dir(), capture_output=True, text=True)
        return p.returncode, p.stdout.strip()
    except OSError:
        return 127, ""


def repo_root(cwd=None):
    rc, out = git(["rev-parse", "--show-toplevel"], cwd)
    return out if rc == 0 and out else (cwd or project_dir())


def current_branch(cwd=None):
    rc, out = git(["rev-parse", "--abbrev-ref", "HEAD"], cwd)
    return out if rc == 0 else ""


def merge_base(base, cwd=None):
    rc, out = git(["merge-base", "HEAD", base], cwd)
    if rc == 0 and out:
        return out
    rc, out = git(["rev-parse", "--verify", "-q", "HEAD"], cwd)
    return out if rc == 0 and out else None


def changed_files(base, cwd=None, exclude=None):
    """Files changed vs the merge-base with ``base`` plus untracked files (posix paths)."""
    names = set()
    mb = merge_base(base, cwd)
    if mb:
        rc, out = git(["diff", "--name-only", "--diff-filter=ACMRD", mb], cwd)
        names.update(out.splitlines() if rc == 0 else [])
    rc, out = git(["ls-files", "--others", "--exclude-standard"], cwd)
    names.update(out.splitlines() if rc == 0 else [])
    names = {n.strip().replace("\\", "/") for n in names if n.strip()}
    if exclude:
        names = {n for n in names if not match_any(n, exclude)}
    return sorted(names)


def changed_lines(base, files, cwd=None):
    mb = merge_base(base, cwd)
    if not mb or not files:
        return 0
    rc, out = git(["diff", "--numstat", mb, "--"] + list(files), cwd)
    total = 0
    for line in out.splitlines() if rc == 0 else []:
        a = line.split("\t")
        if len(a) >= 2 and a[0].isdigit() and a[1].isdigit():
            total += int(a[0]) + int(a[1])
    # untracked files are invisible to `git diff`: count their lines as additions
    rc, un = git(["ls-files", "--others", "--exclude-standard", "--"] + list(files), cwd)
    root = repo_root(cwd)
    for f in un.splitlines() if rc == 0 else []:
        try:
            with open(os.path.join(root, f), "rb") as fh:
                data = fh.read()
            if b"\0" not in data[:8000]:
                total += data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)
        except OSError:
            pass
    return total


def fingerprint(cwd=None):
    """Content hash of every file changed vs the merge-base with the base branch (committed, staged,
    unstaged or untracked). Independent of HEAD and of commit/stage state, so committing already
    verified content keeps its quality marker valid; any content change invalidates it."""
    h = hashlib.sha256()
    try:
        base = acfg()["workflow"].get("base") or "main"
    except Exception:
        base = "main"
    mb = merge_base(base, cwd)
    h.update((mb or "nohead").encode())
    names = set()
    rc, out = git(["diff", "--name-only", mb or "HEAD"], cwd)
    names.update(out.splitlines() if rc == 0 else [])
    rc, out = git(["ls-files", "--others", "--exclude-standard"], cwd)
    names.update(out.splitlines() if rc == 0 else [])
    root = repo_root(cwd)
    for f in sorted(n.replace("\\", "/") for n in names if n.strip()):
        if f.startswith((".claude/helmet/", ".helmet/")):
            continue  # Helmet's own state/backups must not change the revision identity
        h.update(f.encode())
        try:
            with open(os.path.join(root, f), "rb") as fh:
                h.update(fh.read())
        except OSError:
            h.update(b"<absent>")
    return h.hexdigest()[:16]


def run_cmd(cmd, cwd=None, env=None, timeout=None):
    """Run a configured command. A string runs in the shell; a list runs as argv (no shell)."""
    e = dict(os.environ)
    e.update(env or {})
    try:
        if isinstance(cmd, (list, tuple)):
            p = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True, env=e, timeout=timeout)
        else:
            p = subprocess.run(str(cmd), cwd=cwd, shell=True, capture_output=True, text=True, env=e, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired:
        return 124, "timed out after %ss" % timeout
    except OSError as exc:
        return 127, str(exc)


def cmd_text(cmd):
    return " ".join(str(c) for c in cmd) if isinstance(cmd, (list, tuple)) else str(cmd)


def tail(text, n=15):
    return "\n".join(text.strip().splitlines()[-n:])


def auto_state(project=None):
    d = os.path.join(state_dir(project), "automation")
    ensure_state_dir(os.path.dirname(d))
    os.makedirs(d, exist_ok=True)
    return d


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")


def emit(obj, as_json):
    if as_json:
        print(json.dumps(obj, indent=2, sort_keys=True))
        return
    if isinstance(obj, dict):
        for k, v in obj.items():
            print("%s: %s" % (k, v if not isinstance(v, (list, dict)) else json.dumps(v)))
    else:
        print(obj)


def validate_config(cfg):
    """Return a list of human-readable problems in the automation config."""
    p = []
    if str(cfg.get("mode", "")).upper() not in ("AUTONOMOUS", "HUMAN_GUIDED"):
        p.append("mode must be AUTONOMOUS or HUMAN_GUIDED")
    for m in (cfg.get("modules") or {}):
        if m not in MODULES:
            p.append("unknown module '%s' (valid: %s)" % (m, ", ".join(MODULES)))
    if str(cfg["risk"].get("approvalAtOrAbove", "")).upper() not in LEVELS:
        p.append("risk.approvalAtOrAbove must be one of %s" % ", ".join(LEVELS))
    for lv in cfg["risk"].get("policy", {}):
        if lv.upper() not in LEVELS:
            p.append("risk.policy has unknown level '%s'" % lv)
    if cfg["approval"].get("onTimeout") not in ("hold", "reject"):
        p.append("approval.onTimeout must be 'hold' or 'reject' (a timeout can never authorize an action)")
    if cfg["approval"].get("gateAction") not in ("block", "ask"):
        p.append("approval.gateAction must be 'block' or 'ask'")
    if not isinstance(cfg["approval"].get("timeoutSeconds"), int) or cfg["approval"]["timeoutSeconds"] < 0:
        p.append("approval.timeoutSeconds must be a non-negative integer")
    import re
    for where, items in (("rules.checks", cfg["rules"].get("checks", [])), ("approval.gates", cfg["approval"].get("gates", []))):
        for i, it in enumerate(items):
            try:
                re.compile(it.get("pattern", ""))
            except (re.error, AttributeError):
                p.append("%s[%d] has an invalid regex" % (where, i))
    for name, env in (cfg["deploy"].get("environments") or {}).items():
        if env.get("kind") not in ("staging", "production", "development", "test"):
            p.append("deploy.environments.%s.kind must be staging|production|development|test" % name)
        if env.get("kind") == "production" and env.get("authorized") is not True:
            pass  # allowed: simply not executable until authorized
    return p
