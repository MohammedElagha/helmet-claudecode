#!/usr/bin/env python3
"""Hook-side enforcement of the automation modules for the MAIN thread.

``guard.py`` (already registered on every host) calls ``pre_check`` for callers that are not Helmet
subagents, so no new pre-tool hook is needed. ``auto_hook.py post-edit`` is the optional
post-edit hook (Claude Code and Codex) that feeds rule violations back to the agent.
Everything is a no-op unless the matching module is enabled; internal errors fail open.

Enforced (when enabled):
  rules     protected paths, immutable-once-committed paths (edit time)
  approval  command gates (force push, hard reset, drop database, profile-supplied patterns) until a
            fresh human approval for that gate exists; HUMAN_GUIDED task lock blocks code edits
  workflow  optional: no code edits / commits / direct merges on protected branches
Exit: 0 allow, 2 block (stderr = message). Hosts that use a JSON protocol are handled by guard.py.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from auto_common import acfg, current_branch, enabled, match_any, repo_root  # noqa: E402

BASH_TOOLS = {"Bash", "bash", "shell", "run_command"}
WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit", "edit", "write", "patch", "multiedit", "edit_file", "write_file"}
PATH_KEYS = ("file_path", "notebook_path", "Path", "filePath", "path")


def rel_path(ti, root):
    """Project-relative posix path of the tool target ('' if none, '../..' form if outside the project)."""
    p = next((str(ti[k]) for k in PATH_KEYS if ti.get(k)), "")
    if not p:
        return ""
    try:  # realpath makes Windows 8.3 short names, macOS /private prefixes and symlinks compare equal
        ap = os.path.realpath(p if os.path.isabs(p) else os.path.join(root, p))
        return os.path.relpath(ap, os.path.realpath(root)).replace("\\", "/")
    except ValueError:  # different drive on Windows
        return p.replace("\\", "/")


def pre_check(tool, ti, cwd):
    """Return None to allow, or (action, message) with action 'block' or 'ask'."""
    cfg = acfg(cwd)
    mods = cfg["modules"]
    if not any(mods.values()):
        return None
    root = repo_root(cwd)
    if tool in BASH_TOOLS:
        cmd = str(ti.get("command") or ti.get("CommandLine") or ti.get("cmd") or "")
        if enabled(cfg, "approval"):
            import auto_approval
            g = auto_approval.match_gate(cfg, cmd)
            if g and not auto_approval.Store(cfg, root).approved(g["id"]):
                return (cfg["approval"]["gateAction"] if cfg["approval"]["gateAction"] == "ask" else "block",
                        "EXTREME-risk command (%s). Needs a fresh human approval: request one with "
                        "`python3 <helmet>/scripts/automation.py approval request %s \"<what and why>\"`, ask the user, record their answer with "
                        "`approval decide <id> approved|rejected|modified`. Silence/timeout never authorizes it." % (g.get("message", g["id"]), g["id"]))
        b = cfg["workflow"]["branching"]
        if enabled(cfg, "workflow") and b.get("enforce") and current_branch(root) in b["protected"]:
            import re
            if re.search(r"\bgit\s+commit\b", cmd) or (re.search(r"\bgit\s+merge\b", cmd) and "--abort" not in cmd):
                return ("block", "workflow: no commits or direct merges on '%s'. Use `automation.py gate start <name>` and `gate finish`." % current_branch(root))
        return None
    if tool in WRITE_TOOLS:
        rel = rel_path(ti, root)
        if not rel or os.path.isabs(rel) or ".." in rel.split("/"):
            return None
        allow = cfg["approval"]["checkpointAllow"]
        if enabled(cfg, "rules"):
            import auto_rules
            from auto_common import merge_base
            f = auto_rules.check_path_policy(cfg, rel, root, merge_base(cfg["workflow"]["base"], root))
            if f:
                return ("block", "rules: %s (%s)" % (f[0]["message"], rel))
        if enabled(cfg, "approval") and not match_any(rel, allow):
            import auto_approval
            if auto_approval.Store(cfg, root).locked():
                return ("block", "HUMAN_GUIDED task lock: a review checkpoint is open. Wait for the user's approve/reject/modify, then `approval decide <id> ...`.")
        b = cfg["workflow"]["branching"]
        if enabled(cfg, "workflow") and b.get("enforce") and current_branch(root) in b["protected"] and not match_any(rel, allow):
            return ("block", "workflow: no code edits on '%s'. Start a branch: `automation.py gate start <name>`." % current_branch(root))
    return None


def post_edit(data):
    cfg = acfg(data.get("cwd"))
    if not enabled(cfg, "rules"):
        return 0
    ti = data.get("tool_input") or {}
    root = repo_root(data.get("cwd"))
    rel = rel_path(ti, root)
    if not rel or os.path.isabs(rel) or ".." in rel.split("/"):
        return 0
    import auto_rules
    findings = auto_rules.check_files(cfg, [rel], None, root)
    if findings:
        sys.stderr.write("Rule check for %s:\n%s\nFix ERRORs now; 'approval' items are non-blocking (justify in the report); WARN = verify.\n" % (rel, auto_rules.render(findings)))
        return 2 if any(f["severity"] in ("error", "warn") for f in findings) else 0
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    if "post-edit" in argv:
        tool = data.get("tool_name") or ""
        return post_edit(data) if tool in WRITE_TOOLS else 0
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as exc:  # fail open
        sys.stderr.write("helmet automation hook error (allowing): %s\n" % exc)
        sys.exit(0)
