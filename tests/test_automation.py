import json
import os
import shutil
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from helpers import ROOT, helmet, make_project, run

AUTO = os.path.join(ROOT, "scripts", "automation.py")
GUARD = os.path.join(ROOT, "scripts", "guard.py")
HOOK = os.path.join(ROOT, "scripts", "auto_hook.py")


def git(repo, *args):
    subprocess.run(["git", "-C", repo, "-c", "user.email=t@example.com", "-c", "user.name=t", "-c", "commit.gpgsign=false"] + list(args),
                   check=True, capture_output=True, text=True)


def make_repo(files, automation=None, branch="feature/x"):
    """Temp git repo: initial commit on main with `files`, then a feature branch."""
    cfg = {"schema": 1, "profiles": [], "commands": {"test": None, "lint": None}}
    if automation is not None:
        cfg["automation"] = automation
    d = make_project(dict({".claude/helmet.json": cfg, "README.md": "x\n"}, **files))
    subprocess.run(["git", "init", "-q"], cwd=d, check=True)
    git(d, "symbolic-ref", "HEAD", "refs/heads/main")
    git(d, "config", "user.email", "t@example.com")   # CI runners have no identity; `gate finish` makes a merge commit
    git(d, "config", "user.name", "t")
    git(d, "config", "commit.gpgsign", "false")
    git(d, "add", "-A")
    git(d, "commit", "-qm", "init")
    if branch:
        git(d, "switch", "-qc", branch)
    return d


def auto(repo, *args, env=None):
    e = {"CLAUDE_PROJECT_DIR": repo, "HELMET_PROJECT_DIR": repo}
    e.update(env or {})
    return run([AUTO] + list(args), cwd=repo, env=e)


def guard(repo, tool, ti, agent=None):
    payload = {"agent_type": agent, "tool_name": tool, "tool_input": ti, "cwd": repo}
    return run([GUARD], stdin=json.dumps(payload), env={"CLAUDE_PROJECT_DIR": repo})


def set_auto(repo, **over):
    p = os.path.join(repo, ".claude", "helmet.json")
    cfg = json.load(open(p))
    a = cfg.setdefault("automation", {})
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict):
            a[k].update(v)
        else:
            a[k] = v
    json.dump(cfg, open(p, "w"))


ON = {m: True for m in ("rules", "risk", "approval", "workflow", "deploy", "ops")}


class BackwardCompat(unittest.TestCase):
    def test_no_block_means_no_behavior_change(self):
        d = make_repo({})
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(guard(d, "Write", {"file_path": d + "/.env"}).returncode, 0)
        self.assertEqual(guard(d, "Bash", {"command": "git push --force origin main"}).returncode, 0)
        r = auto(d, "status")
        self.assertIn("absent", r.stdout)
        self.assertNotRegex(r.stdout, r"\bON\b")

    def test_modules_default_off_even_with_block(self):
        d = make_repo({}, automation={"modules": {"rules": False}})
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(guard(d, "Write", {"file_path": d + "/.env"}).returncode, 0)


