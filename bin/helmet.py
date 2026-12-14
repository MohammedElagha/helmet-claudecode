#!/usr/bin/env python3
"""Helmet multi-agent engineering toolkit - dynamic detector and installer (Python 3.8+, stdlib only).

Supports: Claude Code (claude), OpenCode (opencode), Google Antigravity (antigravity/agy), OpenAI Codex (codex).
Commands: detect | init | install | update | uninstall | validate | doctor | version
Safety: dry-run support, never overwrites silently (conflicts are skipped unless --force,
and forced overwrites are backed up), idempotent, hash manifest, global scope only with
--approve-global, no network access, no system dependency installs, no telemetry.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import shutil
import sys

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(SRC, "scripts"))
from agent_adapters import (  # noqa: E402
    ALL_AGENTS,
    build_antigravity_hooks,
    build_codex_hooks,
    build_opencode_plugin_js,
    compile_agent_antigravity,
    compile_agent_codex,
    compile_agent_opencode,
    compile_skill_shared,
    detect_agents,
    parse_agents_arg,
)

MARK_BEGIN, MARK_END = "<!-- helmet:begin -->", "<!-- helmet:end -->"
HOOK_MARKER = "scripts/"
HELMET_HOOK_MARKERS = ("helmet/scripts/", ".helmet/scripts/")
SKIP_DIRS = {
    ".git", "node_modules", "vendor", ".venv", "venv", "__pycache__", "dist", "build",
    "target", ".next", ".claude", ".helmet", ".opencode", ".codex", ".agents", ".agent",
    ".idea", ".gradle", "bin", "obj",
}
RUNTIME_SKIP = {"__pycache__", "node_modules", "package-lock.json", ".DS_Store"}


# ---------------------------------------------------------------- utilities
def sha(path_or_bytes):
    if isinstance(path_or_bytes, bytes):
        return hashlib.sha256(path_or_bytes).hexdigest()
    with open(path_or_bytes, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def read_text(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def version():
    try:
        return read_text(os.path.join(SRC, "VERSION")).strip()
    except OSError:
        return "0.0.0"


def is_helmet_hook_cmd(cmd):
    return any(m in (cmd or "") for m in HELMET_HOOK_MARKERS)


def resolve_runtime_layout(root, target_agents=None):
    """Choose runtime & config paths: .claude/helmet if claude is active or already installed, else .helmet."""
    claude_manifest = os.path.join(root, ".claude", "helmet", "manifest.json")
    claude_cfg = os.path.join(root, ".claude", "helmet.json")
    alt_manifest = os.path.join(root, ".helmet", "manifest.json")
    alt_cfg = os.path.join(root, ".helmet", "helmet.json")
    if target_agents is not None:
        if "claude" in target_agents or os.path.exists(claude_manifest) or os.path.exists(claude_cfg):
            return ".claude/helmet", ".claude/helmet.json"
        return ".helmet", ".helmet/helmet.json"
    if os.path.exists(claude_manifest) or os.path.exists(claude_cfg):
        return ".claude/helmet", ".claude/helmet.json"
    if os.path.exists(alt_manifest) or os.path.exists(alt_cfg):
        return ".helmet", ".helmet/helmet.json"
    return ".claude/helmet", ".claude/helmet.json"


class Ctx:
    def __init__(self, a, target_agents=None):
        self.dry = getattr(a, "dry_run", False)
        self.force = getattr(a, "force", False)
        self.scope = getattr(a, "scope", "project")
        if self.scope == "global":
            if not getattr(a, "approve_global", False):
                die("global scope modifies user home agent configs for every project. Re-run with --approve-global to confirm.")
            self.root = os.path.expanduser("~")
        else:
            self.root = os.path.abspath(getattr(a, "root", None) or os.getcwd())
        self.claude = os.path.join(self.root, ".claude")
        self.runtime_rel, self.config_rel = resolve_runtime_layout(self.root, target_agents)
        self.home = os.path.join(self.root, *self.runtime_rel.split("/"))
        self.config_path = os.path.join(self.root, *self.config_rel.split("/"))
        self.manifest_path = os.path.join(self.home, "manifest.json")
        self.stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.backup_dir = os.path.join(self.home, "backups", self.stamp)
        self.python = getattr(a, "python", None) or ("python" if sys.platform == "win32" else "python3")
        self.log = []

    def say(self, kind, msg):
        self.log.append((kind, msg))
        print("%-9s %s" % (kind, msg))


def die(msg, code=2):
    sys.stderr.write("helmet: " + msg + "\n")
    sys.exit(code)


# ---------------------------------------------------------------- detection
def walk_files(root, max_depth=3, cap=20000):
    out = []
    base = root.rstrip(os.sep).count(os.sep)
    for dp, dns, fns in os.walk(root):
        depth = dp.count(os.sep) - base
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".")] if depth < max_depth else []
        for fn in fns:
            out.append(os.path.relpath(os.path.join(dp, fn), root).replace(os.sep, "/"))
            if len(out) >= cap:
                return out
    return out


def glob_re(pat):
    p = re.escape(pat).replace(r"\*\*/", "(?:.*/)?").replace(r"\*\*", ".*").replace(r"\*", "[^/]*")
    return re.compile("^" + p + "$")


def load_profiles(src=SRC):
    out = {}
    pdir = os.path.join(src, "profiles")
    for n in sorted(os.listdir(pdir)) if os.path.isdir(pdir) else []:
        d = read_json(os.path.join(pdir, n, "profile.json"))
        if d:
            out[n] = d
    return out


def first_text(root, files, name):
    for f in files:
        if f == name or f.endswith("/" + name):
            try:
                with open(os.path.join(root, f), encoding="utf-8", errors="ignore") as fh:
                    return fh.read()
            except OSError:
                return ""
    return None


DOC_PATHS = {
    "features": "docs/FEATURES.md",
    "architecture": "docs/ARCHITECTURE.md",
    "gotchas": "docs/GOTCHAS.md",
    "api": "docs/API.md",
    "database": "docs/DATABASE.md",
    "testing": "docs/TESTING.md",
}


def detect(root):
    files = walk_files(root)
    found, evidence = [], {}
    for name, prof in load_profiles().items():
        ev = []
        d = prof.get("detect", {})
        for g in d.get("files", []):
            rx = glob_re(g)
            hit = next((f for f in files if rx.match(f) or rx.match(os.path.basename(f))), None)
            if hit:
                ev.append("file: " + hit)
        for t in d.get("text", []):
            txt = first_text(root, files, t["file"])
            if txt and re.search(t["pattern"], txt):
                ev.append("%s matches /%s/" % (t["file"], t["pattern"]))
        if ev:
            found.append(name)
            evidence[name] = ev[:4]
    agent_info = detect_agents(root)
    return {
        "root": root,
        "agents": agent_info,
        "profiles": found,
        "evidence": evidence,
        "commands": detect_commands(root, files, found),
        "docs": {k: os.path.exists(os.path.join(root, p)) for k, p in DOC_PATHS.items()},
        "claudeMd": os.path.exists(os.path.join(root, "CLAUDE.md")),
        "agentsMd": os.path.exists(os.path.join(root, "AGENTS.md")),
        "existingHelmetConfig": os.path.exists(os.path.join(root, ".claude", "helmet.json")) or os.path.exists(os.path.join(root, ".helmet", "helmet.json")),
    }


def detect_commands(root, files, profiles):
    cmds = {"test": None, "lint": None, "build": None, "format": None, "dev": None}
    pj = read_json(os.path.join(root, "package.json"), {}) or {}
    scripts = pj.get("scripts", {}) if isinstance(pj, dict) else {}
    if scripts:
        pm = "npm"
        for lock, m in (("pnpm-lock.yaml", "pnpm"), ("yarn.lock", "yarn"), ("bun.lockb", "bun")):
            if os.path.exists(os.path.join(root, lock)):
                pm = m
        for key, names in (("test", ["test"]), ("lint", ["lint"]), ("build", ["build"]), ("format", ["format"]), ("dev", ["dev", "start"])):
            for n in names:
                if n in scripts:
                    cmds[key] = pm + (" test" if (n == "test" and pm in ("npm", "yarn")) else " run " + n)
                    break
    cj = read_json(os.path.join(root, "composer.json"), {}) or {}
    cs = cj.get("scripts", {}) if isinstance(cj, dict) else {}
    ctext = json.dumps(cj)
    if "laravel" in profiles:
        cmds["test"] = cmds["test"] or "php artisan test"
        if "laravel/pint" in ctext and os.path.exists(os.path.join(root, "vendor", "bin", "pint")):
            cmds["lint"] = cmds["lint"] or "vendor/bin/pint --test"
    elif "test" in cs:
        cmds["test"] = cmds["test"] or "composer test"
    if "go" in profiles:
        cmds["test"] = cmds["test"] or "go test ./..."
        cmds["lint"] = cmds["lint"] or "go vet ./..."
    if "dotnet" in profiles:
        cmds["test"] = cmds["test"] or "dotnet test"
    if "java" in profiles:
        if os.path.exists(os.path.join(root, "pom.xml")):
            cmds["test"] = cmds["test"] or ("./mvnw -q test" if os.path.exists(os.path.join(root, "mvnw")) else "mvn -q test")
        elif any(os.path.exists(os.path.join(root, g)) for g in ("build.gradle", "build.gradle.kts")):
            cmds["test"] = cmds["test"] or ("./gradlew test" if os.path.exists(os.path.join(root, "gradlew")) else "gradle test")
    if "python" in profiles:
        blob = "".join((first_text(root, files, n) or "") for n in ("pyproject.toml", "requirements.txt", "setup.cfg", "Pipfile"))
        if re.search(r"pytest", blob):
            cmds["test"] = cmds["test"] or "pytest"
        if re.search(r"\bruff\b", blob):
            cmds["lint"] = cmds["lint"] or "ruff check ."
    mk = first_text(root, [f for f in files if "/" not in f], "Makefile")
    if mk:
        for key in ("test", "lint", "build"):
            if cmds[key] is None and re.search(r"^%s\s*:" % key, mk, re.M):
                cmds[key] = "make " + key
    return cmds


# ---------------------------------------------------------------- config
def default_perf_commands(profiles, runtime_rel=".claude/helmet"):
    c = [
        "python3 %s/perf/http_latency.py" % runtime_rel,
        "python3 %s/perf/load.py" % runtime_rel,
        "python3 %s/perf/resources.py" % runtime_rel,
        "python3 %s/perf/score.py" % runtime_rel,
        "node %s/perf/bench.mjs" % runtime_rel,
    ]
    if "laravel" in profiles:
        c += [
            "PERF_ISOLATED=1 php %s/profiles/laravel/perf/db-stats.php" % runtime_rel,
            "PERF_ISOLATED=1 php %s/profiles/laravel/perf/profile-request.php" % runtime_rel,
        ]
    return c


def build_config(det, profiles, perf, runtime_rel=".claude/helmet", agents=None):
    cmds = det["commands"]
    profs = load_profiles()
    tests = [c for c in (cmds.get("test"), cmds.get("lint")) if c]
    ro, high = [], []
    for p in profiles:
        s = profs.get(p, {}).get("suggested", {})
        g = s.get("guard", {})
        tests += g.get("testCommands", [])
        ro += g.get("readonlyCommands", [])
        high += s.get("riskHighPatterns", [])
    uniq = lambda xs: list(dict.fromkeys(xs))
    cfg = {
        "schema": 1,
        "helmetVersion": version(),
        "agents": agents or ["claude"],
        "profiles": profiles,
        "commands": cmds,
        "docs": {"dir": "docs", **{k: p for k, p in DOC_PATHS.items()}},
        "risk": {"highPatterns": uniq(high)},
        "guard": {
            "readonlyCommands": uniq(ro),
            "testCommands": uniq(tests),
            "perfCommands": default_perf_commands(profiles, runtime_rel) if perf else [],
            "scopes": {},
        },
        "context": {"enabled": True},
        "perf": {"enabled": bool(perf), "config": "%s/perf/perf.config.json" % runtime_rel, "target": "optional; see perf.config.json stages"},
    }
    return cfg


# ---------------------------------------------------------------- file operations
def load_manifest(ctx):
    default = {"files": {}, "settings": [], "claudeMd": False, "agentsMd": False, "agents": [], "hookFiles": []}
    data = read_json(ctx.manifest_path, default)
    if not isinstance(data, dict):
        return default
    for k, v in default.items():
        data.setdefault(k, v)
    return data


def place(ctx, man, rel, data, executable=False, adopt_ok=True):
    """Install bytes at ctx.root/rel under the conflict rules. Returns status string."""
    dst = os.path.join(ctx.root, *rel.split("/"))
    h = sha(data)
    recorded = man["files"].get(rel)
    if os.path.exists(dst):
        cur = sha(dst)
        if cur == h:
            man["files"][rel] = h
            ctx.say("same", rel)
            return "same"
        if recorded and cur == recorded:
            ctx.say("update", rel)  # unmodified Helmet file -> safe to replace
        elif ctx.force:
            ctx.say("overwrite", rel + "  (backup: %s)" % os.path.relpath(os.path.join(ctx.backup_dir, rel), ctx.root))
            if not ctx.dry:
                b = os.path.join(ctx.backup_dir, *rel.split("/"))
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(dst, b)
        else:
            why = "locally modified Helmet file" if recorded else "exists and is not managed by Helmet"
            ctx.say("CONFLICT", "%s  (%s; skipped - use --force to back up and overwrite)" % (rel, why))
            return "conflict"
    else:
        ctx.say("create", rel)
    if not ctx.dry:
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, "wb") as f:
            f.write(data)
        if executable:
            os.chmod(dst, 0o755)
    man["files"][rel] = h
    return "written"


def src_files(sub, skip_names=RUNTIME_SKIP):
    base = os.path.join(SRC, sub)
    for dp, dns, fns in os.walk(base):
        dns[:] = sorted(d for d in dns if d not in skip_names)
        for fn in sorted(fns):
            if fn in skip_names or fn.endswith(".pyc"):
                continue
            full = os.path.join(dp, fn)
            yield os.path.relpath(full, SRC).replace(os.sep, "/"), full


def plan_files(components, profiles, agents, runtime_rel, config_rel, scope, python_bin, root=None):
    """Yield (dest relative to ctx.root, bytes data, executable) for all requested targets."""
    emitted = set()

    def emit_once(dest, data, ex=False):
        if dest not in emitted:
            emitted.add(dest)
            return (dest, data, ex)
        return None

    # 1. Shared runtime, perf, profiles
    if "runtime" in components:
        for rel, full in src_files("scripts"):
            item = emit_once(runtime_rel + "/" + rel, read_bytes(full), rel.endswith(".py"))
            if item:
                yield item
        item = emit_once(runtime_rel + "/bin/helmet.py", read_bytes(os.path.join(SRC, "bin", "helmet.py")), True)
        if item:
            yield item
        item = emit_once(runtime_rel + "/VERSION", read_bytes(os.path.join(SRC, "VERSION")), False)
        if item:
            yield item
        for rel, full in src_files("templates"):
            item = emit_once(runtime_rel + "/" + rel, read_bytes(full), False)
            if item:
                yield item
    if "perf" in components:
        for rel, full in src_files("perf"):
            item = emit_once(runtime_rel + "/" + rel, read_bytes(full), False)
            if item:
                yield item
    if "profiles" in components:
        for p in profiles:
            for rel, full in src_files("profiles/" + p):
                if "/perf/" in rel and "perf" not in components:
                    continue
                item = emit_once(runtime_rel + "/" + rel, read_bytes(full), False)
                if item:
                    yield item

    # 2. Claude Code native agents & skills
    if "claude" in agents:
        if "agents" in components:
            for rel, full in src_files("agents"):
                item = emit_once(".claude/" + rel, read_bytes(full), False)
                if item:
                    yield item
        if "skills" in components:
            for rel, full in src_files("skills"):
                item = emit_once(".claude/" + rel, read_bytes(full), False)
                if item:
                    yield item

    # 3. Cross-agent shared skills (.agents/skills/ for OpenCode, Antigravity, Codex)
    non_claude = [ag for ag in agents if ag != "claude"]
    if non_claude and "skills" in components:
        skill_roots = []
        if scope == "project":
            skill_roots.append(".agents")
        else:
            if "codex" in non_claude:
                skill_roots.append(".agents")
            if "antigravity" in non_claude:
                skill_roots.append(".gemini/config")
            if "opencode" in non_claude:
                skill_roots.append(".config/opencode")
        for sroot in skill_roots:
            for rel, full in src_files("skills"):
                if rel.endswith("/SKILL.md"):
                    data = compile_skill_shared(read_text(full), config_rel).encode("utf-8")
                else:
                    data = read_bytes(full)
                item = emit_once(sroot + "/" + rel, data, False)
                if item:
                    yield item

    # 4. OpenCode native agents & guard plugin
    if "opencode" in agents:
        oc_base = ".opencode" if scope == "project" else ".config/opencode"
        if "agents" in components:
            for rel, full in src_files("agents"):
                compiled = compile_agent_opencode(read_text(full), config_rel).encode("utf-8")
                item = emit_once(oc_base + "/" + rel, compiled, False)
                if item:
                    yield item
        if "hooks" in components:
            if scope == "global" and root:
                guard_target = os.path.join(root, *runtime_rel.split("/"), "scripts", "guard.py").replace(os.sep, "/")
            else:
                guard_target = runtime_rel + "/scripts/guard.py"
            js = build_opencode_plugin_js(python_bin, guard_target).encode("utf-8")
            item = emit_once(oc_base + "/plugins/helmet-guard.js", js, False)
            if item:
                yield item

    # 5. Antigravity (agy) native agents
    if "antigravity" in agents and "agents" in components:
        agy_base = ".agents" if scope == "project" else ".gemini/config"
        for rel, full in src_files("agents"):
            compiled = compile_agent_antigravity(read_text(full), config_rel).encode("utf-8")
            item = emit_once(agy_base + "/" + rel, compiled, False)
            if item:
                yield item

    # 6. OpenAI Codex native TOML agents
    if "codex" in agents and "agents" in components:
        for rel, full in src_files("agents"):
            stem = rel[:-3]  # agents/helmet-xxx
            compiled = compile_agent_codex(read_text(full), config_rel).encode("utf-8")
            item = emit_once(".codex/" + stem + ".toml", compiled, False)
            if item:
                yield item


def resolve_components(arg):
    allc = {"agents", "skills", "runtime", "hooks", "perf", "profiles", "statusline"}
    if not arg or arg == "default":
        return {"agents", "skills", "runtime", "hooks", "perf", "profiles"}
    comps = set(x.strip() for x in arg.split(",") if x.strip())
    bad = comps - allc
    if bad:
        die("unknown component(s): %s (valid: %s)" % (", ".join(sorted(bad)), ", ".join(sorted(allc))))
    if comps & {"hooks", "statusline", "perf", "profiles"}:
        comps.add("runtime")
    return comps


def resolve_profiles(arg, det):
    avail = list(load_profiles())
    if not arg or arg == "auto":
        return det["profiles"]
    if arg == "none":
        return []
    if arg == "all":
        return avail
    sel = [x.strip() for x in arg.split(",") if x.strip()]
    bad = [x for x in sel if x not in avail]
    if bad:
        die("unknown profile(s): %s (available: %s)" % (", ".join(bad), ", ".join(avail)))
    return sel


def resolve_agents(arg, det):
    try:
        return parse_agents_arg(arg, (det.get("agents") or {}).get("detected") or [])
    except ValueError as e:
        die(str(e))


# ---------------------------------------------------------------- Claude settings.json merge
def hook_cmd(ctx, script, arg=""):
    base = ("$CLAUDE_PROJECT_DIR/" + ctx.runtime_rel + "/scripts") if ctx.scope == "project" else os.path.join(ctx.home, "scripts").replace(os.sep, "/")
    return '%s "%s/%s"%s' % (ctx.python, base, script, (" " + arg) if arg else "")


def wanted_hooks(ctx):
    mon = lambda a: {"hooks": [{"type": "command", "command": hook_cmd(ctx, "context_monitor.py", a), "timeout": 5}]}
    return {
        "SessionStart": [mon("session-start")],
        "UserPromptSubmit": [mon("prompt")],
        "PreToolUse": [{"matcher": "Bash|Edit|Write|MultiEdit|NotebookEdit", "hooks": [{"type": "command", "command": hook_cmd(ctx, "guard.py"), "timeout": 5}]}],
        "PostToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": hook_cmd(ctx, "context_monitor.py", "tool"), "timeout": 5}]}]
        + ([{"matcher": "Edit|Write|MultiEdit|NotebookEdit", "hooks": [{"type": "command", "command": hook_cmd(ctx, "auto_hook.py", "post-edit"), "timeout": 10}]}] if getattr(ctx, "automation", False) else []),
        "Stop": [mon("stop")],
    }


def merge_settings(ctx, man, hooks=True, statusline=False):
    path = os.path.join(ctx.claude, "settings.json")
    cur = {}
    if os.path.exists(path):
        cur = read_json(path)
        if not isinstance(cur, dict):
            ctx.say("SKIPPED", ".claude/settings.json is not valid JSON; not touching it. Fix it, then re-run.")
            return
    new = json.loads(json.dumps(cur))
    added = []
    if hooks:
        for ev, entries in wanted_hooks(ctx).items():
            lst = new.setdefault("hooks", {}).setdefault(ev, [])
            for e in entries:
                cmd = e["hooks"][0]["command"]
                if any(cmd == h.get("command") for g in lst for h in g.get("hooks", [])):
                    continue
                lst.append(e)
                added.append(ev)
    if statusline:
        if "statusLine" in new:
            ctx.say("kept", "existing statusLine left untouched (Helmet will not replace it)")
        else:
            new["statusLine"] = {"type": "command", "command": hook_cmd(ctx, "statusline.py")}
            added.append("statusLine")
    if new == cur:
        ctx.say("same", ".claude/settings.json (hooks already present)")
        return
    ctx.say("merge", ".claude/settings.json (+%s)" % ", ".join(added))
    if ctx.dry:
        return
    if os.path.exists(path):
        os.makedirs(ctx.backup_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(ctx.backup_dir, "settings.json"))
    write_text(path, json.dumps(new, indent=2) + "\n")
    man["settings"] = sorted(set(man.get("settings", [])) | set(added))


def unmerge_settings(ctx, man):
    path = os.path.join(ctx.claude, "settings.json")
    cur = read_json(path) if os.path.exists(path) else None
    if not isinstance(cur, dict):
        return
    new = json.loads(json.dumps(cur))
    for ev in list(new.get("hooks", {})):
        kept = []
        for g in new["hooks"][ev]:
            hs = [h for h in g.get("hooks", []) if not is_helmet_hook_cmd(h.get("command", ""))]
            if hs:
                g["hooks"] = hs
                kept.append(g)
        if kept:
            new["hooks"][ev] = kept
        else:
            del new["hooks"][ev]
    if not new.get("hooks"):
        new.pop("hooks", None)
    sl = new.get("statusLine")
    if isinstance(sl, dict) and is_helmet_hook_cmd(sl.get("command", "")):
        del new["statusLine"]
    if new != cur:
        ctx.say("unmerge", ".claude/settings.json (removed Helmet hooks)")
        if not ctx.dry:
            os.makedirs(ctx.backup_dir, exist_ok=True)
            shutil.copy2(path, os.path.join(ctx.backup_dir, "settings.json"))
            if new:
                write_text(path, json.dumps(new, indent=2) + "\n")
            else:
                os.remove(path)


# ---------------------------------------------------------------- Antigravity & Codex hooks.json merge
def merge_antigravity_hooks(ctx, man):
    rel = ".agents/hooks.json" if ctx.scope == "project" else ".gemini/config/hooks.json"
    path = os.path.join(ctx.root, *rel.split("/"))
    cur = {}
    if os.path.exists(path):
        cur = read_json(path)
        if not isinstance(cur, dict):
            ctx.say("SKIPPED", "%s is not valid JSON; not touching it." % rel)
            return
    scripts_base = (ctx.runtime_rel + "/scripts") if ctx.scope == "project" else os.path.join(ctx.home, "scripts").replace(os.sep, "/")
    groups = build_antigravity_hooks(ctx.python, scripts_base)
    new = json.loads(json.dumps(cur))
    added = []
    for gname, gval in groups.items():
        if new.get(gname) != gval:
            new[gname] = gval
            added.append(gname)
    if new == cur:
        ctx.say("same", "%s (hooks already present)" % rel)
        return
    ctx.say("merge", "%s (+%s)" % (rel, ", ".join(added)))
    if ctx.dry:
        return
    if os.path.exists(path):
        b = os.path.join(ctx.backup_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(b), exist_ok=True)
        shutil.copy2(path, b)
    write_text(path, json.dumps(new, indent=2) + "\n")
    man["hookFiles"] = sorted(set(man.get("hookFiles", [])) | {rel})


def unmerge_antigravity_hooks(ctx, man):
    for rel in (".agents/hooks.json", ".gemini/config/hooks.json"):
        path = os.path.join(ctx.root, *rel.split("/"))
        cur = read_json(path) if os.path.exists(path) else None
        if not isinstance(cur, dict):
            continue
        new = {k: v for k, v in cur.items() if k not in ("helmet-guard", "helmet-context")}
        if new != cur:
            ctx.say("unmerge", "%s (removed Helmet hooks)" % rel)
            if not ctx.dry:
                b = os.path.join(ctx.backup_dir, *rel.split("/"))
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(path, b)
                if new:
                    write_text(path, json.dumps(new, indent=2) + "\n")
                else:
                    os.remove(path)


def merge_codex_hooks(ctx, man):
    rel = ".codex/hooks.json"
    path = os.path.join(ctx.root, *rel.split("/"))
    cur = {}
    if os.path.exists(path):
        cur = read_json(path)
        if not isinstance(cur, dict):
            ctx.say("SKIPPED", "%s is not valid JSON; not touching it." % rel)
            return
    scripts_base = (ctx.runtime_rel + "/scripts") if ctx.scope == "project" else os.path.join(ctx.home, "scripts").replace(os.sep, "/")
    wanted = build_codex_hooks(ctx.python, scripts_base)
    if getattr(ctx, "automation", False):
        wanted["PostToolUse"] = wanted["PostToolUse"] + [{"matcher": "Edit|Write|MultiEdit|NotebookEdit", "hooks": [
            {"type": "command", "command": '%s "%s/auto_hook.py" --host codex post-edit' % (ctx.python, scripts_base), "timeout": 10}]}]
    new = json.loads(json.dumps(cur))
    if "description" not in new:
        new["description"] = "Helmet lifecycle hooks for Codex."
    added = []
    for ev, entries in wanted.items():
        lst = new.setdefault("hooks", {}).setdefault(ev, [])
        for e in entries:
            cmd = e["hooks"][0]["command"]
            if any(cmd == h.get("command") for g in lst for h in g.get("hooks", [])):
                continue
            lst.append(e)
            added.append(ev)
    if new == cur:
        ctx.say("same", "%s (hooks already present)" % rel)
        return
    ctx.say("merge", "%s (+%s)" % (rel, ", ".join(added)))
    if ctx.dry:
        return
    if os.path.exists(path):
        b = os.path.join(ctx.backup_dir, *rel.split("/"))
        os.makedirs(os.path.dirname(b), exist_ok=True)
        shutil.copy2(path, b)
    write_text(path, json.dumps(new, indent=2) + "\n")
    man["hookFiles"] = sorted(set(man.get("hookFiles", [])) | {rel})


def unmerge_codex_hooks(ctx, man):
    rel = ".codex/hooks.json"
    path = os.path.join(ctx.root, *rel.split("/"))
    cur = read_json(path) if os.path.exists(path) else None
    if not isinstance(cur, dict):
        return
    new = json.loads(json.dumps(cur))
    for ev in list(new.get("hooks", {})):
        kept = []
        for g in new["hooks"][ev]:
            hs = [h for h in g.get("hooks", []) if not is_helmet_hook_cmd(h.get("command", ""))]
            if hs:
                g["hooks"] = hs
                kept.append(g)
        if kept:
            new["hooks"][ev] = kept
        else:
            del new["hooks"][ev]
    if not new.get("hooks"):
        new.pop("hooks", None)
    if new.get("description") == "Helmet lifecycle hooks for Codex.":
        new.pop("description", None)
    if new != cur:
        ctx.say("unmerge", "%s (removed Helmet hooks)" % rel)
        if not ctx.dry:
            b = os.path.join(ctx.backup_dir, *rel.split("/"))
            os.makedirs(os.path.dirname(b), exist_ok=True)
            shutil.copy2(path, b)
            if new:
                write_text(path, json.dumps(new, indent=2) + "\n")
            else:
                os.remove(path)


# ---------------------------------------------------------------- CLAUDE.md / AGENTS.md block
def claude_md_block():
    return read_text(os.path.join(SRC, "templates", "CLAUDE.helmet.md")).strip()


def agents_md_block(config_rel):
    runtime = "/".join(config_rel.split("/")[:-1]) + ("/helmet" if config_rel.startswith(".claude/") else "")
    return read_text(os.path.join(SRC, "templates", "AGENTS.helmet.md")).replace("{{CONFIG_PATH}}", config_rel).replace("{{RUNTIME_PATH}}", runtime).strip()


def set_instruction_md(ctx, man, filename, body_text, man_key, remove=False):
    path = os.path.join(ctx.root, filename)
    cur = read_text(path) if os.path.exists(path) else ""
    rx = re.compile(re.escape(MARK_BEGIN) + r".*?" + re.escape(MARK_END) + r"\n?", re.S)
    if remove:
        new = rx.sub("", cur).rstrip("\n") + "\n" if rx.search(cur) else cur
    else:
        block = "%s\n%s\n%s\n" % (MARK_BEGIN, body_text, MARK_END)
        new = rx.sub(lambda m: block, cur) if rx.search(cur) else (cur.rstrip("\n") + "\n\n" if cur.strip() else "") + block
    if new == cur:
        ctx.say("same", "%s helmet block" % filename)
        return
    ctx.say("remove" if remove else "merge", "%s helmet block" % filename)
    if ctx.dry:
        return
    if cur:
        os.makedirs(ctx.backup_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(ctx.backup_dir, filename))
    if new.strip():
        write_text(path, new)
    elif os.path.exists(path):
        os.remove(path)
    man[man_key] = not remove


# ---------------------------------------------------------------- commands
def cmd_detect(a):
    d = detect(os.path.abspath(a.root or os.getcwd()))
    if a.json:
        print(json.dumps(d, indent=2))
        return 0
    print("Project: %s" % d["root"])
    ag = d["agents"]
    print("Detected agents: %s" % (", ".join(ag["detected"]) or "none (fallback: claude; or pass --agents claude,opencode,antigravity,codex)"))
    for name in ALL_AGENTS:
        info = ag["details"][name]
        if info["detected"]:
            parts = []
            if info["cli"]:
                parts.append("cli=" + ", ".join(info["cli"]))
            if info["project"]:
                parts.append("project=" + ", ".join(info["project"]))
            if info["global"]:
                parts.append("global=" + ", ".join(info["global"]))
            if info["env"]:
                parts.append("env=" + ", ".join(info["env"]))
            print("  %-14s %s" % (name, "; ".join(parts)))
    print("Detected profiles: %s" % (", ".join(d["profiles"]) or "none (nothing recognised; Helmet still works generically)"))
    for p, ev in d["evidence"].items():
        print("  %-14s %s" % (p, "; ".join(ev)))
    print("Commands: " + (", ".join("%s=%s" % (k, v) for k, v in d["commands"].items() if v) or "none"))
    print("Not detected (left null): " + (", ".join(k for k, v in d["commands"].items() if not v) or "-"))
    print("Docs present: " + (", ".join(k for k, v in d["docs"].items() if v) or "none"))
    return 0


def wants_automation(ctx, a):
    """Automation hooks are registered only for projects that opt in (flag, or an existing automation block)."""
    cfg = read_json(ctx.config_path, {}) if os.path.exists(ctx.config_path) else {}
    return getattr(a, "automation", None) is not None or (isinstance(cfg, dict) and isinstance(cfg.get("automation"), dict))


def apply_automation(ctx, enable_arg, profs):
    """Add the automation block (all modules OFF) to helmet.json if absent; optionally enable modules."""
    sys.path.insert(0, os.path.join(SRC, "scripts"))
    import automation as auto
    from auto_common import MODULES
    enable = [m for m in (enable_arg or "").split(",") if m]
    bad = [m for m in enable if m not in MODULES]
    if bad:
        die("unknown automation module(s): %s (valid: %s)" % (", ".join(bad), ", ".join(MODULES)))
    if not os.path.exists(ctx.config_path):
        ctx.say("note", "automation block is added once %s exists (re-run after init)" % ctx.config_rel)
        return
    cfg = read_json(ctx.config_path)
    if not isinstance(cfg, dict):
        ctx.say("SKIPPED", "%s is not valid JSON; not touching it." % ctx.config_rel)
        return
    new = json.loads(json.dumps(cfg))
    if "automation" not in new:
        new["automation"] = auto.template(new.get("profiles") or profs)
    for m in enable:
        new["automation"].setdefault("modules", {})[m] = True
    if new == cfg:
        ctx.say("same", "%s automation block" % ctx.config_rel)
        return
    ctx.say("merge", "%s (+automation%s)" % (ctx.config_rel, ", enabled: " + ",".join(enable) if enable else " block, all modules off"))
    if ctx.dry:
        return
    os.makedirs(ctx.backup_dir, exist_ok=True)
    shutil.copy2(ctx.config_path, os.path.join(ctx.backup_dir, "helmet.json"))
    write_text(ctx.config_path, json.dumps(new, indent=2) + "\n")


def cmd_automation(rest):
    sys.path.insert(0, os.path.join(SRC, "scripts"))
    import automation as auto
    return auto.main(rest)


def cmd_install(a, update=False):
    probe_root = os.path.expanduser("~") if getattr(a, "scope", "project") == "global" else os.path.abspath(getattr(a, "root", None) or os.getcwd())
    det = detect(probe_root) if getattr(a, "scope", "project") == "project" else {"profiles": [], "commands": {}, "docs": {}, "root": probe_root, "agents": detect_agents(probe_root)}
    target_agents = resolve_agents(getattr(a, "agents", None), det)
    ctx = Ctx(a, target_agents=target_agents)
    comps = resolve_components(a.components)
    profs = resolve_profiles(a.profiles, det) if "profiles" in comps else []
    man = load_manifest(ctx)
    if update and not man["files"]:
        die("nothing to update: no manifest at %s. Run install first." % os.path.relpath(ctx.manifest_path, ctx.root))
    print("Helmet %s %s -> %s (%s scope)%s" % ("update" if update else "install", version(), ctx.root, ctx.scope, "  [DRY RUN]" if ctx.dry else ""))
    print("agents: %s | components: %s | profiles: %s" % (",".join(target_agents), ",".join(sorted(comps)), ",".join(profs) or "none"))
    conflicts = 0
    ctx.automation = wants_automation(ctx, a)
    for rel, data, ex in plan_files(comps, profs, target_agents, ctx.runtime_rel, ctx.config_rel, ctx.scope, ctx.python, root=ctx.root):
        st = place(ctx, man, rel, data, ex)
        conflicts += st == "conflict"
    if "hooks" in comps or "statusline" in comps or a.statusline:
        if "claude" in target_agents:
            merge_settings(ctx, man, hooks="hooks" in comps, statusline="statusline" in comps or a.statusline)
        if "hooks" in comps:
            if "antigravity" in target_agents:
                merge_antigravity_hooks(ctx, man)
            if "codex" in target_agents:
                merge_codex_hooks(ctx, man)
    if ctx.scope == "project" and not os.path.exists(ctx.config_path) and not update:
        cfg = build_config(det, profs, "perf" in comps, runtime_rel=ctx.runtime_rel, agents=target_agents)
        ctx.say("create", ctx.config_rel)
        if not ctx.dry:
            write_text(ctx.config_path, json.dumps(cfg, indent=2) + "\n")
    elif ctx.scope == "project":
        ctx.say("kept", "%s (existing config never overwritten)" % ctx.config_rel)
    if getattr(a, "automation", None) is not None and ctx.scope == "project":
        apply_automation(ctx, a.automation, profs)
    if getattr(a, "claude_md", False) and ctx.scope == "project":
        set_instruction_md(ctx, man, "CLAUDE.md", claude_md_block(), "claudeMd")
    if getattr(a, "agents_md", False) and ctx.scope == "project":
        set_instruction_md(ctx, man, "AGENTS.md", agents_md_block(ctx.config_rel), "agentsMd")
    if not ctx.dry:
        meta = {
            "version": version(),
            "scope": ctx.scope,
            "agents": target_agents,
            "components": sorted(comps),
            "profiles": profs,
        }
        prev_man = read_json(ctx.manifest_path, {})
        meta_changed = any(prev_man.get(k) != v for k, v in meta.items())
        if not os.path.exists(ctx.manifest_path) or prev_man.get("files") != man.get("files") or prev_man.get("settings") != man.get("settings") or prev_man.get("hookFiles") != man.get("hookFiles") or prev_man.get("claudeMd") != man.get("claudeMd") or prev_man.get("agentsMd") != man.get("agentsMd") or meta_changed:
            man.update(meta)
            man["installedAt"] = datetime.datetime.now().isoformat(timespec="seconds")
            write_text(ctx.manifest_path, json.dumps(man, indent=2, sort_keys=True) + "\n")
        ensure_ignore(ctx)
    print("\nDone%s. %d conflict(s) skipped." % (" (nothing written - dry run)" if ctx.dry else "", conflicts))
    if conflicts:
        print("Review conflicts; re-run with --force to back up and overwrite them.")
    print("Next: open your agent (%s) in the project and invoke helmet-init, then helmet-workflow <task>." % ", ".join(target_agents))
    return 1 if conflicts and a.strict else 0


def ensure_ignore(ctx):
    gi = os.path.join(ctx.home, ".gitignore")
    if not os.path.exists(gi):
        write_text(gi, "state/\nperf-out/\nbackups/\n__pycache__/\n*.pyc\n")


def cmd_uninstall(a):
    ctx = Ctx(a)
    man = load_manifest(ctx)
    if not man["files"] and not man.get("claudeMd") and not man.get("agentsMd"):
        print("Nothing to uninstall (no Helmet manifest at %s)." % ctx.manifest_path)
        return 0
    print("Helmet uninstall from %s%s" % (ctx.root, "  [DRY RUN]" if ctx.dry else ""))
    kept = {}
    for rel, h in sorted(man["files"].items()):
        p = os.path.join(ctx.root, *rel.split("/"))
        if not os.path.exists(p):
            continue
        if sha(p) != h and not ctx.force:
            ctx.say("KEPT", rel + "  (modified since install; use --force to remove with backup)")
            kept[rel] = h
            continue
        if sha(p) != h:
            ctx.say("backup", rel)
            if not ctx.dry:
                b = os.path.join(ctx.backup_dir, *rel.split("/"))
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(p, b)
        ctx.say("remove", rel)
        if not ctx.dry:
            os.remove(p)
    unmerge_settings(ctx, man)
    unmerge_antigravity_hooks(ctx, man)
    unmerge_codex_hooks(ctx, man)
    if man.get("claudeMd"):
        set_instruction_md(ctx, man, "CLAUDE.md", "", "claudeMd", remove=True)
    if man.get("agentsMd"):
        set_instruction_md(ctx, man, "AGENTS.md", "", "agentsMd", remove=True)
    if not ctx.dry:
        for base in (ctx.claude, os.path.join(ctx.root, ".helmet"), os.path.join(ctx.root, ".opencode"), os.path.join(ctx.root, ".codex"), os.path.join(ctx.root, ".agents")):
            if not os.path.isdir(base):
                continue
            for dp, dns, fns in os.walk(base, topdown=False):
                if dp != base and not os.listdir(dp) and "backups" not in dp:
                    os.rmdir(dp)
        if a.purge:
            shutil.rmtree(os.path.join(ctx.home, "state"), ignore_errors=True)
            shutil.rmtree(os.path.join(ctx.home, "perf-out"), ignore_errors=True)
            if os.path.exists(ctx.config_path):
                os.remove(ctx.config_path)
                print("removed   %s (--purge)" % ctx.config_rel)
        if kept:
            man["files"] = kept
            write_text(ctx.manifest_path, json.dumps(man, indent=2, sort_keys=True) + "\n")
        else:
            try:
                os.remove(ctx.manifest_path)
            except OSError:
                pass
    print("\nKept: %s, state and backups (unless --purge). Backups, if any: %s" % (ctx.config_rel, os.path.relpath(ctx.backup_dir, ctx.root)))
    return 0


def cmd_init(a):
    probe_root = os.path.abspath(getattr(a, "root", None) or os.getcwd())
    det = detect(probe_root)
    target_agents = resolve_agents(getattr(a, "agents", None), det)
    ctx = Ctx(a, target_agents=target_agents)
    comps = {"runtime", "profiles"} | ({"perf"} if a.perf else set())
    profs = resolve_profiles(a.profiles, det)
    man = load_manifest(ctx)
    print("Helmet init in %s%s" % (ctx.root, "  [DRY RUN]" if ctx.dry else ""))
    if os.path.exists(ctx.config_path) and not a.force:
        ctx.say("kept", "%s already exists (use --force to regenerate with backup)" % ctx.config_rel)
    else:
        if os.path.exists(ctx.config_path) and not ctx.dry:
            os.makedirs(ctx.backup_dir, exist_ok=True)
            shutil.copy2(ctx.config_path, os.path.join(ctx.backup_dir, "helmet.json"))
        ctx.say("create", ctx.config_rel)
        if not ctx.dry:
            write_text(ctx.config_path, json.dumps(build_config(det, profs, a.perf, runtime_rel=ctx.runtime_rel, agents=target_agents), indent=2) + "\n")
    for rel, data, ex in plan_files(comps, profs, target_agents, ctx.runtime_rel, ctx.config_rel, ctx.scope, ctx.python, root=ctx.root):
        if rel.startswith(ctx.runtime_rel + "/") and not os.path.exists(os.path.join(ctx.root, *rel.split("/"))):
            place(ctx, man, rel, data, ex)
    if getattr(a, "automation", None) is not None:
        apply_automation(ctx, a.automation, profs)
    if a.claude_md:
        set_instruction_md(ctx, man, "CLAUDE.md", claude_md_block(), "claudeMd")
    if getattr(a, "agents_md", False):
        set_instruction_md(ctx, man, "AGENTS.md", agents_md_block(ctx.config_rel), "agentsMd")
    if a.docs:
        for key, p in DOC_PATHS.items():
            t = os.path.join(SRC, "templates", "docs", os.path.basename(p))
            if os.path.exists(t) and not os.path.exists(os.path.join(ctx.root, p)):
                place(ctx, man, p, read_bytes(t))
    if not ctx.dry:
        man.setdefault("version", version())
        man.setdefault("agents", target_agents)
        write_text(ctx.manifest_path, json.dumps(man, indent=2, sort_keys=True) + "\n")
        ensure_ignore(ctx)
    return 0


def check(ok, msg, results):
    results.append((ok, msg))
    print("%s %s" % ("ok  " if ok is True else ("WARN" if ok is None else "FAIL"), msg))


def cmd_validate(a):
    ctx = Ctx(a)
    man = load_manifest(ctx)
    res = []
    check(bool(man["files"]), "manifest present (%d files)" % len(man["files"]), res)
    for rel, h in sorted(man["files"].items()):
        p = os.path.join(ctx.root, *rel.split("/"))
        if not os.path.exists(p):
            check(False, "missing: " + rel, res)
        elif sha(p) != h:
            check(None, "modified since install: " + rel, res)
    if os.path.exists(ctx.config_path):
        check(isinstance(read_json(ctx.config_path), dict), "%s is valid JSON" % ctx.config_rel, res)
        acfg_raw = (read_json(ctx.config_path) or {}).get("automation") if isinstance(read_json(ctx.config_path), dict) else None
        if isinstance(acfg_raw, dict):
            sys.path.insert(0, os.path.join(SRC, "scripts"))
            from auto_common import DEFAULTS, deep_merge, validate_config
            probs = validate_config(deep_merge(DEFAULTS, acfg_raw))
            check(not probs, "automation config %s" % ("is valid" if not probs else "problems: " + "; ".join(probs)), res)

    # Claude Code hooks & agents
    st = os.path.join(ctx.claude, "settings.json")
    if os.path.exists(st):
        s = read_json(st)
        check(isinstance(s, dict), ".claude/settings.json is valid JSON", res)
        for ev, groups in (s or {}).get("hooks", {}).items():
            for g in groups:
                for h in g.get("hooks", []):
                    m = re.search(r'"?([^"\s]*helmet/scripts/[\w.]+\.py)', h.get("command", ""))
                    if m:
                        path = m.group(1).replace("$CLAUDE_PROJECT_DIR", ctx.root)
                        check(os.path.exists(path), "claude hook %s -> %s" % (ev, os.path.relpath(path, ctx.root)), res)
    for base_label, agents_dir in (
        ("claude", os.path.join(ctx.claude, "agents")),
        ("opencode", os.path.join(ctx.root, ".opencode", "agents")),
        ("antigravity", os.path.join(ctx.root, ".agents", "agents")),
    ):
        if os.path.isdir(agents_dir):
            for dp, _, fns in os.walk(agents_dir):
                for fn in sorted(fns):
                    if fn.startswith("helmet-") and fn.endswith(".md"):
                        t = read_text(os.path.join(dp, fn))
                        check(t.startswith("---\n") and re.search(r"^name:\s*" + re.escape(fn[:-3]) + r"\s*$", t, re.M) is not None, "%s agent frontmatter: %s" % (base_label, fn), res)

    # Codex TOML agents & hooks.json
    codex_agents = os.path.join(ctx.root, ".codex", "agents")
    if os.path.isdir(codex_agents):
        for fn in sorted(os.listdir(codex_agents)):
            if fn.startswith("helmet-") and fn.endswith(".toml"):
                t = read_text(os.path.join(codex_agents, fn))
                ok_toml = all(k in t for k in ('name = "', 'description = "', 'developer_instructions = """'))
                check(ok_toml, "codex agent toml: " + fn, res)
    codex_hooks = os.path.join(ctx.root, ".codex", "hooks.json")
    if os.path.exists(codex_hooks):
        ch = read_json(codex_hooks)
        check(isinstance(ch, dict) and isinstance(ch.get("hooks"), dict), ".codex/hooks.json is valid JSON", res)

    # Antigravity hooks.json
    agy_hooks = os.path.join(ctx.root, ".agents", "hooks.json")
    if os.path.exists(agy_hooks):
        ah = read_json(agy_hooks)
        check(isinstance(ah, dict), ".agents/hooks.json is valid JSON", res)

    bad = [m for ok, m in res if ok is False]
    print("\n%d check(s), %d failure(s)" % (len(res), len(bad)))
    return 1 if bad else 0


