import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT, helmet, make_project, run, tree

sys.path.insert(0, os.path.join(ROOT, "scripts"))
from agent_adapters import detect_agents, parse_agents_arg  # noqa: E402

GUARD = os.path.join(ROOT, "scripts", "guard.py")
MONITOR = os.path.join(ROOT, "scripts", "context_monitor.py")

try:
    import tomllib  # Python 3.11+
except ImportError:
    tomllib = None


class MultiAgentDetectionTests(unittest.TestCase):
    def test_dynamic_detection_from_project_markers_and_env(self):
        p = make_project({
            "opencode.json": "{}",
            "GEMINI.md": "# rules\n",
            ".codex/config.toml": "",
        })
        self.addCleanup(shutil.rmtree, p, True)
        fake_home = tempfile.mkdtemp(prefix="helmet-home-")
        self.addCleanup(shutil.rmtree, fake_home, True)

        res = detect_agents(p, home=fake_home, env={}, which=lambda b: None)
        self.assertEqual(set(res["detected"]), {"opencode", "antigravity", "codex"})
        self.assertFalse(res["details"]["claude"]["detected"])

        # Add CLI binary detection for claude and agy
        res2 = detect_agents(p, home=fake_home, env={}, which=lambda b: "/usr/bin/" + b if b in ("claude", "agy") else None)
        self.assertEqual(set(res2["detected"]), {"claude", "opencode", "antigravity", "codex"})
        self.assertTrue(any("claude" in x for x in res2["details"]["claude"]["cli"]))
        self.assertTrue(any("agy" in x for x in res2["details"]["antigravity"]["cli"]))

    def test_aliases_and_fallback(self):
        self.assertEqual(parse_agents_arg("agy,oc,codex,claude-code", []), ["antigravity", "opencode", "codex", "claude"])
        self.assertEqual(parse_agents_arg("auto", []), ["claude"])
        self.assertEqual(parse_agents_arg("auto", ["opencode", "codex"]), ["opencode", "codex"])
        self.assertEqual(parse_agents_arg("all", []), ["claude", "opencode", "antigravity", "codex"])
        with self.assertRaises(ValueError):
            parse_agents_arg("unknown-agent", [])


