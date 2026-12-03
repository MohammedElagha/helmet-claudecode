#!/usr/bin/env python3
"""Helmet for Claude Code - detector and installer (Python 3.8+, standard library only).

Commands: detect | init | install | update | uninstall | validate | doctor | version
Safety: dry-run support, never overwrites silently (conflicts are skipped unless --force,
and forced overwrites are backed up), idempotent, hash manifest, global scope only with
--approve-global, no network access, no system dependency installs, no telemetry.
"""
import argparse
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shutil
import sys

SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MARK_BEGIN, MARK_END = "<!-- helmet:begin -->", "<!-- helmet:end -->"
HOOK_MARKER = "helmet/scripts/"
SKIP_DIRS = {".git", "node_modules", "vendor", ".venv", "venv", "__pycache__", "dist", "build", "target", ".next", ".claude", ".idea", ".gradle", "bin", "obj"}
RUNTIME_SKIP = {"__pycache__", "node_modules", "package-lock.json", ".DS_Store"}


# ---------------------------------------------------------------- utilities
def sha(path_or_bytes):
    data = path_or_bytes if isinstance(path_or_bytes, bytes) else open(path_or_bytes, "rb").read()
    return hashlib.sha256(data).hexdigest()


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_text(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def version():
    try:
        return open(os.path.join(SRC, "VERSION")).read().strip()
    except OSError:
        return "0.0.0"


class Ctx:
    def __init__(self, a):
        self.dry = getattr(a, "dry_run", False)
        self.force = getattr(a, "force", False)
        self.scope = getattr(a, "scope", "project")
        if self.scope == "global":
            if not getattr(a, "approve_global", False):
                die("global scope modifies ~/.claude for every project. Re-run with --approve-global to confirm.")
            self.root = os.path.expanduser("~")
        else:
            self.root = os.path.abspath(getattr(a, "root", None) or os.getcwd())
        self.claude = os.path.join(self.root, ".claude")
        self.home = os.path.join(self.claude, "helmet")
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
                return open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
            except OSError:
                return ""
    return None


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
    return {"root": root, "profiles": found, "evidence": evidence, "commands": detect_commands(root, files, found),
            "docs": {k: os.path.exists(os.path.join(root, p)) for k, p in DOC_PATHS.items()},
            "claudeMd": os.path.exists(os.path.join(root, "CLAUDE.md")),
            "existingHelmetConfig": os.path.exists(os.path.join(root, ".claude", "helmet.json"))}


DOC_PATHS = {"features": "docs/FEATURES.md", "architecture": "docs/ARCHITECTURE.md", "gotchas": "docs/GOTCHAS.md",
             "api": "docs/API.md", "database": "docs/DATABASE.md", "testing": "docs/TESTING.md"}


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
def default_perf_commands(profiles):
    c = ["python3 .claude/helmet/perf/http_latency.py", "python3 .claude/helmet/perf/load.py", "python3 .claude/helmet/perf/resources.py",
         "python3 .claude/helmet/perf/score.py", "node .claude/helmet/perf/bench.mjs"]
    if "laravel" in profiles:
        c += ["PERF_ISOLATED=1 php .claude/helmet/profiles/laravel/perf/db-stats.php", "PERF_ISOLATED=1 php .claude/helmet/profiles/laravel/perf/profile-request.php"]
    return c


def build_config(det, profiles, perf):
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
    return {
        "schema": 1,
        "helmetVersion": version(),
        "profiles": profiles,
        "commands": cmds,
        "docs": {"dir": "docs", **{k: p for k, p in DOC_PATHS.items()}},
        "risk": {"highPatterns": uniq(high)},
        "guard": {"readonlyCommands": uniq(ro), "testCommands": uniq(tests),
                  "perfCommands": default_perf_commands(profiles) if perf else [],
                  "scopes": {}},
        "context": {"enabled": True},
        "perf": {"enabled": bool(perf), "config": ".claude/helmet/perf/perf.config.json", "target": "optional; see perf.config.json stages"},
    }


# ---------------------------------------------------------------- file operations
def load_manifest(ctx):
    return read_json(ctx.manifest_path, {"files": {}, "settings": [], "claudeMd": False}) or {"files": {}, "settings": [], "claudeMd": False}


def place(ctx, man, rel, data, executable=False, adopt_ok=True):
    """Install bytes at ctx.root/rel under the conflict rules. Returns status string."""
    dst = os.path.join(ctx.root, rel)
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
                b = os.path.join(ctx.backup_dir, rel)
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


def plan_files(components, profiles):
    """yield (dest relative to .claude, source path, executable)"""
    if "agents" in components:
        for rel, full in src_files("agents"):
            yield rel, full, False
    if "skills" in components:
        for rel, full in src_files("skills"):
            yield rel, full, False
    if "runtime" in components:
        for rel, full in src_files("scripts"):
            yield "helmet/" + rel, full, rel.endswith(".py")
        yield "helmet/bin/helmet.py", os.path.join(SRC, "bin", "helmet.py"), True
        yield "helmet/VERSION", os.path.join(SRC, "VERSION"), False
        for rel, full in src_files("templates"):
            yield "helmet/" + rel, full, False
    if "perf" in components:
        for rel, full in src_files("perf"):
            yield "helmet/" + rel, full, False
    if "profiles" in components:
        for p in profiles:
            for rel, full in src_files("profiles/" + p):
                if "/perf/" in rel and "perf" not in components:
                    continue
                yield "helmet/" + rel, full, False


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


# ---------------------------------------------------------------- settings.json merge
def hook_cmd(ctx, script, arg=""):
    base = "$CLAUDE_PROJECT_DIR/.claude/helmet/scripts" if ctx.scope == "project" else os.path.join(ctx.claude, "helmet", "scripts").replace(os.sep, "/")
    return '%s "%s/%s"%s' % (ctx.python, base, script, (" " + arg) if arg else "")


def wanted_hooks(ctx):
    mon = lambda a: {"hooks": [{"type": "command", "command": hook_cmd(ctx, "context_monitor.py", a), "timeout": 5}]}
    return {
        "SessionStart": [mon("session-start")],
        "UserPromptSubmit": [mon("prompt")],
        "PreToolUse": [{"matcher": "Bash|Edit|Write|MultiEdit|NotebookEdit", "hooks": [{"type": "command", "command": hook_cmd(ctx, "guard.py"), "timeout": 5}]}],
        "PostToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": hook_cmd(ctx, "context_monitor.py", "tool"), "timeout": 5}]}],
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
            hs = [h for h in g.get("hooks", []) if HOOK_MARKER not in h.get("command", "")]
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
    if isinstance(sl, dict) and HOOK_MARKER in sl.get("command", ""):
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


