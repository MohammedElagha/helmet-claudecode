#!/usr/bin/env python3
"""Helmet multi-host PreToolUse guard (Claude Code, Codex, Antigravity, OpenCode).

Registered once per host; it only acts on Helmet subagents, identified by
`agent_type` / `agentName` / `agent` (or HELMET_AGENT env). Every other caller
(main thread, user agents, built-in agents) is allowed untouched.

Roles come from .claude/helmet.json or .helmet/helmet.json -> "guard".
Protocol:
  - Claude / Codex / OpenCode: exit 0 = allow, exit 2 = block (stderr message)
  - Antigravity (--host antigravity or toolCall payload): exit 0 + stdout JSON
    {"decision": "allow"} or {"decision": "deny", "reason": "..."}
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helmet_common import load_config, match_any, project_dir  # noqa: E402

READONLY_GIT = r"git(\s+-C\s+\S+)?\s+(diff|log|status|show|blame|ls-files|grep|rev-parse|merge-base)(\s|$)"
CHAIN_SPLIT = re.compile(r"\s*(?:&&|;|\|\|)\s*")
UNSAFE = re.compile(r"[<>`$\n\\]|(?<!&)&(?!&)")  # redirects, substitution, variables, background, escapes
PIPE_FILTERS = ("head", "tail", "wc", "grep", "cut", "nl")  # read-only stdout filters allowed after a pipe
BAD_FLAGS = re.compile(r"--(fix|output|ext-diff)\b|\s-o(\s|$)|\s(--env|-c|--configuration|--bootstrap|--no-configuration)([\s=]|$)")

# role -> (bash policy, write policy)
ROLES = {
    "helmet-code-reviewer": ("review", None),
    "helmet-debugger": ("readonly", None),
    "helmet-security-reviewer": ("review", None),
    "helmet-docs-updater": ("readonly", "docs"),
    "helmet-functional-tester": ("tests", "tests"),
    "helmet-performance-tester": ("perf", "perf"),
}
DEFAULT_SCOPES = {
    "docs": ["docs/**/*.md", "README.md"],
    "tests": ["tests/**", "test/**", "**/*.test.*", "**/*_test.*", "**/*.spec.*"],
    "perf": ["tests/performance/**", "tests/Performance/**", ".claude/helmet/perf-out/**", ".helmet/perf-out/**", "docs/performance/**"],
}

BASH_TOOLS = {"Bash", "bash", "shell", "run_command"}
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "edit", "write", "patch", "multiedit", "edit_file", "write_file"}


def parse_host_arg(argv):
    for i, a in enumerate(argv[1:], 1):
        if a == "--host" and i + 1 < len(argv):
            return argv[i + 1].strip().lower()
        if a.startswith("--host="):
            return a.split("=", 1)[1].strip().lower()
    return None


def detect_host(data, cli_host=None):
    if cli_host:
        return "antigravity" if cli_host == "agy" else cli_host
    if isinstance(data, dict):
        if data.get("host"):
            return str(data["host"]).lower()
        if "toolCall" in data or "hookEventName" in data:
            return "antigravity"
    return "claude"


def allow(host):
    if host == "antigravity":
        sys.stdout.write(json.dumps({"decision": "allow"}) + "\n")
    sys.exit(0)


def block(msg, host):
    full = "Blocked by Helmet guard: " + msg
    if host == "antigravity":
        sys.stdout.write(json.dumps({"decision": "deny", "reason": full}) + "\n")
        sys.exit(0)
    sys.stderr.write(full + "\n")
    sys.exit(2)


def role_of(agent_type):
    return ROLES.get((agent_type or "").split(":")[-1])


def prefix_match(cmd, prefixes):
    for p in prefixes:
        p = p.strip()
        if p and (cmd == p or cmd.startswith(p + " ")):
            return True
    return False


def split_chain(cmd):
    """Split `a && b; c | head` into single commands. Pipes only into read-only filters. None if unsafe."""
    if UNSAFE.search(cmd):
        return None
    parts = []
    for seg in CHAIN_SPLIT.split(cmd.strip()):
        pipe = [x.strip() for x in seg.split("|")]
        if not pipe[0] or any(not x for x in pipe):
            return None
        if any(x.split()[0] not in PIPE_FILTERS for x in pipe[1:]):
            return None
        parts.append(pipe[0])
    return parts


def check_bash(cmd, policy, guard, host):
    parts = split_chain(cmd)
    if parts is None:
        block("redirects, command substitution, variables, background jobs and non-filter pipes are not allowed for this agent; "
              "plain `a && b`, `a; b` and `a | head` chains of allowlisted commands are.", host)
    for c in parts:
        check_one(c, policy, guard, host)


def check_one(c, policy, guard, host):
    if BAD_FLAGS.search(c) and not prefix_match(c, guard.get("allowFlags", [])):
        block("output/fix/alternate-config flags are not allowed for this agent.", host)
    if re.match(r"^" + READONLY_GIT, c):
        return
    extra = list(guard.get("readonlyCommands", []))
    tests = list(guard.get("testCommands", []))
    allowed = {
        "readonly": extra,
        "review": extra + tests,
        "tests": extra + tests,
        "perf": extra + list(guard.get("perfCommands", [])) + tests + ["k6 version", "k6 inspect", "nproc", "free", "uptime"],
    }[policy]
    if prefix_match(c, allowed):
        return
    block("command not in the allowlist for this agent (helmet.json -> guard). Allowed prefixes: git read-only, " + (", ".join(allowed) or "none") + ".", host)


def check_write(path, policy, guard, root, host):
    rel = path.replace("\\", "/")
    root = root.replace("\\", "/").rstrip("/") + "/"
    if rel.startswith(root):
        rel = rel[len(root):]
    if rel.startswith("/") or ".." in rel.split("/"):
        block("path outside the project is not allowed: " + path, host)
    scopes = (guard.get("scopes") or {}).get(policy) or DEFAULT_SCOPES[policy]
    if not match_any(rel, scopes):
        block("this agent may only modify %s (got: %s)." % (", ".join(scopes), rel), host)


def extract_event(data, host):
    """Normalize (agent_type, tool_name, tool_input, cwd) across Claude, Codex, Antigravity, OpenCode."""
    agent_type = (
        data.get("agent_type")
        or data.get("agentName")
        or data.get("agent_name")
        or data.get("subagent_name")
        or data.get("agent")
        or os.environ.get("HELMET_AGENT")
    )
    cwd = data.get("cwd") or project_dir()
    if host == "antigravity" or isinstance(data.get("toolCall"), dict):
        tc = data.get("toolCall") or {}
        tool = tc.get("name") or data.get("tool_name") or ""
        ti = tc.get("args") or data.get("tool_input") or {}
    else:
        tool = data.get("tool_name") or data.get("tool") or ""
        ti = data.get("tool_input") or data.get("args") or {}
    return agent_type, str(tool), ti if isinstance(ti, dict) else {}, cwd


def main():
    cli_host = parse_host_arg(sys.argv)
    try:
        data = json.load(sys.stdin)
    except ValueError:
        allow(cli_host or "claude")
    host = detect_host(data, cli_host)
    agent_type, tool, ti, cwd = extract_event(data, host)
    role = role_of(agent_type)
    if not role:
        # Main thread / other agents: optional automation policies (no-op unless a module is enabled).
        try:
            import auto_hook
            verdict = auto_hook.pre_check(tool, ti, cwd)
        except Exception as exc:  # never wedge a session on automation bugs
            sys.stderr.write("helmet automation error (allowing): %s\n" % exc)
            verdict = None
        if verdict:
            action, msg = verdict
            if action == "ask" and host == "claude":
                sys.stdout.write(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                                                     "permissionDecisionReason": "Helmet: " + msg}}) + "\n")
                sys.exit(0)
            block(msg, host)
        allow(host)
    bash_policy, write_policy = role
    guard = load_config(cwd).get("guard") or {}
    if tool in BASH_TOOLS:
        cmd = ti.get("command") or ti.get("CommandLine") or ti.get("cmd") or ""
        check_bash(str(cmd), bash_policy, guard, host)
    elif tool in WRITE_TOOLS:
        if not write_policy:
            block("this agent is read-only.", host)
        target_path = (
            ti.get("file_path")
            or ti.get("notebook_path")
            or ti.get("Path")
            or ti.get("filePath")
            or ti.get("path")
            or ""
        )
        check_write(str(target_path), write_policy, guard, cwd, host)
    allow(host)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as exc:  # fail open on guard bugs, never wedge a session
        sys.stderr.write("helmet guard error (allowing): %s\n" % exc)
    sys.exit(0)
