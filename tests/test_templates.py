import json
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from plan import plan


class TemplateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "package.json").write_text(json.dumps({
            "packageManager": "npm@10.2.0", "scripts": {"test": "TEST_SECRET_BODY"},
        }))

    def creations(self):
        return {action["path"]: action["diff"] for action in plan(self.root)["actions"]
                if action["action"] == "propose_create"}

    def test_test_directory_yields_scoped_rule_and_bounded_instructions(self):
        (self.root / "tests").mkdir()
        creation = self.creations()
        rule = creation[".claude/rules/tests.md"]
        self.assertIn('+paths:\n+  - "tests/**"\n', rule)
        self.assertIn("package.json:scripts.test", rule)
        self.assertNotIn("TEST_SECRET_BODY", str(creation))
        claude = creation["CLAUDE.md"].splitlines()
        self.assertLessEqual(len(claude) - 3, 200)
        self.assertEqual(creation, self.creations())
        self.assertFalse((self.root / ".claude").exists())

    def test_no_directory_evidence_means_no_rule(self):
        self.assertNotIn(".claude/rules/tests.md", self.creations())

    def test_existing_rules_are_preserved(self):
        (self.root / "tests").mkdir()
        rules = self.root / ".claude/rules"
        rules.mkdir(parents=True)
        rule = rules / "tests.md"
        rule.write_text("Existing rule\n")
        self.assertNotIn(".claude/rules/tests.md", self.creations())
        self.assertEqual(rule.read_text(), "Existing rule\n")

    def test_present_instructions_require_review(self):
        (self.root / "tests").mkdir()
        (self.root / "AGENTS.md").write_text("Existing instructions\n")
        self.assertEqual(self.creations(), {})


class SkillTests(unittest.TestCase):
    def test_skill_documents_approval_before_apply(self):
        text = (BASE / "skills/init/SKILL.md").read_text(encoding="utf-8")
        for expected in ("apply_preflight.py", "apply.py --root", "--recover"):
            self.assertIn(expected, text)
        approval = "Only after the user explicitly says yes to that exact `approval_id`"
        self.assertIn(approval, text)
        self.assertLess(text.index(approval), text.index("apply.py --root"))