# ---------------------------------------------------------------- CLAUDE.md block
def claude_md_block():
    return open(os.path.join(SRC, "templates", "CLAUDE.helmet.md"), encoding="utf-8").read().strip()


def set_claude_md(ctx, man, remove=False):
    path = os.path.join(ctx.root, "CLAUDE.md")
    cur = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
    rx = re.compile(re.escape(MARK_BEGIN) + r".*?" + re.escape(MARK_END) + r"\n?", re.S)
    if remove:
        new = rx.sub("", cur).rstrip("\n") + "\n" if rx.search(cur) else cur
    else:
        block = "%s\n%s\n%s\n" % (MARK_BEGIN, claude_md_block(), MARK_END)
        new = rx.sub(lambda m: block, cur) if rx.search(cur) else (cur.rstrip("\n") + "\n\n" if cur.strip() else "") + block
    if new == cur:
        ctx.say("same", "CLAUDE.md helmet block")
        return
    ctx.say("remove" if remove else "merge", "CLAUDE.md helmet block")
    if ctx.dry:
        return
    if cur:
        os.makedirs(ctx.backup_dir, exist_ok=True)
        shutil.copy2(path, os.path.join(ctx.backup_dir, "CLAUDE.md"))
    if new.strip():
        write_text(path, new)
    elif os.path.exists(path):
        os.remove(path)
    man["claudeMd"] = not remove