class RulesTests(unittest.TestCase):
    def setUp(self):
        self.d = make_repo({"migrations/001.sql": "create table a(id int);\n", "src/a.txt": "ok\n"},
                           automation={"modules": {"rules": True}, "rules": {
                               "immutablePaths": ["migrations/**"],
                               "checks": [{"id": "todo", "paths": ["src/**"], "pattern": "FIXME", "severity": "error", "message": "no FIXME"},
                                          {"id": "layer", "paths": ["src/**"], "pattern": "NEWLAYER", "severity": "approval", "message": "new layer"}]}})
        self.addCleanup(shutil.rmtree, self.d, True)

    def test_protected_and_immutable_paths_block_edits(self):
        self.assertEqual(guard(self.d, "Write", {"file_path": self.d + "/.env"}).returncode, 2)
        self.assertEqual(guard(self.d, "Write", {"file_path": self.d + "/.env.example"}).returncode, 0)
        self.assertEqual(guard(self.d, "Edit", {"file_path": self.d + "/migrations/001.sql"}).returncode, 2)
        self.assertEqual(guard(self.d, "Write", {"file_path": self.d + "/migrations/002.sql"}).returncode, 0)

    def test_checks_flag_only_added_lines(self):
        open(os.path.join(self.d, "src/old.txt"), "w").write("FIXME pre-existing\n")
        git(self.d, "add", "-A"); git(self.d, "commit", "-qm", "old")
        git(self.d, "switch", "-q", "main"); git(self.d, "merge", "-q", "feature/x"); git(self.d, "switch", "-q", "feature/x")
        self.assertEqual(auto(self.d, "rules", "check").returncode, 0)
        open(os.path.join(self.d, "src/a.txt"), "a").write("FIXME new\n")
        r = auto(self.d, "rules", "check")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("no FIXME", r.stdout)

    def test_approval_severity_is_informational_exit_3(self):
        open(os.path.join(self.d, "src/b.txt"), "w").write("NEWLAYER\n")
        self.assertEqual(auto(self.d, "rules", "check").returncode, 3)

    def test_post_edit_hook_feeds_back(self):
        open(os.path.join(self.d, "src/a.txt"), "a").write("FIXME again\n")
        payload = {"tool_name": "Edit", "tool_input": {"file_path": self.d + "/src/a.txt"}, "cwd": self.d}
        r = run([HOOK, "post-edit"], stdin=json.dumps(payload), env={"CLAUDE_PROJECT_DIR": self.d})
        self.assertEqual(r.returncode, 2)
        self.assertIn("no FIXME", r.stderr)

    def test_list_applies_path_scoped_rules(self):
        rd = os.path.join(self.d, ".claude/rules")
        os.makedirs(rd)
        open(os.path.join(rd, "a.md"), "w").write("# always\n")
        open(os.path.join(rd, "b.md"), "w").write("---\npaths:\n  - \"src/**\"\n---\n# src\n")
        open(os.path.join(rd, "c.md"), "w").write("---\npaths:\n  - \"docs/**\"\n---\n# docs\n")
        out = auto(self.d, "rules", "list", "--paths", "src/a.txt").stdout
        self.assertIn("a.md", out)
        self.assertIn("b.md", out)
        self.assertNotIn("c.md", out)