def cmd_doctor(a):
    ctx = Ctx(a)
    res = []
    check(sys.version_info >= (3, 8), "python %s (>= 3.8 required)" % sys.version.split()[0], res)
    ag = detect_agents(ctx.root)
    for name in ALL_AGENTS:
        info = ag["details"][name]
        ev = ", ".join(info["cli"] + info["project"] + info["global"] + info["env"]) or "not detected"
        check(True if info["detected"] else None, "agent %-11s: %s" % (name, ev), res)
    for tool, need in (("git", "recommended"), ("node", "optional: browser metrics / OpenCode plugin"), ("k6", "optional: load tests"), ("php", "optional: Laravel adapter")):
        check(True if shutil.which(tool) else None, "%s %s (%s)" % (tool, "found" if shutil.which(tool) else "not found", need), res)
    man = load_manifest(ctx)
    check(True if man["files"] else None, "Helmet installed via script: %s" % ("yes, v" + str(man.get("version")) + " (" + ",".join(man.get("agents") or ["claude"]) + ")" if man["files"] else "no (plugin mode or not installed)"), res)
    cfg = read_json(ctx.config_path)
    check(True if cfg else None, "%s %s" % (ctx.config_rel, "present" if cfg else "missing - run /helmet-init or helmet.py init"), res)
    if cfg:
        for k in ("test", "lint"):
            check(True if cfg.get("commands", {}).get(k) else None, "command '%s': %s" % (k, cfg.get("commands", {}).get(k) or "not configured (agents will report it as unknown)"), res)
    if cfg and isinstance(cfg.get("automation"), dict):
        mods = [m for m, on in (cfg["automation"].get("modules") or {}).items() if on]
        check(True, "automation modules ON: %s" % (", ".join(mods) or "none"), res)
    return 1 if any(ok is False for ok, _ in res) else 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="helmet", description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp, install=False):
        sp.add_argument("--root", help="project directory (default: current directory)")
        sp.add_argument("--scope", choices=["project", "global"], default="project")
        sp.add_argument("--approve-global", action="store_true", help="required for --scope global")
        sp.add_argument("--dry-run", action="store_true", help="show what would change; write nothing")
        sp.add_argument("--force", action="store_true", help="overwrite conflicting files after backing them up")
        sp.add_argument("--python", help="python executable used in hook commands (default python3, python on Windows)")
        if install:
            sp.add_argument("--agents", help="auto (default: dynamically detected) | all | comma list: claude,opencode,antigravity,agy,codex")
            sp.add_argument("--components", help="comma list: agents,skills,runtime,hooks,perf,profiles,statusline (default: all but statusline)")
            sp.add_argument("--profiles", help="auto (default) | none | all | comma list")
            sp.add_argument("--statusline", action="store_true", help="also add the status line if none is configured (Claude Code)")
            sp.add_argument("--claude-md", action="store_true", help="add a delimited Helmet block to CLAUDE.md")
            sp.add_argument("--agents-md", action="store_true", help="add a delimited Helmet block to AGENTS.md")
            sp.add_argument("--strict", action="store_true", help="exit 1 when conflicts were skipped")
            sp.add_argument("--automation", nargs="?", const="", default=None, metavar="MODULES",
                            help="add the automation block (modules OFF); optionally enable a comma list of: rules,risk,approval,workflow,deploy,ops")

    d = sub.add_parser("detect", help="read-only stack and agent detection")
    d.add_argument("--root")
    d.add_argument("--json", action="store_true")
    for n, h in (("install", "install Helmet"), ("update", "update installed Helmet files")):
        common(sub.add_parser(n, help=h), True)
    u = sub.add_parser("uninstall", help="remove Helmet files recorded in the manifest")
    common(u)
    u.add_argument("--purge", action="store_true", help="also remove helmet.json, state and perf output")
    i = sub.add_parser("init", help="write helmet.json from detection (no agents/skills)")
    common(i)
    i.add_argument("--agents", help="auto | all | comma list: claude,opencode,antigravity,agy,codex")
    i.add_argument("--profiles")
    i.add_argument("--perf", action="store_true", help="enable perf tooling and copy it into runtime/perf")
    i.add_argument("--claude-md", action="store_true")
    i.add_argument("--agents-md", action="store_true")
    i.add_argument("--automation", nargs="?", const="", default=None, metavar="MODULES", help="add the automation block (modules OFF); optionally enable a comma list")
    i.add_argument("--docs", action="store_true", help="create missing docs skeletons from templates")
    for n in ("validate", "doctor"):
        common(sub.add_parser(n))
    sub.add_parser("version")
    sub.add_parser("automation", help="automation modules CLI: status|init|enable|disable|validate|scaffold|rules|risk|approval|gate|deploy|ops (see docs/automation.md)")
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["automation"]:
        return cmd_automation(raw[1:])
    a = p.parse_args(argv)
    if a.cmd == "version":
        print(version())
        return 0
    return {
        "detect": cmd_detect,
        "install": cmd_install,
        "update": lambda x: cmd_install(x, True),
        "uninstall": cmd_uninstall,
        "init": cmd_init,
        "validate": cmd_validate,
        "doctor": cmd_doctor,
    }[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