# ---------------------------------------------------------------- commands
def cmd_detect(a):
    d = detect(os.path.abspath(a.root or os.getcwd()))
    if a.json:
        print(json.dumps(d, indent=2))
        return 0
    print("Project: %s" % d["root"])
    print("Detected profiles: %s" % (", ".join(d["profiles"]) or "none (nothing recognised; Helmet still works generically)"))
    for p, ev in d["evidence"].items():
        print("  %-14s %s" % (p, "; ".join(ev)))
    print("Commands: " + (", ".join("%s=%s" % (k, v) for k, v in d["commands"].items() if v) or "none"))
    print("Not detected (left null): " + (", ".join(k for k, v in d["commands"].items() if not v) or "-"))
    print("Docs present: " + (", ".join(k for k, v in d["docs"].items() if v) or "none"))
    return 0


def cmd_install(a, update=False):
    ctx = Ctx(a)
    det = detect(ctx.root) if ctx.scope == "project" else {"profiles": [], "commands": {}, "docs": {}, "root": ctx.root}
    comps = resolve_components(a.components)
    profs = resolve_profiles(a.profiles, det) if "profiles" in comps else []
    man = load_manifest(ctx)
    if update and not man["files"]:
        die("nothing to update: no manifest at %s. Run install first." % os.path.relpath(ctx.manifest_path, ctx.root))
    print("Helmet %s %s -> %s (%s scope)%s" % ("update" if update else "install", version(), ctx.root, ctx.scope, "  [DRY RUN]" if ctx.dry else ""))
    print("components: %s | profiles: %s" % (",".join(sorted(comps)), ",".join(profs) or "none"))
    conflicts = 0
    for rel, full, ex in plan_files(comps, profs):
        st = place(ctx, man, ".claude/" + rel, open(full, "rb").read(), ex)
        conflicts += st == "conflict"
    if "hooks" in comps or "statusline" in comps or a.statusline:
        merge_settings(ctx, man, hooks="hooks" in comps, statusline="statusline" in comps or a.statusline)
    cfgp = os.path.join(ctx.claude, "helmet.json")
    if ctx.scope == "project" and not os.path.exists(cfgp) and not update:
        cfg = build_config(det, profs, "perf" in comps)
        ctx.say("create", ".claude/helmet.json")
        if not ctx.dry:
            write_text(cfgp, json.dumps(cfg, indent=2) + "\n")
    elif ctx.scope == "project":
        ctx.say("kept", ".claude/helmet.json (existing config never overwritten)")
    if getattr(a, "claude_md", False) and ctx.scope == "project":
        set_claude_md(ctx, man)
    if not ctx.dry:
        man.update({"version": version(), "scope": ctx.scope, "installedAt": datetime.datetime.now().isoformat(timespec="seconds"), "components": sorted(comps), "profiles": profs})
        write_text(ctx.manifest_path, json.dumps(man, indent=2, sort_keys=True) + "\n")
        ensure_ignore(ctx)
    print("\nDone%s. %d conflict(s) skipped." % (" (nothing written - dry run)" if ctx.dry else "", conflicts))
    if conflicts:
        print("Review conflicts; re-run with --force to back up and overwrite them.")
    print("Next: open Claude Code in the project and run /helmet-init, then /helmet-workflow <task>.")
    return 1 if conflicts and a.strict else 0


def ensure_ignore(ctx):
    gi = os.path.join(ctx.home, ".gitignore")
    if not os.path.exists(gi):
        write_text(gi, "state/\nperf-out/\nbackups/\n")


