#!/usr/bin/env python3
"""Repository validator: manifests, agents, skills, profiles, hooks, links, mermaid, versions.
Usage: validate.py   Exit 1 on any error. Standard library only."""
import glob
import json
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
errors = []


def err(msg):
    errors.append(msg)
    print("ERROR " + msg)


def rd(p):
    with open(os.path.join(ROOT, p), encoding="utf-8") as f:
        return f.read()


def frontmatter(text):
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    fm, key = {}, None
    for line in m.group(1).split("\n"):
        if re.match(r"^\s+-\s", line) and key:
            fm.setdefault(key, []).append(line.split("-", 1)[1].strip())
        elif ":" in line and not line.startswith(" "):
            key, _, v = line.partition(":")
            key = key.strip()
            fm[key] = v.strip() if v.strip() else []
    return fm


def check_json():
    for p in glob.glob(os.path.join(ROOT, "**/*.json"), recursive=True):
        if "node_modules" in p:
            continue
        try:
            json.load(open(p, encoding="utf-8"))
        except ValueError as e:
            err("invalid JSON %s: %s" % (os.path.relpath(p, ROOT), e))


def check_versions():
    v = rd("VERSION").strip()
    pj = json.loads(rd(".claude-plugin/plugin.json"))
    mk = json.loads(rd(".claude-plugin/marketplace.json"))
    if pj["version"] != v:
        err("plugin.json version %s != VERSION %s" % (pj["version"], v))
    if mk["plugins"][0]["version"] != v:
        err("marketplace.json version != VERSION")
    if not re.search(r"^## \[%s\]" % re.escape(v), rd("CHANGELOG.md"), re.M):
        err("CHANGELOG.md has no entry for %s" % v)


def check_agents_skills():
    skills = {os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(ROOT, "skills/*/SKILL.md"))}
    for p in sorted(glob.glob(os.path.join(ROOT, "agents/*.md"))):
        name = os.path.basename(p)[:-3]
        fm = frontmatter(open(p, encoding="utf-8").read())
        if not fm:
            err("agent %s: no frontmatter" % name)
            continue
        if fm.get("name") != name:
            err("agent %s: name mismatch" % name)
        if len(str(fm.get("description", ""))) < 40:
            err("agent %s: description too short" % name)
        if not fm.get("tools"):
            err("agent %s: tools allowlist missing" % name)
        for forbidden in ("hooks", "mcpServers", "permissionMode"):
            if forbidden in fm:
                err("agent %s: plugin agents ignore '%s'" % (name, forbidden))
        for s in fm.get("skills", []) or []:
            if s not in skills:
                err("agent %s preloads unknown skill %s" % (name, s))
    for s in sorted(skills):
        fm = frontmatter(rd("skills/%s/SKILL.md" % s))
        if not fm or fm.get("name") != s:
            err("skill %s: frontmatter/name mismatch" % s)
        elif len(str(fm.get("description", ""))) < 40:
            err("skill %s: description too short" % s)


def check_profiles():
    for p in sorted(glob.glob(os.path.join(ROOT, "profiles/*/profile.json"))):
        d = json.load(open(p))
        n = os.path.basename(os.path.dirname(p))
        for k in ("name", "kind", "title", "detect", "suggested"):
            if k not in d:
                err("profile %s: missing key %s" % (n, k))
        if d.get("name") != n:
            err("profile %s: name mismatch" % n)
        if not os.path.exists(os.path.join(os.path.dirname(p), "reference.md")):
            err("profile %s: reference.md missing" % n)


def check_hooks():
    h = json.loads(rd("hooks/hooks.json"))
    for ev, groups in h["hooks"].items():
        for g in groups:
            for hk in g["hooks"]:
                m = re.search(r"CLAUDE_PLUGIN_ROOT\}/([\w./-]+)", hk["command"])
                if not m or not os.path.exists(os.path.join(ROOT, m.group(1))):
                    err("hook %s references missing script: %s" % (ev, hk["command"]))


def check_python():
    for p in glob.glob(os.path.join(ROOT, "**/*.py"), recursive=True):
        if "node_modules" in p:
            continue
        try:
            with open(p, encoding="utf-8") as fh:
                compile(fh.read(), p, "exec")
        except SyntaxError as e:
            err("syntax error: %s: %s" % (p, e))


def md_files():
    for p in glob.glob(os.path.join(ROOT, "**/*.md"), recursive=True):
        if "node_modules" not in p and "/templates/" not in p:
            yield p


def check_links_and_mermaid():
    kinds = ("flowchart", "graph", "sequenceDiagram", "stateDiagram-v2", "classDiagram", "erDiagram", "gantt", "journey", "pie")
    for p in md_files():
        rel = os.path.relpath(p, ROOT)
        text = open(p, encoding="utf-8").read()
        for m in re.finditer(r"```mermaid\n(.*?)```", text, re.S):
            body = m.group(1).strip()
            if not body.startswith(kinds):
                err("%s: mermaid block with unknown type: %s" % (rel, body.split("\n")[0]))
            for a, b in ("[]", "()", "{}"):
                if body.count(a) != body.count(b):
                    err("%s: mermaid block has unbalanced %s%s" % (rel, a, b))
        stripped = re.sub(r"```.*?```", "", text, flags=re.S)
        for m in re.finditer(r"\]\(([^)\s]+)\)", stripped):
            t = m.group(1)
            if re.match(r"^(https?:|mailto:|#)", t):
                continue
            path = os.path.normpath(os.path.join(os.path.dirname(p), t.split("#")[0]))
            if not os.path.exists(path):
                err("%s: broken link %s" % (rel, t))


def check_automation():
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    from auto_common import DEFAULTS, deep_merge, validate_config
    for rel in glob.glob(os.path.join(ROOT, "examples", "*", "helmet.json")):
        block = json.load(open(rel, encoding="utf-8")).get("automation")
        if block is not None:
            for prob in validate_config(deep_merge(DEFAULTS, block)):
                err("%s: automation config: %s" % (os.path.relpath(rel, ROOT), prob))
    for p in glob.glob(os.path.join(ROOT, "profiles", "*", "profile.json")):
        auto = json.load(open(p, encoding="utf-8")).get("suggested", {}).get("automation", {})
        for k in auto:
            if k not in ("immutablePaths", "rulesChecks", "approvalGates", "riskSignals", "gateConditional"):
                err("%s: unknown suggested.automation key %s" % (os.path.relpath(p, ROOT), k))
        for item in auto.get("rulesChecks", []) + auto.get("approvalGates", []):
            try:
                re.compile(item["pattern"])
            except (re.error, KeyError):
                err("%s: invalid automation pattern %r" % (os.path.relpath(p, ROOT), item))


def main():
    for f in (check_json, check_python, check_agents_skills, check_profiles, check_automation, check_hooks, check_versions, check_links_and_mermaid):
        try:
            f()
        except Exception as e:  # report, keep going
            err("%s crashed: %r" % (f.__name__, e))
    print("validate: %d error(s)" % len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
