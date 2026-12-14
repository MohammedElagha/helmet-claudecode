import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class CollectTests(unittest.TestCase):
    def run_collect(self, files):
        d = tempfile.mkdtemp(prefix="helmet-perf-")
        self.addCleanup(shutil.rmtree, d, True)
        out = os.path.join(d, ".claude", "helmet", "perf-out")
        os.makedirs(out)
        for name, data in files.items():
            with open(os.path.join(out, name), "w") as f:
                json.dump(data, f)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "perf", "collect.py")], capture_output=True, text=True,
                           env=dict(os.environ, CLAUDE_PROJECT_DIR=d))
        m = os.path.join(out, "metrics.json")
        return r, (json.load(open(m)) if os.path.exists(m) else None)

    def test_worst_case_of_measured_values_only(self):
        r, m = self.run_collect({
            "browser-1.json": [{"page": "/a", "median": {"lcpMs": 900, "cls": 0.01}}, {"page": "/b", "median": {"lcpMs": 2100, "cls": None}}],
            "profile-1.json": [{"uri": "/a", "phase": "cold", "status": 200, "queries": 99, "requestMs": 500},
                               {"uri": "/a", "phase": "warm", "status": 200, "queries": 10, "requestMs": 20, "dbTotalMs": 3, "duplicates": 1, "nPlusOne": 0, "peakMemMb": 30},
                               {"uri": "/b", "phase": "warm", "status": 500, "queries": 77}]})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(m["browser.lcpMs"], 2100)
        self.assertEqual(m["browser.cls"], 0.01)
        self.assertEqual(m["database.queries"], 10)  # cold phase and failing responses are ignored
        self.assertNotIn("load.p95Ms", m)  # never invented

    def test_nothing_measured_is_an_error(self):
        r, _ = self.run_collect({})
        self.assertEqual(r.returncode, 4)


if __name__ == "__main__":
    unittest.main()
