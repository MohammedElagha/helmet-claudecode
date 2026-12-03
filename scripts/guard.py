#!/usr/bin/env python3
"""Helmet PreToolUse guard. Registered once (settings or plugin hooks); it only
acts on Helmet subagents, identified by `agent_type` in the hook input. Every
other caller (main thread, user agents, built-in agents) is allowed untouched.

Roles come from .claude/helmet.json -> "guard" (see docs/configuration.md).
Exit 0 = allow, exit 2 = block (stderr returned to the agent).
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helmet_common import load_config, match_any, project_dir  # noqa: E402

READONLY_GIT = r"git(\s+-C\s+\S+)?\s+(diff|log|status|show|blame|ls-files|grep|rev-parse|merge-base)(\s|$)"
SHELL_OPS = re.compile(r"[;&|<>`$]|\\$|\n")
BAD_FLAGS = re.compile(r"--(fix|output|ext-diff)\b|\s-o(\s|$)|\s(--env|-c|--configuration|--bootstrap|--no-configuration)([\s=]|$)")

# role -> (bash policy, write policy)
ROLES = {
    "helmet-code-reviewer": ("readonly", None),
    "helmet-debugger": ("readonly", None),
    "helmet-security-reviewer": ("readonly", None),
    "helmet-docs-updater": ("readonly", "docs"),
    "helmet-functional-tester": ("tests", "tests"),
    "helmet-performance-tester": ("perf", "perf"),
}
DEFAULT_SCOPES = {"docs": ["docs/**/*.md", "README.md"], "tests": ["tests/**", "test/**", "**/*.test.*", "**/*_test.*", "**/*.spec.*"], "perf": ["tests/performance/**", "tests/Performance/**", ".claude/helmet/perf-out/**", "docs/performance/**"]}


def block(msg):
    sys.stderr.write("Blocked by Helmet guard: " + msg + "\n")
    sys.exit(2)


def role_of(agent_type):
    return ROLES.get((agent_type or "").split(":")[-1])


def prefix_match(cmd, prefixes):
    for p in prefixes:
        p = p.strip()
        if p and (cmd == p or cmd.startswith(p + " ")):
            return True
    return False


def check_bash(cmd, policy, guard):
    if SHELL_OPS.search(cmd):
        block("shell operators (; & | < > ` $ newline) are not allowed for this agent; run one plain command at a time.")
    if BAD_FLAGS.search(cmd) and not prefix_match(cmd, guard.get("allowFlags", [])):
        block("output/fix/alternate-config flags are not allowed for this agent.")
    c = cmd.strip()
    if re.match(r"^" + READONLY_GIT, c):
        return
    extra = list(guard.get("readonlyCommands", []))
    allowed = {"readonly": extra,
               "tests": extra + list(guard.get("testCommands", [])),
               "perf": extra + list(guard.get("perfCommands", [])) + ["k6 version", "k6 inspect", "nproc", "free", "uptime"]}[policy]
    if prefix_match(c, allowed):
        return
    block("command not in the allowlist for this agent (.claude/helmet.json -> guard). Allowed prefixes: git read-only, " + (", ".join(allowed) or "none") + ".")


def check_write(path, policy, guard, root):
    rel = path.replace("\\", "/")
    root = root.replace("\\", "/").rstrip("/") + "/"
    if rel.startswith(root):
        rel = rel[len(root):]
    if rel.startswith("/") or ".." in rel.split("/"):
        block("path outside the project is not allowed: " + path)
    scopes = (guard.get("scopes") or {}).get(policy) or DEFAULT_SCOPES[policy]
    if not match_any(rel, scopes):
        block("this agent may only modify %s (got: %s)." % (", ".join(scopes), rel))


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    role = role_of(data.get("agent_type"))
    if not role:
        return
    bash_policy, write_policy = role
    guard = load_config().get("guard") or {}
    tool, ti = data.get("tool_name"), data.get("tool_input") or {}
    if tool == "Bash":
        check_bash(str(ti.get("command") or ""), bash_policy, guard)
    elif tool in ("Edit", "Write", "MultiEdit", "NotebookEdit"):
        if not write_policy:
            block("this agent is read-only.")
        check_write(str(ti.get("file_path") or ti.get("notebook_path") or ""), write_policy, guard, data.get("cwd") or project_dir())


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # fail open on guard bugs, never wedge a session
        sys.stderr.write("helmet guard error (allowing): %s\n" % exc)
    sys.exit(0)
