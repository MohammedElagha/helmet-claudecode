import os
import unittest

from helpers import ROOT, run


class RepoTests(unittest.TestCase):
    def test_validate(self):
        r = run([os.path.join(ROOT, "tools", "validate.py")])
        self.assertEqual(r.returncode, 0, r.stdout)

    def test_no_secrets_or_private_references(self):
        r = run([os.path.join(ROOT, "tools", "scan.py")])
        self.assertEqual(r.returncode, 0, r.stdout)


if __name__ == "__main__":
    unittest.main()


class OrchestratorAllowlist(unittest.TestCase):
    def test_both_name_forms(self):
        import os, re
        root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        text = open(os.path.join(root, "agents", "helmet-orchestrator.md"), encoding="utf-8").read()
        allow = re.search(r"^tools:.*?Agent\(([^)]*)\)", text, re.M).group(1)
        for n in ("code-reviewer", "security-reviewer", "functional-tester", "performance-tester", "docs-updater", "implementer", "debugger"):
            self.assertIn("helmet-" + n, allow)
            self.assertIn("helmet:helmet-" + n, allow)
