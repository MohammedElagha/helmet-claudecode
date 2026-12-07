#!/usr/bin/env python3
"""Helmet context monitor: warns about ACTIVE context size (not cumulative tokens).

Usage (hook command): context_monitor.py [--host claude|codex|antigravity|opencode] <session-start|prompt|tool|stop>
Reads hook JSON on stdin, prints hook JSON on stdout, always exits 0.
Token source: status line metrics when fresh, else the last main-thread
assistant usage in a bounded tail of the transcript. State is per session.
Config: .claude/helmet.json or .helmet/helmet.json -> "context" (thresholds etc.).
"""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from helmet_common import ensure_state_dir, load_config, read_json, state_dir  # noqa: E402

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None

LEVELS = ("warn", "compact", "critical", "max")
DEFAULTS = {
    "enabled": True,
    "thresholds": {"warn": 100000, "compact": 120000, "critical": 140000, "max": 150000},
    "default_window": 200000,
    "autocompact_safety_ratio": 0.75,
    "metrics_max_age_s": 90,
    "transcript_tail_bytes": 524288,
    "reset_below_ratio": 0.5,
    "state_retention_days": 7,
}
STATE = state_dir()


def parse_args(argv):
    host, event = None, ""
    i = 1
    while i < len(argv):
        if argv[i] == "--host" and i + 1 < len(argv):
            host = argv[i + 1].strip().lower()
            i += 2
        elif argv[i].startswith("--host="):
            host = argv[i].split("=", 1)[1].strip().lower()
            i += 1
        else:
            event = argv[i]
            i += 1
    if host == "agy":
        host = "antigravity"
    return host, event


def write_json(path, data):
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def load_cfg(project=None):
    user = load_config(project).get("context") or {}
    cfg = dict(DEFAULTS)
    cfg.update({k: v for k, v in user.items() if k != "thresholds"})
    cfg["thresholds"] = {**DEFAULTS["thresholds"], **(user.get("thresholds") or {})}
    return cfg


def effective_thresholds(cfg, window):
    """Scale thresholds down for small windows so warnings land before auto-compaction."""
    t = {k: int(cfg["thresholds"][k]) for k in LEVELS}
    cap = int(window * float(cfg["autocompact_safety_ratio"])) if window else 0
    if cap and cap < t["max"]:
        f = cap / t["max"]
        t = {k: int(v * f) for k, v in t.items()}
    return t


