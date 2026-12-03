import json
import os
import shutil
import unittest

from helpers import helmet, make_project, tree

SETTINGS = {"permissions": {"allow": ["Bash(ls)"]}, "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}}


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.p = make_project({"package.json": {"scripts": {"test": "jest"}}, "CLAUDE.md": "# mine\n", ".claude/settings.json": SETTINGS})
        self.addCleanup(shutil.rmtree, self.p, True)

    def test_dry_run_writes_nothing(self):
        before = tree(self.p)
        r = helmet("install", "--dry-run", "--root", self.p)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(before, tree(self.p))

    def test_install_idempotent_and_preserves_user_settings(self):
        self.assertEqual(helmet("install", "--root", self.p, "--claude-md").returncode, 0)
        snap = tree(self.p)
        r = helmet("install", "--root", self.p, "--claude-md")
        self.assertEqual(r.returncode, 0)
        self.assertEqual({k: v for k, v in snap.items() if "backups" not in k}, {k: v for k, v in tree(self.p).items() if "backups" not in k})
        s = json.load(open(os.path.join(self.p, ".claude/settings.json")))
        self.assertEqual(s["permissions"], SETTINGS["permissions"])
        cmds = [h["command"] for g in s["hooks"]["Stop"] for h in g["hooks"]]
        self.assertIn("echo mine", cmds)
        self.assertEqual(sum("helmet/scripts" in c for c in cmds), 1)
        self.assertEqual(open(os.path.join(self.p, "CLAUDE.md")).read().count("helmet:begin"), 1)

    def test_conflict_is_not_overwritten(self):
        target = os.path.join(self.p, ".claude/agents/helmet-debugger.md")
        os.makedirs(os.path.dirname(target))
        open(target, "w").write("my own agent\n")
        r = helmet("install", "--root", self.p)
        self.assertIn("CONFLICT", r.stdout)
        self.assertEqual(open(target).read(), "my own agent\n")
        r = helmet("install", "--root", self.p, "--force")
        self.assertIn("backup", r.stdout)
        self.assertNotEqual(open(target).read(), "my own agent\n")
        backups = [f for dp, _, fs in os.walk(os.path.join(self.p, ".claude/helmet/backups")) for f in fs]
        self.assertIn("helmet-debugger.md", backups)

    def test_existing_config_never_overwritten(self):
        cfg = os.path.join(self.p, ".claude/helmet.json")
        open(cfg, "w").write('{"custom": true}\n')
        helmet("install", "--root", self.p)
        self.assertEqual(open(cfg).read(), '{"custom": true}\n')

    def test_invalid_settings_not_touched(self):
        open(os.path.join(self.p, ".claude/settings.json"), "w").write("{broken")
        r = helmet("install", "--root", self.p)
        self.assertIn("SKIPPED", r.stdout)
        self.assertEqual(open(os.path.join(self.p, ".claude/settings.json")).read(), "{broken")

    def test_uninstall_restores_user_state(self):
        helmet("install", "--root", self.p, "--claude-md")
        r = helmet("uninstall", "--root", self.p)
        self.assertEqual(r.returncode, 0, r.stderr)
        s = json.load(open(os.path.join(self.p, ".claude/settings.json")))
        self.assertEqual(s, SETTINGS)
        self.assertEqual(open(os.path.join(self.p, "CLAUDE.md")).read(), "# mine\n")
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude/agents/helmet-debugger.md")))

    def test_uninstall_keeps_modified_files(self):
        helmet("install", "--root", self.p)
        f = os.path.join(self.p, ".claude/agents/helmet-debugger.md")
        open(f, "a").write("edited\n")
        r = helmet("uninstall", "--root", self.p)
        self.assertIn("KEPT", r.stdout)
        self.assertTrue(os.path.exists(f))

    def test_global_requires_explicit_approval(self):
        r = helmet("install", "--scope", "global", "--dry-run")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--approve-global", r.stderr)

    def test_selective_components(self):
        helmet("install", "--root", self.p, "--components", "agents,skills", "--profiles", "none")
        self.assertTrue(os.path.exists(os.path.join(self.p, ".claude/agents/helmet-code-reviewer.md")))
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude/helmet/perf")))
        s = json.load(open(os.path.join(self.p, ".claude/settings.json")))
        self.assertEqual(s, SETTINGS)

    def test_validate_and_doctor(self):
        helmet("install", "--root", self.p)
        self.assertEqual(helmet("validate", "--root", self.p).returncode, 0)
        self.assertEqual(helmet("doctor", "--root", self.p).returncode, 0)
        os.remove(os.path.join(self.p, ".claude/helmet/scripts/guard.py"))
        self.assertEqual(helmet("validate", "--root", self.p).returncode, 1)

    def test_unknown_inputs_rejected(self):
        self.assertNotEqual(helmet("install", "--root", self.p, "--components", "bogus").returncode, 0)
        self.assertNotEqual(helmet("install", "--root", self.p, "--profiles", "cobol").returncode, 0)

    def test_update_requires_install(self):
        self.assertNotEqual(helmet("update", "--root", self.p).returncode, 0)


if __name__ == "__main__":
    unittest.main()