class MultiAgentInstallTests(unittest.TestCase):
    def test_non_claude_install_uses_dot_helmet_and_valid_formats(self):
        user_agy_hooks = {"my-linter": {"PostToolUse": [{"matcher": "edit_file", "hooks": [{"type": "command", "command": "echo lint"}]}]}}
        user_codex_hooks = {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "echo codex-user"}]}]}}
        p = make_project({
            "package.json": {"scripts": {"test": "vitest", "lint": "eslint ."}},
            "AGENTS.md": "# project rules\n",
            ".agents/hooks.json": user_agy_hooks,
            ".codex/hooks.json": user_codex_hooks,
        })
        self.addCleanup(shutil.rmtree, p, True)

        r = helmet("install", "--root", p, "--agents", "opencode,agy,codex", "--agents-md")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

        # Must use .helmet/ and NOT create .claude/
        self.assertTrue(os.path.exists(os.path.join(p, ".helmet", "helmet.json")))
        self.assertTrue(os.path.exists(os.path.join(p, ".helmet", "manifest.json")))
        self.assertFalse(os.path.exists(os.path.join(p, ".claude")))

        # OpenCode agents + plugin
        oc_orch = os.path.join(p, ".opencode", "agents", "helmet-orchestrator.md")
        oc_rev = os.path.join(p, ".opencode", "agents", "helmet-code-reviewer.md")
        oc_plug = os.path.join(p, ".opencode", "plugins", "helmet-guard.js")
        self.assertTrue(os.path.exists(oc_orch))
        self.assertIn("mode: primary", open(oc_orch, encoding="utf-8").read())
        self.assertIn("edit: deny", open(oc_rev, encoding="utf-8").read())
        self.assertTrue(os.path.exists(oc_plug))

        # Antigravity agents + hooks.json (user hooks preserved)
        agy_orch = os.path.join(p, ".agents", "agents", "helmet-orchestrator.md")
        self.assertTrue(os.path.exists(agy_orch))
        agy_txt = open(agy_orch, encoding="utf-8").read()
        self.assertIn("mainAgent: true", agy_txt)
        self.assertIn("invoke_subagent", agy_txt)
        ah = json.load(open(os.path.join(p, ".agents", "hooks.json"), encoding="utf-8"))
        self.assertIn("my-linter", ah)
        self.assertIn("helmet-guard", ah)
        self.assertIn("helmet-context", ah)

        # Codex TOML agents + hooks.json (user hooks preserved)
        codex_rev = os.path.join(p, ".codex", "agents", "helmet-code-reviewer.toml")
        self.assertTrue(os.path.exists(codex_rev))
        toml_txt = open(codex_rev, encoding="utf-8").read()
        if tomllib is not None:
            parsed = tomllib.loads(toml_txt)
            self.assertEqual(parsed["name"], "helmet-code-reviewer")
            self.assertIn("STRICT READ-ONLY", parsed["developer_instructions"])
        ch = json.load(open(os.path.join(p, ".codex", "hooks.json"), encoding="utf-8"))
        stop_cmds = [h["command"] for g in ch["hooks"]["Stop"] for h in g["hooks"]]
        self.assertIn("echo codex-user", stop_cmds)
        self.assertTrue(any(".helmet/scripts/context_monitor.py" in c for c in stop_cmds))

        # Shared .agents/skills/
        self.assertTrue(os.path.exists(os.path.join(p, ".agents", "skills", "helmet-workflow", "SKILL.md")))
        self.assertIn(".helmet/helmet.json", open(os.path.join(p, ".agents", "skills", "helmet-workflow", "SKILL.md"), encoding="utf-8").read())

        # AGENTS.md block
        agents_md = open(os.path.join(p, "AGENTS.md"), encoding="utf-8").read()
        self.assertEqual(agents_md.count("helmet:begin"), 1)
        self.assertIn(".helmet/helmet.json", agents_md)

        # Idempotency
        snap = {k: v for k, v in tree(p).items() if "backups" not in k}
        r2 = helmet("install", "--root", p, "--agents", "opencode,agy,codex", "--agents-md")
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        snap2 = {k: v for k, v in tree(p).items() if "backups" not in k}
        self.assertEqual(snap, snap2)

        # Validate & Doctor
        self.assertEqual(helmet("validate", "--root", p).returncode, 0)
        self.assertEqual(helmet("doctor", "--root", p).returncode, 0)

        # Uninstall restores user hooks and AGENTS.md cleanly
        ru = helmet("uninstall", "--root", p)
        self.assertEqual(ru.returncode, 0, ru.stdout + ru.stderr)
        self.assertEqual(json.load(open(os.path.join(p, ".agents", "hooks.json"), encoding="utf-8")), user_agy_hooks)
        self.assertEqual(json.load(open(os.path.join(p, ".codex", "hooks.json"), encoding="utf-8")), user_codex_hooks)
        self.assertEqual(open(os.path.join(p, "AGENTS.md"), encoding="utf-8").read(), "# project rules\n")
        self.assertFalse(os.path.exists(oc_orch))
        self.assertFalse(os.path.exists(codex_rev))
        self.assertFalse(os.path.exists(agy_orch))

    def test_all_four_agents_together(self):
        p = make_project({"package.json": {"scripts": {"test": "jest"}}})
        self.addCleanup(shutil.rmtree, p, True)
        r = helmet("install", "--root", p, "--agents", "all", "--claude-md", "--agents-md")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(os.path.exists(os.path.join(p, ".claude", "agents", "helmet-orchestrator.md")))
        self.assertTrue(os.path.exists(os.path.join(p, ".opencode", "agents", "helmet-orchestrator.md")))
        self.assertTrue(os.path.exists(os.path.join(p, ".agents", "agents", "helmet-orchestrator.md")))
        self.assertTrue(os.path.exists(os.path.join(p, ".codex", "agents", "helmet-orchestrator.toml")))
        self.assertEqual(helmet("validate", "--root", p).returncode, 0)
        self.assertEqual(helmet("uninstall", "--root", p, "--purge").returncode, 0)


class MultiHostRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.p = make_project({".helmet/helmet.json": {"guard": {"testCommands": ["npm test"]}}})
        self.addCleanup(shutil.rmtree, self.p, True)

    def test_guard_antigravity_json_protocol(self):
        # Reviewer blocked from edit_file -> exit 0 + JSON {"decision": "deny"}
        payload = {
            "hookEventName": "PreToolUse",
            "agentName": "helmet-code-reviewer",
            "cwd": self.p,
            "toolCall": {"id": "t1", "name": "edit_file", "args": {"Path": self.p + "/src/app.py"}},
        }
        r = run([GUARD, "--host", "antigravity"], stdin=json.dumps(payload))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["decision"], "deny")

        # Reviewer allowed git diff via run_command -> exit 0 + JSON {"decision": "allow"}
        payload2 = {
            "hookEventName": "PreToolUse",
            "agentName": "helmet-code-reviewer",
            "cwd": self.p,
            "toolCall": {"id": "t2", "name": "run_command", "args": {"CommandLine": "git diff --stat"}},
        }
        r2 = run([GUARD, "--host", "antigravity"], stdin=json.dumps(payload2))
        self.assertEqual(r2.returncode, 0)
        self.assertEqual(json.loads(r2.stdout)["decision"], "allow")

        # Functional tester allowed npm test and tests/ write, blocked from src/
        payload3 = {
            "hookEventName": "PreToolUse",
            "agentName": "helmet-functional-tester",
            "cwd": self.p,
            "toolCall": {"id": "t3", "name": "write_file", "args": {"Path": self.p + "/tests/new.test.js"}},
        }
        r3 = run([GUARD, "--host", "antigravity"], stdin=json.dumps(payload3))
        self.assertEqual(json.loads(r3.stdout)["decision"], "allow")

    def test_guard_codex_protocol_with_dot_helmet_config(self):
        payload_ok = {"agent_type": "helmet-functional-tester", "tool_name": "Bash", "tool_input": {"command": "npm test"}, "cwd": self.p}
        payload_bad = {"agent_type": "helmet-code-reviewer", "tool_name": "Write", "tool_input": {"file_path": self.p + "/src/x.py"}, "cwd": self.p}
        self.assertEqual(run([GUARD, "--host", "codex"], stdin=json.dumps(payload_ok)).returncode, 0)
        self.assertEqual(run([GUARD, "--host", "codex"], stdin=json.dumps(payload_bad)).returncode, 2)

    @unittest.skipUnless(shutil.which("node"), "node required to test OpenCode JS plugin")
    def test_opencode_js_plugin_end_to_end(self):
        with open(os.path.join(self.p, "package.json"), "w", encoding="utf-8") as f:
            json.dump({"type": "module"}, f)
        r = helmet("install", "--root", self.p, "--agents", "opencode")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        plugin_path = os.path.join(self.p, ".opencode", "plugins", "helmet-guard.js")
        test_js = (
            'import plugin from "file://' + plugin_path.replace("\\", "/") + '";\n'
            'if (plugin.id !== "helmet-guard") process.exit(2);\n'
            '// Test V2 setup(ctx) API\n'
            'const v2Hooks = {};\n'
            'await plugin.setup({\n'
            '  location: { directory: ' + json.dumps(self.p) + ' },\n'
            '  tool: { hook: async (name, fn) => { v2Hooks["tool:" + name] = fn; } },\n'
            '  shell: { hook: async (name, fn) => { v2Hooks["shell:" + name] = fn; } },\n'
            '});\n'
            'await v2Hooks["tool:execute.before"]({ agent: "helmet-code-reviewer", tool: "bash", input: { command: "git status" } });\n'
            'let blockedV2 = false;\n'
            'try {\n'
            '  await v2Hooks["tool:execute.before"]({ agent: "helmet-code-reviewer", tool: "edit", input: { filePath: "src/app.ts" } });\n'
            '} catch (e) { blockedV2 = /Blocked by Helmet guard/.test(e.message); }\n'
            'if (!blockedV2) process.exit(3);\n'
            'console.log("OPENCODE_PLUGIN_OK");\n'
        )
        proc = subprocess.run(["node", "--input-type=module", "-e", test_js], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("OPENCODE_PLUGIN_OK", proc.stdout)

    def test_opencode_global_plugin_uses_absolute_guard_path(self):
        sys.path.insert(0, os.path.join(ROOT, "bin"))
        import helmet as helmet_mod  # noqa: E402
        files = dict((dest, data) for dest, data, _ in helmet_mod.plan_files(
            {"agents", "skills", "runtime", "hooks"}, [], ["opencode"], ".helmet", ".helmet/helmet.json", "global", "python3", root="/tmp/testuser"
        ))
        js = files[".config/opencode/plugins/helmet-guard.js"].decode("utf-8")
        self.assertIn("/tmp/testuser/.helmet/scripts/guard.py", js)


    def test_context_monitor_antigravity_camelcase(self):
        tr = os.path.join(self.p, "transcript.jsonl")
        with open(tr, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "assistant", "message": {"usage": {"input_tokens": 110000}}}) + "\n")
        payload = {"conversationId": "agy_sess_1", "transcriptPath": tr, "cwd": self.p, "hookEventName": "PostToolUse"}
        r = run([MONITOR, "--host", "antigravity", "tool"], stdin=json.dumps(payload))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertIn("[helmet:context]", out.get("systemMessage", ""))

    def test_context_monitor_antigravity_emits_empty_json_when_silent(self):
        payload = {"conversationId": "agy_sess_2", "agentId": "sub_1", "cwd": self.p, "hookEventName": "PostToolUse"}
        r = run([MONITOR, "--host", "antigravity", "tool"], stdin=json.dumps(payload))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {})



if __name__ == "__main__":
    unittest.main()
