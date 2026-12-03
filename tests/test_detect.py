import json
import shutil
import unittest

from helpers import helmet, make_project


def detect(files):
    p = make_project(files)
    try:
        r = helmet("detect", "--json", "--root", p)
        assert r.returncode == 0, r.stderr
        return json.loads(r.stdout)
    finally:
        shutil.rmtree(p, True)


class DetectTests(unittest.TestCase):
    def test_empty_project_invents_nothing(self):
        d = detect({"README.md": "hi"})
        self.assertEqual(d["profiles"], [])
        self.assertTrue(all(v is None for v in d["commands"].values()))

    def test_node_scripts_and_package_manager(self):
        d = detect({"package.json": {"scripts": {"test": "vitest", "lint": "eslint ."}}, "pnpm-lock.yaml": ""})
        self.assertIn("node-ts", d["profiles"])
        self.assertEqual(d["commands"]["test"], "pnpm run test")
        self.assertEqual(d["commands"]["lint"], "pnpm run lint")

    def test_nestjs(self):
        d = detect({"package.json": {"dependencies": {"@nestjs/core": "10"}}})
        self.assertIn("nestjs", d["profiles"])

    def test_python_pytest_only_when_evidenced(self):
        self.assertIsNone(detect({"pyproject.toml": "[project]\nname='x'\n"})["commands"]["test"])
        self.assertEqual(detect({"pyproject.toml": "[tool.pytest.ini_options]\n"})["commands"]["test"], "pytest")

    def test_go_java_dotnet(self):
        self.assertEqual(detect({"go.mod": "module x\n"})["commands"]["test"], "go test ./...")
        self.assertIn("java", detect({"pom.xml": "<project/>"})["profiles"])
        self.assertEqual(detect({"src/App/App.csproj": "<Project/>"})["commands"]["test"], "dotnet test")

    def test_laravel_with_sql(self):
        d = detect({"artisan": "", "composer.json": {"require": {"laravel/framework": "^12"}}, "database/migrations/a.php": "<?php"})
        self.assertIn("laravel", d["profiles"])
        self.assertIn("sql", d["profiles"])

    def test_multi_stack_monorepo(self):
        d = detect({"docker-compose.yml": "services: {}", "api/go.mod": "module x\n", "web/package.json": {"dependencies": {"react": "18"}}})
        for p in ("microservices", "go", "frontend", "node-ts"):
            self.assertIn(p, d["profiles"])

    def test_detect_is_read_only(self):
        p = make_project({"package.json": {}})
        helmet("detect", "--root", p)
        import os
        self.assertEqual(os.listdir(p), ["package.json"])


if __name__ == "__main__":
    unittest.main()
