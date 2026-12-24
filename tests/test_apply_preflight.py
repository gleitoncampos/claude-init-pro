from pathlib import Path
import shutil
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from apply_preflight import prepare_approval
from plan import plan


class ApplyPreflightTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "project"
        self.root.mkdir()
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')

    def test_approval_is_bound_to_target_even_for_identical_plans(self):
        other = self.root.parent / "copy"
        shutil.copytree(self.root, other)
        supplied = plan(self.root)
        self.assertEqual(supplied["plan_sha256"], plan(other)["plan_sha256"])
        original = prepare_approval(self.root, supplied)
        self.assertFalse(original["approved"])
        self.assertTrue(prepare_approval(self.root, supplied, original["approval_id"])["approved"])
        with self.assertRaisesRegex(ValueError, "does not match"):
            prepare_approval(other, supplied, original["approval_id"])
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertFalse((other / "CLAUDE.md").exists())

    def test_approval_token_carries_a_nonce_bound_to_the_plan(self):
        supplied = plan(self.root)
        token = prepare_approval(self.root, supplied)["approval_id"]
        self.assertNotEqual(token, prepare_approval(self.root, supplied)["approval_id"])
        nonce, digest = token.split(".")
        tampered = ("0" if nonce[0] != "0" else "1") + nonce[1:]
        for bad in (f"{tampered}.{digest}", digest, f"{nonce}.{digest}.x", f"{nonce}."):
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "does not match"):
                prepare_approval(self.root, supplied, bad)
        self.assertEqual(prepare_approval(self.root, supplied, token)["approval_id"], token)

    def test_preflight_reports_write_available(self):
        self.assertIs(prepare_approval(self.root, plan(self.root))["write_available"], True)

    def test_stale_plan_fails_after_destination_appears(self):
        supplied = plan(self.root)
        before = prepare_approval(self.root, supplied)
        (self.root / "CLAUDE.md").write_text("Manual instructions\n")
        with self.assertRaisesRegex(ValueError, "changed"):
            prepare_approval(self.root, supplied, before["approval_id"])

    def test_manual_review_blocks_approval(self):
        (self.root / "AGENTS.md").write_text("Manual instructions\n")
        with self.assertRaisesRegex(ValueError, "manual review"):
            prepare_approval(self.root, plan(self.root))

    def test_symlink_root_is_rejected(self):
        alias = self.root.parent / "alias"
        alias.symlink_to(self.root, target_is_directory=True)
        with self.assertRaisesRegex(ValueError, "target directory"):
            prepare_approval(alias, plan(self.root))

    def test_non_ascii_approval_is_rejected_without_a_type_error(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            prepare_approval(self.root, plan(self.root), "inválida")
