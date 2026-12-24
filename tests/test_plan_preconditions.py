import copy
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from contract import validate_plan, with_plan_hash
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
