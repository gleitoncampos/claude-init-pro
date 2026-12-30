import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from contract import validate_plan, with_plan_hash
from apply_preflight import prepare_approval
from plan import plan


class PlanPreconditionTests(unittest.TestCase):
    def sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "package.json").write_text("{}")
            return plan(root)

    def test_create_actions_record_absence_and_result_fingerprint(self):
        result = self.sample()
        validate_plan(result)
        proposals = [action for action in result["actions"] if action["action"] == "propose_create"]
        self.assertTrue(proposals)
        for action in proposals:
            with self.subTest(path=action["path"]):
                self.assertEqual(action["preconditions"], {"exists": False})
                lines = action["diff"].splitlines(keepends=True)[3:]
                content = "".join(line[1:] for line in lines)
                self.assertEqual(action["result_sha256"], hashlib.sha256(content.encode("utf-8")).hexdigest())

    def test_create_rejects_impossible_precondition(self):
        result = self.sample()
        result.pop("plan_sha256")
        result["actions"][0]["preconditions"] = {"exists": True}
        with self.assertRaisesRegex(ValueError, "preconditions"):
            with_plan_hash(result)

    def test_check_rejects_inconsistent_digest_even_after_rehash(self):
        result = self.sample()
        result.pop("plan_sha256")
        result["actions"][0]["result_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "result_sha256"):
            with_plan_hash(result)

    def test_validates_legacy_v1_dry_run(self):
        result = copy.deepcopy(self.sample())
        result.pop("plan_sha256")
        for action in result["actions"]:
            action.pop("result_sha256", None)
            action.pop("preconditions", None)
        validate_plan(with_plan_hash(result))


class PlanHookChoiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / "package.json").write_text("{}")

    def test_changing_hooks_requires_new_approval(self):
        a = plan(self.root)
        b = plan(self.root, hooks=("guard",))
        self.assertNotEqual(a["plan_sha256"], b["plan_sha256"])
        approval_a = prepare_approval(self.root, a)["approval_id"]
        with self.assertRaisesRegex(ValueError, "does not match"):
            prepare_approval(self.root, b, approval_a)

    def test_plan_without_hooks_hash_unchanged(self):
        self.assertNotIn("hooks_requested", plan(self.root))
        self.assertEqual(plan(self.root), plan(self.root, hooks=()))

    def test_unknown_hook_rejected(self):
        with self.assertRaisesRegex(ValueError, "hooks_requested"):
            plan(self.root, hooks=("network",))

    def test_hooks_are_stored_sorted_and_unique(self):
        result = plan(self.root, hooks=("guard", "format", "guard"))
        self.assertEqual(result["hooks_requested"], ["format", "guard"])
        validate_plan(result)

    def test_contract_rejects_malformed_hook_lists(self):
        payload = plan(self.root)
        del payload["plan_sha256"]
        for bad in (["guard", "format"], ["guard", "guard"], ["network"], [1], "guard", None):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "hooks_requested"):
                with_plan_hash({**payload, "hooks_requested": bad})

    def test_cli_accepts_comma_separated_hooks(self):
        def run(value):
            return subprocess.run(
                [sys.executable, str(BASE / "skills/init/scripts/plan.py"),
                 "--root", str(self.root), "--hooks", value],
                capture_output=True, text=True)

        accepted = run("guard,format")
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(accepted.stdout), plan(self.root, hooks=("format", "guard")))
        rejected = run("network")
        self.assertEqual(rejected.returncode, 2)
        self.assertIn("hooks_requested", rejected.stderr)
        self.assertNotIn("Traceback", rejected.stderr)
