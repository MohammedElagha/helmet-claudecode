"""Shared perf guards: never target a non-local URL without explicit authorization."""
import json
import os
import sys
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.environ.get("CLAUDE_PROJECT_DIR") or os.path.abspath(os.path.join(HERE, "..", "..", ".."))
OUT = os.path.join(PROJECT, ".claude", "helmet", "perf-out")


def load_cfg():
    return json.load(open(os.environ.get("PERF_CONFIG") or os.path.join(HERE, "perf.config.json")))


def is_local(url):
    return (urlparse(url).hostname or "") in ("127.0.0.1", "localhost", "::1")


def require_authorized(cfg):
    if not is_local(cfg["baseUrl"]) and cfg.get("authorizedRemote") is not True:
        sys.stderr.write("REFUSED: baseUrl %s is not local and authorizedRemote is not true in perf.config.json "
                         "(needs explicit user approval, a test window and stop conditions).\n" % cfg["baseUrl"])
        sys.exit(3)


def out_dir():
    os.makedirs(OUT, exist_ok=True)
    gi = os.path.join(OUT, ".gitignore")
    if not os.path.exists(gi):
        open(gi, "w").write("*\n!.gitignore\n")
    return OUT
