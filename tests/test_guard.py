import json
import os
import unittest

from helpers import ROOT, make_project, run

GUARD = os.path.join(ROOT, "scripts", "guard.py")
CFG = {"guard": {"testCommands": ["npm test"], "perfCommands": ["python3 .claude/helmet/perf/http_latency.py"]}}


def call(agent, tool, tool_input, proj):
    payload = {"agent_type": agent, "tool_name": tool, "tool_input": tool_input, "cwd": proj}
    return run([GUARD], stdin=json.dumps(payload), env={"CLAUDE_PROJECT_DIR": proj})


class GuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = make_project({".claude/helmet.json": CFG})

    def test_main_thread_and_foreign_agents_untouched(self):
        self.assertEqual(call(None, "Bash", {"command": "rm -rf /"}, self.p).returncode, 0)
        self.assertEqual(call("someone-else", "Write", {"file_path": self.p + "/x"}, self.p).returncode, 0)

    def test_reviewer_readonly(self):
        for agent in ("helmet-code-reviewer", "helmet:helmet-security-reviewer", "helmet-debugger"):
            r = call(agent, "Write", {"file_path": self.p + "/src/a.py"}, self.p)
            self.assertEqual(r.returncode, 2, agent)
        self.assertEqual(call("helmet-code-reviewer", "Bash", {"command": "git diff --stat"}, self.p).returncode, 0)
        # reviewers may run the project's configured test commands as evidence, but nothing that installs/writes
        self.assertEqual(call("helmet-code-reviewer", "Bash", {"command": "npm test"}, self.p).returncode, 0)
        self.assertEqual(call("helmet-security-reviewer", "Bash", {"command": "npm install"}, self.p).returncode, 2)
        self.assertEqual(call("helmet-debugger", "Bash", {"command": "npm test"}, self.p).returncode, 2)

    def test_allowlisted_chains_pass_but_any_unlisted_part_blocks(self):
        for agent, cmd in (("helmet-code-reviewer", "git status && git diff --stat"),
                           ("helmet-code-reviewer", "git log -5 | head -3"),
                           ("helmet-security-reviewer", "git diff; git log -1"),
                           ("helmet-functional-tester", "git status && npm test | tail -20")):
            self.assertEqual(call(agent, "Bash", {"command": cmd}, self.p).returncode, 0, cmd)
        for cmd in ("git status && rm -rf x", "git diff | sort -o f", "git diff & git log", "git diff || curl x",
                    "git log | tee f", "git status && git diff > f", "git diff && $(id)"):
            self.assertEqual(call("helmet-code-reviewer", "Bash", {"command": cmd}, self.p).returncode, 2, cmd)

    def test_shell_operators_and_flags_blocked(self):
        for cmd in ("git diff; rm -rf x", "git log | sh", "git diff > out.txt", "git status `id`", "git diff $(id)"):
            self.assertEqual(call("helmet-code-reviewer", "Bash", {"command": cmd}, self.p).returncode, 2, cmd)
        self.assertEqual(call("helmet-functional-tester", "Bash", {"command": "npm test --fix"}, self.p).returncode, 2)

    def test_tester_scope(self):
        ok = call("helmet-functional-tester", "Edit", {"file_path": self.p + "/tests/a_test.py"}, self.p)
        bad = call("helmet-functional-tester", "Edit", {"file_path": self.p + "/src/app.py"}, self.p)
        esc = call("helmet-functional-tester", "Edit", {"file_path": self.p + "/tests/../src/app.py"}, self.p)
        self.assertEqual((ok.returncode, bad.returncode, esc.returncode), (0, 2, 2))
        self.assertEqual(call("helmet-functional-tester", "Bash", {"command": "npm test"}, self.p).returncode, 0)

    def test_docs_and_perf_scope(self):
        self.assertEqual(call("helmet-docs-updater", "Write", {"file_path": self.p + "/docs/FEATURES.md"}, self.p).returncode, 0)
        self.assertEqual(call("helmet-docs-updater", "Write", {"file_path": self.p + "/src/x.py"}, self.p).returncode, 2)
        self.assertEqual(call("helmet-performance-tester", "Bash", {"command": "python3 .claude/helmet/perf/http_latency.py 5 /"}, self.p).returncode, 0)
        self.assertEqual(call("helmet-performance-tester", "Bash", {"command": "curl http://example.com"}, self.p).returncode, 2)

    def test_malformed_input_fails_open(self):
        self.assertEqual(run([GUARD], stdin="not json").returncode, 0)


if __name__ == "__main__":
    unittest.main()
