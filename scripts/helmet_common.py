"""Shared helpers for Helmet runtime scripts (stdlib only)."""
import json
import os
import re

CONFIG_REL = os.path.join(".claude", "helmet.json")


def project_dir():
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd()


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def load_config(project=None):
    """Project config (.claude/helmet.json); {} when absent or invalid."""
    cfg = read_json(os.path.join(project or project_dir(), CONFIG_REL), {})
    return cfg if isinstance(cfg, dict) else {}


def state_dir(project=None):
    return os.environ.get("HELMET_STATE_DIR") or os.path.join(project or project_dir(), ".claude", "helmet", "state")


def ensure_state_dir(path):
    """Create the state dir and keep it out of Git."""
    os.makedirs(path, exist_ok=True)
    ignore = os.path.join(path, ".gitignore")
    if not os.path.exists(ignore):
        try:
            with open(ignore, "w", encoding="utf-8") as f:
                f.write("*\n!.gitignore\n")
        except OSError:
            pass


def glob_to_regex(pattern):
    """Glob with ** support -> compiled regex (posix-style relative paths)."""
    i, out = 0, ""
    while i < len(pattern):
        c = pattern[i]
        if pattern.startswith("**/", i):
            out += "(?:.*/)?"; i += 3; continue
        if pattern.startswith("**", i):
            out += ".*"; i += 2; continue
        out += "[^/]*" if c == "*" else ("[^/]" if c == "?" else re.escape(c))
        i += 1
    return re.compile("^" + out + "$")


def match_any(rel, patterns):
    return any(glob_to_regex(p).match(rel) for p in patterns)