class RiskTests(unittest.TestCase):
    def setUp(self):
        self.d = make_repo({"src/app.py": "x=1\n"}, automation={"modules": {"risk": True}})
        self.addCleanup(shutil.rmtree, self.d, True)

    def assess(self, *extra):
        r = auto(self.d, "risk", "assess", "--json", *extra)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_levels_from_real_diff(self):
        self.assertEqual(self.assess()["level"], "LOW")
        open(os.path.join(self.d, "README2.md"), "w").write("docs\n")
        self.assertEqual(self.assess()["level"], "LOW")
        open(os.path.join(self.d, "src/app.py"), "a").write("y=2\n")
        self.assertEqual(self.assess()["level"], "MEDIUM")
        os.makedirs(os.path.join(self.d, "src/auth"))
        open(os.path.join(self.d, "src/auth/login.py"), "w").write("pass\n")
        self.assertEqual(self.assess()["level"], "HIGH")

    def test_semantic_content_raises_level_beyond_path(self):
        open(os.path.join(self.d, "src/app.py"), "a").write("RateLimiter.for_login(limit=30)\n")
        res = self.assess()
        self.assertEqual(res["level"], "HIGH")
        self.assertTrue(any("rate limiting" in w for w in res["reasons"]), res["reasons"])

    def test_removed_guard_counts(self):
        open(os.path.join(self.d, "src/app.py"), "w").write("Gate::authorize('x')\n")
        git(self.d, "add", "-A"); git(self.d, "commit", "-qm", "g")
        git(self.d, "switch", "-q", "main"); git(self.d, "merge", "-q", "feature/x"); git(self.d, "switch", "-q", "feature/x")
        open(os.path.join(self.d, "src/app.py"), "w").write("pass\n")
        self.assertEqual(self.assess()["level"], "HIGH")

    def test_comment_and_plain_template_text_are_low_but_template_code_is_not(self):
        open(os.path.join(self.d, "src/app.py"), "a").write("# note\n")
        self.assertEqual(self.assess()["level"], "LOW")
        os.makedirs(os.path.join(self.d, "views"))
        open(os.path.join(self.d, "views/a.blade.php"), "w").write("<h1>Top sellers (all time)</h1>\n")
        self.assertEqual(self.assess()["level"], "LOW")
        open(os.path.join(self.d, "views/a.blade.php"), "a").write("<p>{{ $x }}</p>\n")
        self.assertEqual(self.assess()["level"], "MEDIUM")

    def test_low_patterns_and_semantic_opt_out(self):
        open(os.path.join(self.d, "src/app.py"), "a").write("x = 2\n")
        set_auto(self.d, risk={"lowPatterns": ["src/**"]})
        self.assertEqual(self.assess()["level"], "LOW")
        open(os.path.join(self.d, "src/app.py"), "a").write("shell_exec('ls')\n")
        self.assertEqual(self.assess()["level"], "HIGH")
        set_auto(self.d, risk={"semantic": {"enabled": False}})
        self.assertNotEqual(self.assess()["level"], "HIGH")

    def test_untracked_files_count_toward_lines(self):
        open(os.path.join(self.d, "src/new.py"), "w").write("a=1\n" * 30)
        self.assertEqual(self.assess()["lines"], 30)

    def test_stricter_of_estimate_and_diff_wins(self):
        open(os.path.join(self.d, "src/app.py"), "a").write("y=2\n")
        res = self.assess("--estimate", "LOW")
        self.assertEqual((res["level"], res["escalated"]), ("MEDIUM", True))
        self.assertEqual(self.assess("--estimate", "CRITICAL")["level"], "CRITICAL")

    def test_custom_signal_and_extreme_policy(self):
        set_auto(self.d, risk={"signals": [{"match": ["src/**"], "level": "EXTREME", "reason": "crown jewels"}]})
        open(os.path.join(self.d, "src/app.py"), "a").write("y=2\n")
        res = self.assess()
        self.assertEqual(res["level"], "EXTREME")
        self.assertTrue(res["policy"]["humanApproval"])
        self.assertEqual(auto(self.d, "risk", "approval-required", "HIGH").returncode, 1)
        self.assertEqual(auto(self.d, "risk", "approval-required", "EXTREME").returncode, 0)

    def test_configurable_threshold(self):
        set_auto(self.d, risk={"approvalAtOrAbove": "HIGH"})
        self.assertEqual(auto(self.d, "risk", "approval-required", "HIGH").returncode, 0)
        self.assertEqual(auto(self.d, "risk", "approval-required", "MEDIUM").returncode, 1)

    def test_existing_highpatterns_still_honored(self):
        p = os.path.join(self.d, ".claude/helmet.json")
        cfg = json.load(open(p)); cfg["risk"] = {"highPatterns": ["src/**"]}; json.dump(cfg, open(p, "w"))
        open(os.path.join(self.d, "src/app.py"), "a").write("y=2\n")
        self.assertEqual(self.assess()["level"], "HIGH")


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        self.d = make_repo({}, automation={"modules": {"approval": True, "rules": True}})
        self.addCleanup(shutil.rmtree, self.d, True)
        self.t = 1_000_000

    def ap(self, *a, now=None):
        return auto(self.d, "approval", *a, env={"HELMET_TEST_NOW": str(now or self.t)})

    def new(self, key="k", cls="irreversible", now=None):
        return self.ap("request", key, "do thing", "--class", cls, now=now).stdout.splitlines()[0]

    def test_timeout_never_authorizes_irreversible(self):
        rid = self.new()
        self.assertEqual(self.ap("status", rid).returncode, 5)
        late = self.t + 3601
        self.assertEqual(self.ap("status", rid, now=late).stdout.strip(), "TIMEOUT")
        r = self.ap("resolve", rid, now=late)
        self.assertEqual(r.returncode, 4)
        self.assertIn("HOLD", r.stdout)
        self.assertNotEqual(self.ap("approved", "--key", "k", now=late).returncode, 0)

    def test_prior_explicit_approval_only_helps_reversible(self):
        first = self.new("deploy-cache", "reversible")
        self.ap("decide", first, "approved", "ok")
        second = self.new("deploy-cache", "reversible", now=self.t + 10)
        r = self.ap("resolve", second, now=self.t + 4000)
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("PROCEED", r.stdout)
        # same key but irreversible or production: never inferred
        for cls in ("irreversible", "production"):
            rid = self.new("deploy-cache", cls, now=self.t + 5000)
            r = self.ap("resolve", rid, now=self.t + 5000 + 4000)
            self.assertEqual(r.returncode, 4, (cls, r.stdout))

    def test_prior_explicit_rejection_is_respected(self):
        a = self.new("wipe", "irreversible")
        self.ap("decide", a, "rejected", "no")
        b = self.new("wipe", "irreversible", now=self.t + 10)
        self.assertEqual(self.ap("resolve", b, now=self.t + 4000).returncode, 1)

    def test_on_timeout_reject_policy(self):
        set_auto(self.d, approval={"onTimeout": "reject"})
        rid = self.new()
        self.assertEqual(self.ap("resolve", rid, now=self.t + 4000).returncode, 1)

    def test_approval_is_bound_to_its_key_and_ttl(self):
        rid = self.new("force-push")
        self.ap("decide", rid, "approved")
        self.assertEqual(self.ap("approved", "--key", "force-push").returncode, 0)
        self.assertNotEqual(self.ap("approved", "--key", "hard-reset").returncode, 0)
        self.assertNotEqual(self.ap("approved", "--key", "force-push", now=self.t + 4000).returncode, 0)

    def test_gated_command_blocked_until_approved(self):
        cmd = "git push --force origin main"
        self.assertEqual(guard(self.d, "Bash", {"command": cmd}).returncode, 2)
        self.assertEqual(guard(self.d, "Bash", {"command": "git status"}).returncode, 0)
        rid = auto(self.d, "approval", "request", "force-push", "approved by test").stdout.splitlines()[0]
        self.assertEqual(guard(self.d, "Bash", {"command": cmd}).returncode, 2)
        auto(self.d, "approval", "decide", rid, "approved", "human said yes")
        self.assertEqual(guard(self.d, "Bash", {"command": cmd}).returncode, 0)
        self.assertEqual(guard(self.d, "Bash", {"command": "git reset --hard HEAD~1"}).returncode, 2)

    def test_gate_action_ask_uses_permission_prompt(self):
        set_auto(self.d, approval={"gateAction": "ask"})
        r = guard(self.d, "Bash", {"command": "git clean -fd"})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_human_guided_checkpoint_locks_edits(self):
        self.ap("mode", "set", "human_guided")
        rid = self.ap("checkpoint", "1", "first task").stdout.splitlines()[0]
        self.assertEqual(self.ap("locked").returncode, 0)
        self.assertEqual(guard(self.d, "Write", {"file_path": self.d + "/src/x.py"}).returncode, 2)
        self.assertEqual(guard(self.d, "Write", {"file_path": self.d + "/docs/n.md"}).returncode, 0)
        self.ap("decide", rid, "modified", "tweak it")
        self.assertEqual(self.ap("locked").returncode, 1)
        self.assertEqual(guard(self.d, "Write", {"file_path": self.d + "/src/x.py"}).returncode, 0)

    def test_decisions_logged_to_memory_and_queried(self):
        rid = self.new("rotate-keys")
        self.ap("decide", rid, "approved", "go")
        mem = open(os.path.join(self.d, ".claude/helmet/decisions.md")).read()
        self.assertIn("| explicit | approved | rotate-keys:", mem)
        self.assertIn("rotate-keys", self.ap("memory", "rotate").stdout)

    def test_profile_gates_extend_defaults(self):
        set_auto(self.d, approval={"gates": [{"id": "wipe-db", "pattern": "wipe-everything", "class": "irreversible", "message": "wipes"}]})
        self.assertEqual(guard(self.d, "Bash", {"command": "tool wipe-everything now"}).returncode, 2)


