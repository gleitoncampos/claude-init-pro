import json
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from plan import plan


class SettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def settings_actions(self):
        return [action for action in plan(self.root)["actions"]
                if action["path"] == ".claude/settings.json"]

    def test_default_policy_does_not_authorize_declared_scripts(self):
        (self.root / "package.json").write_text(json.dumps({
            "packageManager": "npm@10.2.0",
            "scripts": {"test": "PRIVATE_SCRIPT && task"},
        }))
        [action] = self.settings_actions()
        self.assertEqual(action["action"], "propose_create")
        text = "\n".join(line[1:] for line in action["diff"].splitlines()[3:])
        settings = json.loads(text)
        self.assertEqual(set(settings), {"permissions"})
        rules = settings["permissions"]
        self.assertEqual(rules["allow"], [])
        self.assertIn("Bash(git push *)", rules["ask"])
        self.assertIn("Read(./.env)", rules["deny"])
        for rule in ("Bash(rm -fr *)", "Bash(rm -r -f *)", "Bash(rm -f -r *)",
                     "Bash(git push --force-with-lease*)", "Bash(git push * --force*)",
                     "Bash(git push * -f)", "Bash(git push * -f *)", "Bash(git push * +*)"):
            self.assertIn(rule, rules["deny"])
        self.assertNotIn("PRIVATE_SCRIPT", text)
        self.assertFalse((self.root / ".claude").exists())

    def test_existing_settings_require_review(self):
        (self.root / "package.json").write_text("{}")
        directory = self.root / ".claude"
        directory.mkdir()
        settings = directory / "settings.json"
        settings.write_text('{"token":"PRIVATE"}')
        self.assertEqual(self.settings_actions()[0]["action"], "review")
        self.assertNotIn("PRIVATE", str(plan(self.root)))
        self.assertEqual(settings.read_text(), '{"token":"PRIVATE"}')

    def test_no_evidence_keeps_settings_deferred(self):
        self.assertEqual(self.settings_actions()[0]["action"], "deferred")

    def test_blocked_plan_reports_block_reason(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')
        (self.root / "package-lock.json").touch()
        (self.root / "AGENTS.md").write_text("# Agents\n")
        [action] = self.settings_actions()
        self.assertEqual(action["action"], "deferred")
        self.assertNotIn("No unambiguous Node.js evidence", action["reason"])

    def test_ambiguous_manager_never_proposes_settings(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')
        (self.root / "yarn.lock").touch()
        self.assertEqual(self.settings_actions()[0]["action"], "deferred")

    def test_file_in_place_of_claude_dir_blocks_proposals(self):
        (self.root / "package.json").write_text("{}")
        (self.root / ".claude").touch()
        self.assertFalse(any(action["action"] == "propose_create" for action in plan(self.root)["actions"]))

    def blocked_fixture(self):
        (self.root / "AGENTS.md").write_text("# Agents\n")
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')

    def test_blocked_settings_reason_with_agents_and_npm(self):
        self.blocked_fixture()
        [action] = self.settings_actions()
        self.assertEqual(action["action"], "deferred")
        self.assertIn("manual review", action["reason"])

    def test_blocked_with_existing_settings_is_review(self):
        self.blocked_fixture()
        directory = self.root / ".claude"
        directory.mkdir()
        (directory / "settings.json").write_text("{}")
        [action] = self.settings_actions()
        self.assertEqual(action["action"], "review")