def cmd_uninstall(a):
    ctx = Ctx(a)
    man = load_manifest(ctx)
    if not man["files"] and not man.get("claudeMd"):
        print("Nothing to uninstall (no Helmet manifest at %s)." % ctx.manifest_path)
        return 0
    print("Helmet uninstall from %s%s" % (ctx.root, "  [DRY RUN]" if ctx.dry else ""))
    kept = {}
    for rel, h in sorted(man["files"].items()):
        p = os.path.join(ctx.root, rel)
        if not os.path.exists(p):
            continue
        if sha(p) != h and not ctx.force:
            ctx.say("KEPT", rel + "  (modified since install; use --force to remove with backup)")
            kept[rel] = h
            continue
        if sha(p) != h:
            ctx.say("backup", rel)
            if not ctx.dry:
                b = os.path.join(ctx.backup_dir, rel)
                os.makedirs(os.path.dirname(b), exist_ok=True)
                shutil.copy2(p, b)
        ctx.say("remove", rel)
        if not ctx.dry:
            os.remove(p)
    unmerge_settings(ctx, man)
    if man.get("claudeMd"):
        set_claude_md(ctx, man, remove=True)
    if not ctx.dry:
        for dp, dns, fns in os.walk(ctx.claude, topdown=False):
            if dp != ctx.claude and not os.listdir(dp) and "backups" not in dp:
                os.rmdir(dp)
        if a.purge:
            shutil.rmtree(os.path.join(ctx.home, "state"), ignore_errors=True)
            shutil.rmtree(os.path.join(ctx.home, "perf-out"), ignore_errors=True)
            cfg = os.path.join(ctx.claude, "helmet.json")
            if os.path.exists(cfg):
                os.remove(cfg)
                print("removed   .claude/helmet.json (--purge)")
        if kept:
            man["files"] = kept
            write_text(ctx.manifest_path, json.dumps(man, indent=2, sort_keys=True) + "\n")
        else:
            try:
                os.remove(ctx.manifest_path)
            except OSError:
                pass
    print("\nKept: .claude/helmet.json, state and backups (unless --purge). Backups, if any: %s" % os.path.relpath(ctx.backup_dir, ctx.root))
    return 0


def cmd_init(a):
    ctx = Ctx(a)
    det = detect(ctx.root)
    comps = {"runtime", "profiles"} | ({"perf"} if a.perf else set())
    profs = resolve_profiles(a.profiles, det)
    man = load_manifest(ctx)
    print("Helmet init in %s%s" % (ctx.root, "  [DRY RUN]" if ctx.dry else ""))
    cfgp = os.path.join(ctx.claude, "helmet.json")
    if os.path.exists(cfgp) and not a.force:
        ctx.say("kept", ".claude/helmet.json already exists (use --force to regenerate with backup)")
    else:
        if os.path.exists(cfgp) and not ctx.dry:
            os.makedirs(ctx.backup_dir, exist_ok=True)
            shutil.copy2(cfgp, os.path.join(ctx.backup_dir, "helmet.json"))
        ctx.say("create", ".claude/helmet.json")
        if not ctx.dry:
            write_text(cfgp, json.dumps(build_config(det, profs, a.perf), indent=2) + "\n")
    for rel, full, ex in plan_files(comps, profs):
        if rel.startswith("helmet/") and not os.path.exists(os.path.join(ctx.claude, rel)):
            place(ctx, man, ".claude/" + rel, open(full, "rb").read(), ex)
    if a.claude_md:
        set_claude_md(ctx, man)
    if a.docs:
        for key, p in DOC_PATHS.items():
            t = os.path.join(SRC, "templates", "docs", os.path.basename(p))
            if os.path.exists(t) and not os.path.exists(os.path.join(ctx.root, p)):
                place(ctx, man, p, open(t, "rb").read())
    if not ctx.dry:
        man.setdefault("version", version())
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
        p = os.path.join(ctx.root, rel)
        if not os.path.exists(p):
            check(False, "missing: " + rel, res)
        elif sha(p) != h:
            check(None, "modified since install: " + rel, res)
    cfg = os.path.join(ctx.claude, "helmet.json")
    if os.path.exists(cfg):
        check(isinstance(read_json(cfg), dict), ".claude/helmet.json is valid JSON", res)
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
                        check(os.path.exists(path), "hook %s -> %s" % (ev, os.path.relpath(path, ctx.root)), res)
    for dp, _, fns in os.walk(os.path.join(ctx.claude, "agents")):
        for fn in fns:
            if fn.startswith("helmet-") and fn.endswith(".md"):
                t = open(os.path.join(dp, fn), encoding="utf-8").read()
                check(t.startswith("---\n") and re.search(r"^name: " + re.escape(fn[:-3]) + r"$", t, re.M) is not None, "agent frontmatter: " + fn, res)
    bad = [m for ok, m in res if ok is False]
    print("\n%d check(s), %d failure(s)" % (len(res), len(bad)))
    return 1 if bad else 0