class GateTests(unittest.TestCase):
    def setUp(self):
        self.d = make_repo({"src/app.py": "x=1\n"}, automation={"modules": {"workflow": True, "risk": True}})
        self.addCleanup(shutil.rmtree, self.d, True)
        open(os.path.join(self.d, "src/app.py"), "a").write("y=2\n")  # MEDIUM

    def g(self, *a):
        return auto(self.d, "gate", *a)

    def test_plan_separates_parallel_and_sequential(self):
        plan = json.loads(self.g("plan", "CRITICAL").stdout)
        self.assertEqual(plan["sequentialAfter"], ["performance"])
        self.assertIn("security", plan["parallel"])
        self.assertTrue(json.loads(self.g("plan", "EXTREME").stdout)["humanApproval"])
        self.assertFalse(json.loads(self.g("plan", "HIGH").stdout)["humanApproval"])

    def test_verify_requires_policy_and_exact_revision(self):
        self.assertEqual(self.g("verify").returncode, 1)
        self.assertEqual(self.g("quality", "MEDIUM", "functional=pass", "review=pass").returncode, 0)
        self.assertEqual(self.g("verify").returncode, 0)
        open(os.path.join(self.d, "src/app.py"), "a").write("z=3\n")
        r = self.g("verify")
        self.assertEqual(r.returncode, 1)
        self.assertIn("different revision", r.stdout)

    def test_commit_after_quality_keeps_marker_valid(self):
        open(os.path.join(self.d, "src/new.py"), "w").write("n=1\n")  # new untracked file
        self.g("quality", "MEDIUM", "functional=pass", "review=pass")
        self.assertEqual(self.g("verify").returncode, 0)
        subprocess.run(["git", "add", "-A"], cwd=self.d, check=True)
        subprocess.run(["git", "commit", "-qm", "task"], cwd=self.d, check=True)
        self.assertEqual(self.g("verify").returncode, 0)

    def test_missing_required_and_underrated_risk_block(self):
        self.g("quality", "MEDIUM", "functional=pass")
        self.assertIn("review", self.g("verify").stdout)
        os.makedirs(os.path.join(self.d, "src/auth"))
        open(os.path.join(self.d, "src/auth/x.py"), "w").write("pass\n")
        self.g("quality", "MEDIUM", "functional=pass", "review=pass")
        r = self.g("verify")
        self.assertEqual(r.returncode, 1)
        self.assertIn("below the diff-based floor HIGH", r.stdout)

    def test_na_only_for_optional_and_needs_reason(self):
        self.assertNotEqual(self.g("quality", "HIGH", "security=na").returncode, 0)
        self.assertNotEqual(self.g("quality", "HIGH", "e2e=na").returncode, 0)
        self.assertEqual(self.g("quality", "HIGH", "e2e=na", "--reason", "e2e=no UI change").returncode, 0)
        self.assertNotEqual(self.g("quality", "CRITICAL", "e2e=na", "--reason", "e2e=x").returncode, 0)

    def test_should_run_skips_passed_check_on_same_revision(self):
        self.g("quality", "MEDIUM", "functional=pass", "review=pass")
        self.assertEqual(self.g("should-run", "functional").returncode, 1)
        self.assertEqual(self.g("should-run", "security").returncode, 0)
        open(os.path.join(self.d, "src/app.py"), "a").write("z=3\n")
        self.assertEqual(self.g("should-run", "functional").returncode, 0)

    def test_attempt_budget_and_no_progress(self):
        self.assertEqual(self.g("attempt", "bug-1", "--signature", "A").returncode, 0)
        self.assertEqual(self.g("attempt", "bug-1", "--signature", "B").returncode, 0)
        self.assertEqual(self.g("attempt", "bug-1", "--signature", "C").returncode, 0)
        r = self.g("attempt", "bug-1", "--signature", "D")
        self.assertEqual(r.returncode, 4)
        self.assertIn("BUDGET", r.stdout)
        self.g("attempt", "bug-2", "--signature", "same")
        r = self.g("attempt", "bug-2", "--signature", "same")
        self.assertEqual(r.returncode, 4)
        self.assertIn("NO PROGRESS", r.stdout)
        self.g("attempt-reset", "bug-2")
        self.assertEqual(self.g("attempt", "bug-2", "--signature", "same").returncode, 0)

    def test_run_uses_configured_commands_and_conditions(self):
        py = json.dumps(sys.executable)
        set_auto(self.d, workflow={"gate": {"useProjectCommands": False, "commands": [[sys.executable, "-c", "print('ok')"]],
                                           "conditional": [{"when": ["src/**"], "run": [sys.executable, "-c", "import sys; sys.exit(3)"]}]}})
        r = self.g("run")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("FAILED (exit 3)", r.stdout)
        self.assertNotIn(py, r.stdout)

    def test_branching_start_and_finish_gate(self):
        d = make_repo({"src/app.py": "x=1\n"}, automation={"modules": {"workflow": True, "risk": True}, "workflow": {
            "branching": {"enabled": True, "enforce": True}, "gate": {"useProjectCommands": False, "commands": []}}}, branch=None)
        self.addCleanup(shutil.rmtree, d, True)
        self.assertEqual(guard(d, "Write", {"file_path": d + "/src/new.py"}).returncode, 2)       # protected branch
        self.assertEqual(guard(d, "Bash", {"command": "git commit -m x"}).returncode, 2)
        self.assertEqual(auto(d, "gate", "start", "add-thing").returncode, 0)
        self.assertEqual(guard(d, "Write", {"file_path": d + "/src/new.py"}).returncode, 0)
        open(os.path.join(d, "src/new.py"), "w").write("a=1\n")
        git(d, "add", "-A"); git(d, "commit", "-qm", "feat")
        r = auto(d, "gate", "finish")
        self.assertEqual(r.returncode, 1, r.stdout)           # no quality marker yet
        auto(d, "gate", "quality", "MEDIUM", "functional=pass", "review=pass")
        r = auto(d, "gate", "finish")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(os.path.exists(os.path.join(d, "src/new.py")))
        self.assertEqual(subprocess.run(["git", "-C", d, "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip(), "main")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200 if self.path == "/ok" else 500)
        self.end_headers()
        self.wfile.write(b"healthy")

    def log_message(self, *a):
        pass


class DeployOpsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Handler)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def repo(self, envs, **extra):
        py = sys.executable
        self.marker = "marker.txt"
        auto_cfg = {"modules": dict(ON), "workflow": {"gate": {"useProjectCommands": False}}, "deploy": dict({"environments": envs}, **extra.pop("deploy", {}))}
        auto_cfg.update(extra)
        d = make_repo({"src/a.txt": "x\n"}, automation=auto_cfg, branch=None)
        self.addCleanup(shutil.rmtree, d, True)
        self.py = py
        return d

    def stage(self, **over):
        env = {"kind": "staging", "authorized": True,
               "steps": [{"name": "touch", "run": [self.py, "-c", "open('marker.txt','w').write('done')"]}],
               "health": {"url": "http://127.0.0.1:%d/ok" % self.port, "retries": 1},
               "rollback": {"strategy": "command", "commands": [[self.py, "-c", "open('rolled.txt','w').write('{previous}')"]]}}
        env.update(over)
        return env

    def test_dry_run_is_default_and_executes_nothing(self):
        self.py = sys.executable
        d = self.repo({"staging": self.stage()})
        r = auto(d, "deploy", "run", "staging")
        self.assertIn("DRY-RUN", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(d, "marker.txt")))

    def test_execute_requires_authorization(self):
        self.py = sys.executable
        d = self.repo({"staging": self.stage(authorized=False)})
        r = auto(d, "deploy", "run", "staging", "--execute", "--skip-ready")
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("not authorized", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(d, "marker.txt")))

    def test_staging_deploy_health_and_release_record(self):
        self.py = sys.executable
        d = self.repo({"staging": self.stage()})
        r = auto(d, "deploy", "run", "staging", "--execute", "--skip-ready")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(os.path.exists(os.path.join(d, "marker.txt")))
        self.assertIn("health ok", r.stdout)
        self.assertEqual(len(auto(d, "deploy", "releases", "staging").stdout.split()), 1)

    def test_failed_health_triggers_rollback_plan_not_silent_success(self):
        self.py = sys.executable
        d = self.repo({"staging": self.stage(health={"url": "http://127.0.0.1:%d/bad" % self.port, "retries": 1})})
        r = auto(d, "deploy", "run", "staging", "--execute", "--skip-ready")
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("rollback plan", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(d, "rolled.txt")))   # auto rollback is off by default

    def test_rollback_uses_previous_release(self):
        self.py = sys.executable
        d = self.repo({"staging": self.stage()})
        p = os.path.join(d, ".claude/helmet/state/automation")
        os.makedirs(p)
        json.dump({"staging": ["rel-1", "rel-2"]}, open(os.path.join(p, "releases.json"), "w"))
        self.assertEqual(auto(d, "deploy", "rollback", "staging").returncode, 0)
        self.assertFalse(os.path.exists(os.path.join(d, "rolled.txt")))   # dry-run
        self.assertEqual(auto(d, "deploy", "rollback", "staging", "--execute").returncode, 0)
        self.assertEqual(open(os.path.join(d, "rolled.txt")).read(), "rel-1")

    def test_production_needs_enable_flag_and_fresh_approval(self):
        self.py = sys.executable
        d = self.repo({"prod": self.stage(kind="production", health={})})
        r = auto(d, "deploy", "run", "prod", "--execute", "--skip-ready")
        self.assertEqual(r.returncode, 3)
        self.assertIn("productionEnabled=false", r.stdout)
        set_auto(d, deploy={"productionEnabled": True})
        git(d, "add", "-A"); git(d, "commit", "-qm", "enable prod")
        r = auto(d, "deploy", "run", "prod", "--execute")
        self.assertEqual(r.returncode, 3)
        self.assertIn("no fresh human approval", r.stdout)
        rid = auto(d, "approval", "request", "deploy:prod", "ship it", "--class", "production").stdout.splitlines()[0]
        # approval alone still blocked while readiness is unmet (no quality marker)
        auto(d, "approval", "decide", rid, "approved", "human ok")
        r = auto(d, "deploy", "run", "prod", "--execute", "--skip-ready")   # skip-ready is ignored for production
        self.assertEqual(r.returncode, 3, r.stdout)
        self.assertIn("readiness", r.stdout)
        self.assertFalse(os.path.exists(os.path.join(d, "marker.txt")))
        auto(d, "gate", "quality", "LOW")
        r = auto(d, "deploy", "run", "prod", "--execute")
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertTrue(os.path.exists(os.path.join(d, "marker.txt")))

    def test_production_approval_expires_and_timeout_does_not_grant(self):
        self.py = sys.executable
        d = self.repo({"prod": self.stage(kind="production", health={})}, deploy={"productionEnabled": True})
        rid = auto(d, "approval", "request", "deploy:prod", "ship", "--class", "production", env={"HELMET_TEST_NOW": "1000"}).stdout.splitlines()[0]
        r = auto(d, "approval", "resolve", rid, env={"HELMET_TEST_NOW": "9000"})
        self.assertEqual(r.returncode, 4)
        r = auto(d, "deploy", "run", "prod", "--execute", env={"HELMET_TEST_NOW": "9000"})
        self.assertEqual(r.returncode, 3)

    def test_forbidden_patterns_and_destructive_steps(self):
        self.py = sys.executable
        d = self.repo({"staging": self.stage(steps=["echo restoring prod_db"])}, deploy={"forbiddenPatterns": ["prod_db"]})
        r = auto(d, "deploy", "run", "staging", "--execute", "--skip-ready")
        self.assertEqual(r.returncode, 3)
        self.assertIn("forbidden pattern", r.stdout)
        d2 = self.repo({"staging": self.stage(steps=[{"name": "reset", "run": "echo hi", "destructive": True}])})
        r = auto(d2, "deploy", "run", "staging", "--execute", "--skip-ready")
        self.assertEqual(r.returncode, 3)
        self.assertIn("needs approval", r.stdout)

    def test_health_refuses_hosts_outside_allowlist(self):
        self.py = sys.executable
        d = self.repo({"staging": self.stage(health={"url": "http://example.invalid/health", "retries": 1})})
        r = auto(d, "deploy", "health", "staging")
        self.assertEqual(r.returncode, 1)
        self.assertIn("allowedHosts", r.stdout)
        d2 = self.repo({"staging": self.stage()})
        self.assertEqual(auto(d2, "deploy", "health", "staging").returncode, 0)

    def test_ops_smoke_envcheck_logs_resources(self):
        self.py = sys.executable
        d = make_repo({"app.log": "".join(["INFO ok\n", "ERROR db timeout id=1234\n", "ERROR db timeout id=99\n", "WARN slow\n",
                                            "GET /a took 1500ms\n", "GET /a took 1700ms\n", "GET /b took 20ms\n"])},
                      automation={"modules": {"ops": True}, "ops": {
                          "environments": {"stg": {"requiredTools": ["git"], "requiredEnv": ["HELMET_SURELY_UNSET_VAR"],
                                                   "smoke": [{"name": "health", "url": "http://127.0.0.1:%d/ok" % self.port},
                                                             {"name": "bad", "url": "http://127.0.0.1:%d/bad" % self.port},
                                                             {"name": "cmd", "command": [self.py, "-c", "pass"]}]}},
                          "logs": {"app": {"path": "app.log", "slowPattern": "(?P<path>/\\w+) took (?P<ms>\\d+)ms"}}}}, branch=None)
        self.addCleanup(shutil.rmtree, d, True)
        r = auto(d, "ops", "smoke", "stg")
        self.assertEqual(r.returncode, 1)
        self.assertIn("ok   health", r.stdout)
        self.assertIn("FAIL bad", r.stdout)
        r = auto(d, "ops", "env-check", "stg")
        self.assertIn("tool git found", r.stdout)
        self.assertIn("NOT SET", r.stdout)
        rep = json.loads(auto(d, "ops", "logs", "app", "--json").stdout)
        self.assertEqual(rep["errors"], 2)
        self.assertEqual(rep["topErrorSignatures"][0][1], 2)           # ids normalized into one signature
        self.assertEqual(rep["slowEndpoints"][0]["path"], "/a")
        out = auto(d, "ops", "resources", "--json").stdout
        self.assertIn("snapshot", out)