def tokens_from_transcript(path, max_bytes):
    """Context size = input + cache tokens of the latest main-thread API call."""
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            start = max(0, f.tell() - max_bytes)
            f.seek(start)
            lines = f.read().split(b"\n")
    except (OSError, TypeError):
        return None
    if start:
        lines = lines[1:]
    for raw in reversed(lines):
        if b"compact_boundary" not in raw and b'"usage"' not in raw:
            continue
        try:
            e = json.loads(raw)
        except ValueError:
            continue
        if e.get("type") == "system" and e.get("subtype") == "compact_boundary":
            return 0
        if e.get("type") != "assistant" or e.get("isSidechain"):
            continue
        msg = e.get("message") or {}
        u = msg.get("usage")
        if not u or msg.get("model") == "<synthetic>":
            continue
        return sum(int(u.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"))
    return None


def measure(sid, transcript, cfg, st_dir):
    m = read_json(os.path.join(st_dir, sid + ".metrics.json"), {}) or {}
    window = int(m.get("window") or 0) or int(cfg["default_window"])
    if m.get("tokens") is not None and time.time() - float(m.get("ts", 0)) <= cfg["metrics_max_age_s"]:
        return int(m["tokens"]), window, "statusline"
    return tokens_from_transcript(transcript, int(cfg["transcript_tail_bytes"])), window, "transcript"


def messages(level, tokens, window, t, host="claude"):
    k = lambda n: "%.0fk" % (n / 1000)
    head = "[helmet:context] Active context ~%s of %s window" % (k(tokens), k(window))
    ask_tool = "ask_question" if host == "antigravity" else "AskUserQuestion"
    user = {
        "warn": "%s: early warning (>= %s)." % (head, k(t["warn"])),
        "compact": "%s: compaction recommended (>= %s). Run /compact at a natural break." % (head, k(t["compact"])),
        "critical": "%s: CRITICAL (>= %s). The agent will pause and ask how to proceed." % (head, k(t["critical"])),
        "max": "%s: target maximum reached (>= %s). Compact or start a fresh session soon." % (head, k(t["max"])),
    }[level]
    ask = (
        head + ": CRITICAL threshold reached. At the next safe point (after the current atomic step; never in the "
        "middle of a multi-file edit, migration or test fix), STOP and ask the user ONCE with the " + ask_tool + " tool "
        "(header 'Context'), options exactly: "
        "1) 'Compact and resume' - write a 3-line resume note in chat, then the user runs /compact; "
        "2) 'Continue without compaction'; "
        "3) 'Save progress, fresh session' - write task state, done/remaining steps and changed files to "
        "the Helmet state handoff.md, then the user starts a fresh session; "
        "4) 'Finish current operation, then compact' - finish only the in-flight step, then ask the user to compact. "
        "Never run /compact or /clear yourself. Do not ask again this compaction cycle."
    )
    agent = {
        "warn": head + ": early warning. Stay focused; avoid reading large files unnecessarily.",
        "compact": head + ": recommend compaction to the user at the next natural break (one short line, no question).",
        "critical": ask,
        "max": head + ": target maximum reached. If the user already chose to continue, mention it in one line; do not ask again.",
    }[level]
    return user, agent


def emit(obj):
    if obj is not None:
        sys.stdout.write(json.dumps(obj))


def prune(cfg, st_dir):
    cutoff = time.time() - 86400 * float(cfg["state_retention_days"])
    try:
        for name in os.listdir(st_dir):
            p = os.path.join(st_dir, name)
            if name.endswith((".json", ".lock")) and os.path.getmtime(p) < cutoff:
                os.remove(p)
    except OSError:
        pass


def lock(fh):
    try:
        if fcntl:
            fcntl.flock(fh, fcntl.LOCK_EX)
        elif msvcrt:
            fh.write(" "); fh.flush(); fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)
    except OSError:
        pass  # best effort; state writes are atomic


def main():
    cli_host, event = parse_args(sys.argv)
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return
    host = cli_host or ("antigravity" if ("conversationId" in data or "hookEventName" in data) else "claude")
    if data.get("agent_id") or data.get("agentId"):  # inside a subagent: monitor the main thread only
        if host == "antigravity":
            emit({})
        return
    sid = str(data.get("session_id") or data.get("conversationId") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", sid):
        if host == "antigravity":
            emit({})
        return
    cwd = data.get("cwd")
    cfg = load_cfg(cwd)
    if not cfg.get("enabled", True):
        if host == "antigravity":
            emit({})
        return
    st_dir = state_dir(cwd) if cwd and not os.environ.get("HELMET_STATE_DIR") else STATE
    ensure_state_dir(st_dir)
    state_path = os.path.join(st_dir, sid + ".state.json")

    with open(os.path.join(st_dir, sid + ".lock"), "w") as lk:
        lock(lk)
        state = read_json(state_path, {}) or {}
        state.setdefault("fired", [])
        state.setdefault("cycle", 0)

        if event == "session-start":
            out = {} if host == "antigravity" else None
            if data.get("source") == "compact":
                state.update(fired=[], pending=None, cycle=state["cycle"] + 1, last_tokens=0)
                try:
                    os.remove(os.path.join(st_dir, sid + ".metrics.json"))
                except OSError:
                    pass
                write_json(state_path, state)
            elif data.get("source") in ("startup", "clear", None):
                prune(cfg, st_dir)
                if os.path.exists(os.path.join(st_dir, "handoff.md")):
                    msg = (
                        "[helmet:context] A saved task handoff exists at " + os.path.join(st_dir, "handoff.md") + ". "
                        "If the user asks to resume, read it; delete it once the task is resumed."
                    )
                    if host == "antigravity":
                        out = {"systemMessage": msg}
                    else:
                        out = {"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": msg}}
            emit(out)
            return

        transcript = data.get("transcript_path") or data.get("transcriptPath")
        tokens, window, source = measure(sid, transcript, cfg, st_dir)
        if tokens is None:
            if host == "antigravity":
                emit({})
            return
        t = effective_thresholds(cfg, window)

        if state["fired"] and tokens < t["warn"] * float(cfg["reset_below_ratio"]):  # missed compaction / big drop
            state.update(fired=[], pending=None, cycle=state["cycle"] + 1)

        crossed = [lv for lv in LEVELS if tokens >= t[lv] and lv not in state["fired"]]
        user_msg = agent_msg = None
        if crossed:
            top = crossed[-1]
            state["fired"] = [lv for lv in LEVELS if lv in state["fired"] or lv in crossed]
            user_msg, agent_msg = messages(top, tokens, window, t, host=host)
            if "critical" in crossed and top == "max":  # jumped past critical: still ask once
                agent_msg = messages("critical", tokens, window, t, host=host)[1]
        elif state.get("pending"):
            agent_msg = state["pending"]
        state["pending"] = None
        state.update(last_tokens=tokens, window=window, source=source, ts=int(time.time()))

        out = {}
        if user_msg:
            out["systemMessage"] = user_msg
        if agent_msg:
            if host == "antigravity":
                if event == "stop":
                    if "ask_question" in agent_msg and not data.get("stop_hook_active"):
                        out.update(decision="continue", reason=agent_msg)
                    else:
                        state["pending"] = agent_msg
                else:
                    out["systemMessage"] = agent_msg
            else:
                if event in ("prompt", "tool"):
                    out["hookSpecificOutput"] = {
                        "hookEventName": "UserPromptSubmit" if event == "prompt" else "PostToolUse",
                        "additionalContext": agent_msg,
                    }
                elif event == "stop":
                    if ("AskUserQuestion" in agent_msg or "ask_question" in agent_msg) and not data.get("stop_hook_active"):
                        out.update(decision="block", reason=agent_msg)  # continue once to ask the user
                    else:
                        state["pending"] = agent_msg  # deliver on next prompt/tool event
        write_json(state_path, state)
        emit(out if (out or host == "antigravity") else None)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:  # never break the session
        sys.stderr.write("helmet context monitor: %s\n" % exc)
    sys.exit(0)
