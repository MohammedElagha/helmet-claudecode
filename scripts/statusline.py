#!/usr/bin/env python3
"""Helmet status line: shows ACTIVE context (current_usage of the last API call)
and shares it with the context monitor via <state>/<session>.metrics.json."""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helmet_common import ensure_state_dir, load_config, state_dir  # noqa: E402


def main():
    try:
        d = json.load(sys.stdin)
    except ValueError:
        return
    ctx = (load_config().get("context") or {})
    t = {"warn": 100000, "compact": 120000, "critical": 140000, "max": 150000, **(ctx.get("thresholds") or {})}
    cw = d.get("context_window") or {}
    win = int(cw.get("context_window_size") or 0) or int(ctx.get("default_window", 200000))
    u = cw.get("current_usage") or {}
    tok = sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    f = min(win * float(ctx.get("autocompact_safety_ratio", 0.75)), t["max"]) / t["max"]
    col = "31" if tok >= t["critical"] * f else "33" if tok >= t["compact"] * f else "36" if tok >= t["warn"] * f else "32"
    sid = str(d.get("session_id") or "")
    if re.fullmatch(r"[A-Za-z0-9_-]{1,128}", sid):
        try:
            sd = state_dir()
            ensure_state_dir(sd)
            p = os.path.join(sd, sid + ".metrics.json")
            with open(p + ".%d" % os.getpid(), "w") as fh:
                json.dump({"tokens": tok, "window": win, "ts": int(time.time())}, fh)
            os.replace(p + ".%d" % os.getpid(), p)
        except OSError:
            pass
    model = (d.get("model") or {}).get("display_name") or ""
    sys.stdout.write("\033[%sm ctx %dk/%dk (%d%%)\033[0m · %s" % (col, tok // 1000, win // 1000, tok * 100 // win, model))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    sys.exit(0)
