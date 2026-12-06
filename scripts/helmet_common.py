"""Shared helpers for Helmet runtime scripts (stdlib only)."""
import json
import os
import re

CONFIG_REL = os.path.join(".claude", "helmet.json")
ALT_CONFIG_REL = os.path.join(".helmet", "helmet.json")


def project_dir():
    return os.environ.get("CLAUDE_PROJECT_DIR") or os.environ.get("HELMET_PROJECT_DIR") or os.getcwd()


def read_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def config_path(project=None):
    """Locate Helmet config: HELMET_CONFIG_PATH -> .claude/helmet.json -> .helmet/helmet.json."""
    env_cfg = os.environ.get("HELMET_CONFIG_PATH")
    if env_cfg and os.path.exists(env_cfg):
        return env_cfg
    root = project or project_dir()
    for rel in (CONFIG_REL, ALT_CONFIG_REL):
        p = os.path.join(root, rel)
        if os.path.exists(p):
            return p
    return os.path.join(root, CONFIG_REL)


def load_config(project=None):
    """Project config (.claude/helmet.json or .helmet/helmet.json); {} when absent or invalid."""
    cfg = read_json(config_path(project), {})
    return cfg if isinstance(cfg, dict) else {}


def state_dir(project=None):
    if os.environ.get("HELMET_STATE_DIR"):
        return os.environ["HELMET_STATE_DIR"]
    root = project or project_dir()
    if os.path.exists(os.path.join(root, CONFIG_REL)) or os.path.exists(os.path.join(root, ".claude", "helmet")):
        return os.path.join(root, ".claude", "helmet", "state")
    if os.path.exists(os.path.join(root, ALT_CONFIG_REL)) or os.path.exists(os.path.join(root, ".helmet")):
        return os.path.join(root, ".helmet", "state")
    return os.path.join(root, ".claude", "helmet", "state")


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
