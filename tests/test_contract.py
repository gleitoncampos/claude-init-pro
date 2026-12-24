import copy
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from contract import canonical_bytes, validate_inventory, validate_plan, with_plan_hash
from plan import plan


class ContractTests(unittest.TestCase):
    def setUp(self):
        self.source = BASE / "tests/fixtures/node-app"
        self.plan = plan(self.source)

    def test_portable_bytes_and_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_path = Path(tmp) / "other checkout"
            shutil.copytree(self.source, copy_path)
            self.assertEqual(canonical_bytes(self.plan), canonical_bytes(plan(copy_path)))
        validate_plan(json.loads(canonical_bytes(self.plan)))

    def test_canonical_mapping_order_and_utf8(self):
        self.assertEqual(canonical_bytes({"b": 2, "a": "é"}), '{"a":"é","b":2}'.encode())

    def test_unknown_nested_field_is_rejected(self):
        inventory = copy.deepcopy(self.plan["inventory"])
        inventory["commands"][0]["unexpected"] = True
        with self.assertRaisesRegex(ValueError, r"commands\[0\]"):
            validate_inventory(inventory)

    def test_wrong_versions_and_non_boolean_review_are_rejected(self):
        for version in (True, 2, "1"):
            with self.subTest(version=version):
                with self.assertRaisesRegex(ValueError, "schema_version"):
                    validate_inventory({**self.plan["inventory"], "schema_version": version})
        inventory = copy.deepcopy(self.plan["inventory"])
        inventory["commands"][0]["execution_review_required"] = 1
        with self.assertRaisesRegex(ValueError, "execution_review_required"):
            validate_inventory(inventory)

    def test_invalid_evidence_is_rejected(self):
        for source in ("/private/package.json", "../package.json", "package.json:", "package.json:scripts/test"):
            with self.subTest(source=source):
                inventory = copy.deepcopy(self.plan["inventory"])
                inventory["commands"][0]["evidence"] = source
                with self.assertRaisesRegex(ValueError, "evidence"):
                    validate_inventory(inventory)

    def test_modified_plan_hash_is_rejected(self):
        altered = copy.deepcopy(self.plan)
        altered["inventory"]["limitations"].append("Changed after planning.")
        with self.assertRaisesRegex(ValueError, "does not match"):
            validate_plan(altered)

    def test_unknown_action_and_missing_required_field_are_rejected(self):
        for action in ({"action": "apply", "path": "CLAUDE.md"}, {"action": "propose_create", "path": "CLAUDE.md"}):
            with self.subTest(action=action):
                payload = {key: value for key, value in self.plan.items() if key != "plan_sha256"}
                with self.assertRaisesRegex(ValueError, r"actions\[0\]"):
                    with_plan_hash({**payload, "actions": [action]})