class ConfigAndInstaller(unittest.TestCase):
    def setUp(self):
        self.p = make_project({"composer.json": {"require": {"laravel/framework": "^12"}}, "artisan": "<?php\n"})
        self.addCleanup(shutil.rmtree, self.p, True)

    def test_validate_flags_unsafe_config(self):
        d = make_repo({}, automation={"approval": {"onTimeout": "proceed"}})
        self.addCleanup(shutil.rmtree, d, True)
        r = auto(d, "validate")
        self.assertEqual(r.returncode, 1)
        self.assertIn("never authorize", r.stdout)

    def test_install_without_flag_changes_nothing_about_automation(self):
        helmet("install", "--root", self.p, "--agents", "claude")
        cfg = json.load(open(os.path.join(self.p, ".claude/helmet.json")))
        self.assertNotIn("automation", cfg)
        s = json.load(open(os.path.join(self.p, ".claude/settings.json")))
        self.assertFalse(any("auto_hook" in h["command"] for g in s["hooks"].get("PostToolUse", []) for h in g["hooks"]))
        self.assertTrue(os.path.exists(os.path.join(self.p, ".claude/helmet/scripts/automation.py")))

    def test_install_with_automation_flag_is_opt_in_and_idempotent(self):
        r = helmet("install", "--root", self.p, "--agents", "claude", "--automation", "rules,risk")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        cfg = json.load(open(os.path.join(self.p, ".claude/helmet.json")))
        mods = cfg["automation"]["modules"]
        self.assertTrue(mods["rules"] and mods["risk"] and not mods["approval"] and not mods["deploy"])
        self.assertIn("database/migrations/**", cfg["automation"]["rules"]["immutablePaths"])    # laravel profile suggestion
        self.assertTrue(any(c["id"] == "debug-call" for c in cfg["automation"]["rules"]["checks"]))
        s = json.load(open(os.path.join(self.p, ".claude/settings.json")))
        self.assertTrue(any("auto_hook.py" in h["command"] for g in s["hooks"]["PostToolUse"] for h in g["hooks"]))
        before = open(os.path.join(self.p, ".claude/helmet.json")).read()
        helmet("install", "--root", self.p, "--agents", "claude", "--automation", "rules,risk")
        self.assertEqual(open(os.path.join(self.p, ".claude/helmet.json")).read(), before)
        self.assertEqual(helmet("validate", "--root", self.p).returncode, 0)
        self.assertEqual(helmet("doctor", "--root", self.p).returncode, 0)

    def test_upgrade_existing_install_preserves_config_and_adds_block(self):
        helmet("install", "--root", self.p, "--agents", "claude")
        cfgp = os.path.join(self.p, ".claude/helmet.json")
        cfg = json.load(open(cfgp)); cfg["custom"] = {"keep": True}; json.dump(cfg, open(cfgp, "w"))
        r = helmet("update", "--root", self.p, "--agents", "claude", "--automation")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        new = json.load(open(cfgp))
        self.assertEqual(new["custom"], {"keep": True})
        self.assertTrue(all(v is False for v in new["automation"]["modules"].values()))
        backups = [f for dp, _, fs in os.walk(os.path.join(self.p, ".claude/helmet/backups")) for f in fs]
        self.assertIn("helmet.json", backups)

    def test_cli_wrapper_and_enable_disable(self):
        helmet("install", "--root", self.p, "--agents", "claude", "--automation")
        r = helmet("automation", "--root", self.p, "enable", "risk", "deploy")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        cfg = json.load(open(os.path.join(self.p, ".claude/helmet.json")))
        self.assertTrue(cfg["automation"]["modules"]["deploy"])
        self.assertNotEqual(helmet("automation", "--root", self.p, "enable", "bogus").returncode, 0)
        helmet("automation", "--root", self.p, "disable", "deploy")
        self.assertFalse(json.load(open(os.path.join(self.p, ".claude/helmet.json")))["automation"]["modules"]["deploy"])
        self.assertIn("risk", helmet("automation", "--root", self.p, "status").stdout)

    def test_uninstall_removes_automation_hooks_keeps_config(self):
        helmet("install", "--root", self.p, "--agents", "claude", "--automation")
        helmet("uninstall", "--root", self.p)
        self.assertFalse(os.path.exists(os.path.join(self.p, ".claude/settings.json")))
        self.assertTrue(os.path.exists(os.path.join(self.p, ".claude/helmet.json")))

    def test_agents_md_block_points_to_runtime_cli(self):
        helmet("install", "--root", self.p, "--agents", "claude", "--agents-md")
        t = open(os.path.join(self.p, "AGENTS.md")).read()
        self.assertIn(".claude/helmet/scripts/automation.py", t)
        self.assertNotIn("{{", t)

    def test_scaffold_never_overwrites(self):
        helmet("install", "--root", self.p, "--agents", "claude", "--automation")
        self.assertIn("created", helmet("automation", "--root", self.p, "scaffold", "rules").stdout)
        f = os.path.join(self.p, ".claude/rules/workflow.md")
        open(f, "w").write("mine\n")
        self.assertIn("kept", helmet("automation", "--root", self.p, "scaffold", "rules").stdout)
        self.assertEqual(open(f).read(), "mine\n")
        self.assertIn("created", helmet("automation", "--root", self.p, "scaffold", "ci").stdout)


if __name__ == "__main__":
    unittest.main()
