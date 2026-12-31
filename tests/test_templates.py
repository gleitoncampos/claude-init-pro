import json
from pathlib import Path
import re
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

    def test_skill_replans_with_chosen_hooks(self):
        text = (BASE / "skills/init/SKILL.md").read_text(encoding="utf-8")
        step = text.split("## 3. Hooks", 1)[1].split("## 4.", 1)[0]
        self.assertIn('(umask 077 && python3 "${CLAUDE_PLUGIN_ROOT}"/skills/init/scripts/plan.py --root . '
                      '--hooks HOOKS > "STATE_DIR/plan.json")', step)
        self.assertIn("Do not create or register hooks by any other means.", step)
        self.assertIn("end your reply with the new plan written out in your text", step)
        self.assertIn("Do not run step 4 until the user answers.", step)
        self.assertNotIn("not implemented", text.split("## 2.", 1)[1].split("## 4.", 1)[0])
        self.assertIn("Wait for the answer before any other step.", text.split("## 2.", 1)[1].split("## 3.", 1)[0])
        preflight = text.split("## 4. Preflight", 1)[1].split("```", 1)[0]
        self.assertIn("must be the step 3 replan, with `hooks_requested` listing exactly those hooks; if it is not, do step 3 first", preflight)

    def test_dry_run_forbids_recover(self):
        text = (BASE / "skills/init/SKILL.md").read_text(encoding="utf-8")
        sections = {part.split("\n", 1)[0]: part for part in re.split(r"^## ", text, flags=re.M)[1:]}
        titles = list(sections)
        rule = sections["Dry run"]
        self.assertEqual(titles[0], "Dry run")  # read before any step can run
        self.assertIn("Never run `apply.py` in any mode, including `--recover`", rule)

        # The steps a dry run may execute hold no apply.py command.
        allowed = re.search(r"run only steps (\d) and (\d) and stop", rule).groups()
        steps = {title[0]: body for title, body in sections.items() if title[0].isdigit()}
        for number in allowed:
            for block in re.findall(r"```bash\n(.*?)```", steps[number], re.S):
                self.assertNotIn("apply.py", block)

        # An allowed step that finds a pending transaction must not hand a dry run to recovery.
        pending = next(line for line in steps["1"].split("\n") if line.startswith("If `STATE_DIR/pending`"))
        dry, normal = pending.split("Without `--dry-run`")
        self.assertRegex(dry, r"With `--dry-run`, .*without running it, and stop\.")
        self.assertNotIn("do step 7", dry)
        self.assertIn("do step 7 first", normal)
        self.assertIn("Never run this step with `--dry-run`", steps["7"].split("```bash")[0])
