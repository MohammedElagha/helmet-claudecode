"""Rules automation: apply project, architecture, domain and path-specific rules.

Two layers, both optional:
  1. Rule documents (``automation.rules.dir``, default .claude/rules/*.md). A document with a
     ``paths:`` frontmatter list applies only to matching files; without it, always. ``list``
     tells an agent which documents apply to the paths it plans to touch.
  2. Machine checks (``automation.rules.checks``): regex on the lines ADDED by the current change
     (pre-existing code is never flagged), plus protectedPaths and immutablePaths.
CLI: auto_rules.py check [--file F] [--base REF] [--json]   exit 0 ok | 1 error | 3 approval items
     auto_rules.py list [--paths P ...] [--json]
"""
import argparse
import os
import re
import sys

from auto_common import acfg, changed_files, emit, git, match_any, merge_base, repo_root

SEVERITIES = ("error", "warn", "approval")


def frontmatter_paths(text):
    m = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.S)
    if not m:
        return []
    paths, active = [], False
    for line in m.group(1).splitlines():
        if re.match(r"^paths\s*:", line):
            active = True
            inline = line.split(":", 1)[1].strip()
            if inline.startswith("["):
                paths += [p.strip().strip("'\"") for p in inline.strip("[]").split(",") if p.strip()]
                active = False
            continue
        if active:
            mm = re.match(r"^\s*-\s*(.+)$", line)
            if mm:
                paths.append(mm.group(1).strip().strip("'\""))
            elif line.strip() and not line.startswith(" "):
                active = False
    return paths


def list_rules(cfg, root, paths=None):
    d = os.path.join(root, *cfg["rules"]["dir"].split("/"))
    out = []
    if not os.path.isdir(d):
        return out
    for fn in sorted(os.listdir(d)):
        if not fn.endswith(".md"):
            continue
        scope = frontmatter_paths(open(os.path.join(d, fn), encoding="utf-8", errors="ignore").read())
        if not scope:
            out.append({"rule": fn, "scope": "always"})
        elif paths is None or any(match_any(p, scope) for p in paths):
            out.append({"rule": fn, "scope": scope})
    return out


def added_lines(root, mb, rel):
    full = os.path.join(root, rel)
    if mb and git(["cat-file", "-e", "%s:%s" % (mb, rel)], root)[0] == 0:
        rc, out = git(["diff", "-U0", mb, "--", rel], root)
        return [l[1:] for l in out.splitlines() if l.startswith("+") and not l.startswith("+++")]
    try:
        with open(full, encoding="utf-8", errors="ignore") as f:
            return f.read().splitlines()
    except OSError:
        return []


def check_path_policy(cfg, rel, root, mb):
    """Edit-time policy: protected and immutable paths. Returns list of findings."""
    r = cfg["rules"]
    f = []
    if match_any(rel, r["protectedPaths"]) and not match_any(rel, r.get("protectedExceptions", [])):
        f.append({"severity": "error", "file": rel, "id": "protected-path", "message": "protected path (secrets/credentials): never edit or commit it"})
    if match_any(rel, r["immutablePaths"]) and mb and git(["cat-file", "-e", "%s:%s" % (mb, rel)], root)[0] == 0:
        f.append({"severity": "error", "file": rel, "id": "immutable-path", "message": "already exists on the base ref; add a new file instead of editing it"})
    return f


def check_files(cfg, files, base=None, root=None):
    root = root or repo_root()
    base = base or cfg["workflow"].get("base", "main")
    mb = merge_base(base, root)
    findings = []
    for rel in files:
        findings += check_path_policy(cfg, rel, root, mb)
        applicable = [c for c in cfg["rules"]["checks"] if match_any(rel, c.get("paths") or ["**"])
                      and not match_any(rel, c.get("exceptPaths") or [])]
        if not applicable or not os.path.isfile(os.path.join(root, rel)):
            continue
        added = "\n".join(added_lines(root, mb, rel))
        for c in applicable:
            try:
                hit = re.search(c["pattern"], added, re.M)
            except re.error:
                continue
            if hit:
                sev = c.get("severity", "error")
                findings.append({"severity": sev if sev in SEVERITIES else "error", "file": rel, "id": c.get("id", "check"),
                                 "message": c.get("message", "matches /%s/" % c["pattern"])})
    return findings


def exit_code(findings):
    if any(f["severity"] == "error" for f in findings):
        return 1
    return 3 if any(f["severity"] == "approval" for f in findings) else 0


def render(findings):
    return "\n".join("%-8s %s: %s [%s]" % (f["severity"].upper(), f["file"], f["message"], f["id"]) for f in findings)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="rules")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--file", action="append")
    c.add_argument("--base")
    c.add_argument("--json", action="store_true")
    l = sub.add_parser("list")
    l.add_argument("--paths", nargs="*")
    l.add_argument("--json", action="store_true")
    n = ap.parse_args(argv)
    cfg = acfg()
    root = repo_root()
    if n.cmd == "list":
        rows = list_rules(cfg, root, n.paths)
        if n.json:
            emit(rows, True)
        else:
            print("\n".join("%s (%s)" % (r["rule"], r["scope"] if r["scope"] == "always" else ", ".join(r["scope"])) for r in rows) or "(no rule documents)")
        return 0
    files = [f.replace("\\", "/") for f in n.file] if n.file else changed_files(n.base or cfg["workflow"].get("base", "main"), root)
    findings = check_files(cfg, files, n.base, root)
    if n.json:
        emit({"findings": findings, "files": len(files)}, True)
    else:
        if findings:
            print(render(findings))
        print("rules: %d file(s), %d finding(s)" % (len(files), len(findings)))
    return exit_code(findings)


if __name__ == "__main__":
    sys.exit(main())
