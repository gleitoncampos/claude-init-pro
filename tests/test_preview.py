import json
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from detect import detect
from plan import plan

class PreviewTests(unittest.TestCase):
    def fixture(self, name):
        return BASE / "tests/fixtures" / name

    def test_node_commands(self):
        self.assertEqual([c["command"] for c in detect(self.fixture("node-app"))["commands"]], ["pnpm run build", "pnpm run test", "pnpm run lint"])

    def test_python_stack(self):
        self.assertIn("Python", [f["value"] for f in detect(self.fixture("python-api"))["facts"]])

    def test_determinism(self):
        target = self.fixture("node-app")
        self.assertEqual(plan(target), plan(target))
        self.assertEqual(len(plan(target)["plan_sha256"]), 64)

    def test_existing_preserved(self):
        target = self.fixture("configured")
        before = (target / "CLAUDE.md").read_bytes()
        self.assertEqual(plan(target)["actions"][0]["action"], "review")
        self.assertEqual((target / "CLAUDE.md").read_bytes(), before)

    def test_agents_conflict(self):
        result = plan(self.fixture("agents-only"))
        self.assertTrue(result["inventory"]["conflicts"])
        self.assertEqual(result["actions"][0]["action"], "review")

    def test_no_secrets_or_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            marker = "FAKE_SECRET_DO_NOT_DISCLOSE_123"
            (p / ".env").write_text(marker)
            (p / ".mcp.json").write_text(json.dumps({"token": marker}))
            (p / "package.json").write_text(json.dumps({"packageManager":"npm@1", "scripts":{"test": f"touch executed; echo {marker}"}}))
            result = json.dumps(plan(p))
            self.assertNotIn(marker, result)
            self.assertNotIn("touch executed", result)
            self.assertFalse((p / "executed").exists())
            self.assertFalse((p / "CLAUDE.md").exists())

    def test_conflicting_managers(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "package.json").write_text('{"scripts":{"test":"x"}}')
            (p / "pnpm-lock.yaml").touch()
            (p / "package-lock.json").touch()
            self.assertEqual(detect(p)["commands"], [])
            self.assertTrue(detect(p)["conflicts"])

    def test_symlink_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "outside.json").write_text('{"packageManager":"npm@1","scripts":{"test":"x"}}')
            (p / "package.json").symlink_to(p / "outside.json")
            self.assertEqual(detect(p)["commands"], [])

    def test_symlink_target_configuration(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "CLAUDE.md").symlink_to(p / "missing")
            self.assertEqual(plan(p)["actions"][0]["action"], "review")

    def test_empty_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            self.assertEqual(plan(p)["actions"][0]["action"], "skip")
            self.assertEqual(list(p.iterdir()), [])

    def test_ignore_requires_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / ".gitignore").write_text("CLAUDE.md\n")
            (p / "package.json").write_text("{}")
            self.assertEqual(plan(p)["actions"][0]["action"], "review")

if __name__ == "__main__":
    unittest.main()
