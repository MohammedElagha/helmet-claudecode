import json
import os
import unittest

from helpers import ROOT, make_project, run

MON = os.path.join(ROOT, "scripts", "context_monitor.py")


def transcript(proj, tokens, sidechain=False):
    p = os.path.join(proj, "t.jsonl")
    line = {"type": "assistant", "isSidechain": sidechain, "message": {"model": "m", "usage": {"input_tokens": tokens, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}}
    with open(p, "w") as f:
        f.write(json.dumps(line) + "\n")
    return p


def fire(proj, event, sid, tokens, extra=None):
    data = {"session_id": sid, "transcript_path": transcript(proj, tokens), "hook_event_name": event}
    data.update(extra or {})
    r = run([MON, event], stdin=json.dumps(data), env={"CLAUDE_PROJECT_DIR": proj})
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout) if r.stdout.strip() else {}


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.p = make_project({".claude/helmet.json": {"context": {"default_window": 1000000}}})

    def test_below_threshold_silent(self):
        self.assertEqual(fire(self.p, "prompt", "s1", 50000), {})

    def test_each_level_fires_once(self):
        o = fire(self.p, "prompt", "s2", 105000)
        self.assertIn("early warning", o["systemMessage"])
        self.assertEqual(fire(self.p, "prompt", "s2", 106000), {})  # no duplicate
        o = fire(self.p, "prompt", "s2", 125000)
        self.assertIn("compaction recommended", o["systemMessage"])

    def test_critical_asks_once(self):
        o = fire(self.p, "tool", "s3", 141000)
        self.assertIn("AskUserQuestion", o["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(fire(self.p, "tool", "s3", 142000), {})

    def test_sessions_are_independent(self):
        fire(self.p, "prompt", "a", 105000)
        self.assertIn("systemMessage", fire(self.p, "prompt", "b", 105000))

    def test_compaction_resets_cycle(self):
        fire(self.p, "prompt", "s4", 105000)
        fire(self.p, "session-start", "s4", 0, {"source": "compact"})
        self.assertIn("systemMessage", fire(self.p, "prompt", "s4", 105000))

    def test_subagent_events_ignored(self):
        self.assertEqual(fire(self.p, "prompt", "s5", 145000, {"agent_id": "sub1"}), {})

    def test_stop_blocks_once_for_critical(self):
        o = fire(self.p, "stop", "s6", 141000)
        self.assertEqual(o.get("decision"), "block")
        self.assertEqual(fire(self.p, "stop", "s6", 141000, {"stop_hook_active": True}), {})

    def test_small_window_scales_thresholds(self):
        p = make_project({".claude/helmet.json": {"context": {"default_window": 100000}}})
        o = fire(p, "prompt", "s7", 60000)  # 0.75*100k cap scales 100k warn threshold down
        self.assertIn("systemMessage", o)

    def test_bad_session_id_ignored(self):
        self.assertEqual(fire(self.p, "prompt", "../evil", 145000), {})


if __name__ == "__main__":
    unittest.main()