def cmd_doctor(a):
    ctx = Ctx(a)
    res = []
    check(sys.version_info >= (3, 8), "python %s (>= 3.8 required)" % sys.version.split()[0], res)
    for tool, need in (("git", "recommended"), ("node", "optional: browser metrics"), ("k6", "optional: load tests"), ("php", "optional: Laravel adapter")):
        check(True if shutil.which(tool) else None, "%s %s (%s)" % (tool, "found" if shutil.which(tool) else "not found", need), res)
    man = load_manifest(ctx)
    check(True if man["files"] else None, "Helmet installed via script: %s" % ("yes, v" + str(man.get("version")) if man["files"] else "no (plugin mode or not installed)"), res)
    cfg = read_json(os.path.join(ctx.claude, "helmet.json"))
    check(True if cfg else None, ".claude/helmet.json %s" % ("present" if cfg else "missing - run /helmet-init or helmet.py init"), res)
    if cfg:
        for k in ("test", "lint"):
            check(True if cfg.get("commands", {}).get(k) else None, "command '%s': %s" % (k, cfg.get("commands", {}).get(k) or "not configured (agents will report it as unknown)"), res)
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
            sp.add_argument("--components", help="comma list: agents,skills,runtime,hooks,perf,profiles,statusline (default: all but statusline)")
            sp.add_argument("--profiles", help="auto (default) | none | all | comma list")
            sp.add_argument("--statusline", action="store_true", help="also add the status line if none is configured")
            sp.add_argument("--claude-md", action="store_true", help="add a delimited Helmet block to CLAUDE.md")
            sp.add_argument("--strict", action="store_true", help="exit 1 when conflicts were skipped")
    d = sub.add_parser("detect", help="read-only stack detection")
    d.add_argument("--root")
    d.add_argument("--json", action="store_true")
    for n, h in (("install", "install Helmet"), ("update", "update installed Helmet files")):
        common(sub.add_parser(n, help=h), True)
    u = sub.add_parser("uninstall", help="remove Helmet files recorded in the manifest")
    common(u)
    u.add_argument("--purge", action="store_true", help="also remove .claude/helmet.json, state and perf output")
    i = sub.add_parser("init", help="write .claude/helmet.json from detection (no agents/skills)")
    common(i)
    i.add_argument("--profiles")
    i.add_argument("--perf", action="store_true", help="enable perf tooling and copy it into .claude/helmet/perf")
    i.add_argument("--claude-md", action="store_true")
    i.add_argument("--docs", action="store_true", help="create missing docs skeletons from templates")
    for n in ("validate", "doctor"):
        common(sub.add_parser(n))
    sub.add_parser("version")
    a = p.parse_args(argv)
    if a.cmd == "version":
        print(version())
        return 0
    return {"detect": cmd_detect, "install": cmd_install, "update": lambda x: cmd_install(x, True), "uninstall": cmd_uninstall,
            "init": cmd_init, "validate": cmd_validate, "doctor": cmd_doctor}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
