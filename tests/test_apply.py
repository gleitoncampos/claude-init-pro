import copy
import json
import os
import subprocess
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from apply import apply_creations, recover_creations
from apply_preflight import prepare_approval
from plan import plan


class ApplyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        (self.root / "tests").mkdir()
        (self.root / "package.json").write_text(json.dumps({
            "packageManager": "npm@10.2.0", "scripts": {"test": "fixture"},
        }))
        self.state = self.base / "state"
        self.state.mkdir(mode=0o700)

    def approved_plan(self):
        saved = plan(self.root)
        return saved, prepare_approval(self.root, saved)["approval_id"]

    def test_apply_approved_creations_and_replan_without_changes(self):
        saved, approval = self.approved_plan()
        result = apply_creations(self.root, self.state, saved, approval)
        self.assertEqual(set(result["created"]), {
            "CLAUDE.md", ".claude/rules/tests.md", ".claude/settings.json",
        })
        self.assertEqual(self.root.joinpath(".claude/settings.json").stat().st_mode & 0o777, 0o600)
        self.assertFalse(any(item["action"] in {"review", "propose_create", "propose_modify"}
                             for item in plan(self.root)["actions"]))
        self.assertFalse((self.state / "pending").exists())

    def test_rejects_unapproved_or_other_target(self):
        saved, approval = self.approved_plan()
        another = self.base / "another"
        shutil.copytree(self.root, another)
        with self.assertRaises(ValueError):
            apply_creations(another, self.state, saved, approval)
        with self.assertRaises(ValueError):
            apply_creations(self.root, self.state, saved, None)
        self.assertFalse((another / "CLAUDE.md").exists())
        self.assertFalse((self.root / "CLAUDE.md").exists())

    def test_existing_file_that_appears_after_replanning_is_preserved(self):
        import apply
        saved, approval = self.approved_plan()
        publish = apply._publish

        def new_file(transaction, root_fd, entry):
            (self.root / "CLAUDE.md").write_text("Manual\n")
            publish(transaction, root_fd, entry)

        with patch("apply._publish", side_effect=new_file):
            with self.assertRaises(OSError):
                apply_creations(self.root, self.state, saved, approval)
        self.assertEqual((self.root / "CLAUDE.md").read_text(), "Manual\n")
        self.assertFalse((self.state / "pending").exists())

    def interrupt_after_first_write(self):
        import apply
        saved, approval = self.approved_plan()
        publish = apply._publish

        def interrupted(transaction, root_fd, entry):
            publish(transaction, root_fd, entry)
            raise KeyboardInterrupt

        with patch("apply._publish", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                apply_creations(self.root, self.state, saved, approval)

    def test_interrupted_transaction_recovers_first_write(self):
        approved = self.approved_plan()
        self.interrupt_after_first_write()
        self.assertTrue((self.state / "pending" / "journal.json").exists())
        self.assertTrue((self.root / "CLAUDE.md").exists())
        with self.assertRaisesRegex(ValueError, "pending"):
            apply_creations(self.root, self.state, *approved)
        result = recover_creations(self.root, self.state)
        self.assertEqual(result["removed"], ["CLAUDE.md"])
        self.assertFalse((self.root / "CLAUDE.md").exists())

    def test_recovery_preserves_manual_edit(self):
        self.interrupt_after_first_write()
        written = self.root / "CLAUDE.md"
        written.write_text("Manual edit\n")
        result = recover_creations(self.root, self.state)
        self.assertEqual(result["conflicts"], ["CLAUDE.md"])
        self.assertEqual(written.read_text(), "Manual edit\n")
        self.assertTrue((self.state / "pending").exists())


    def test_recovery_clears_interruption_before_publication(self):
        import apply
        write = apply._write_new

        def interrupted(directory, name, payload):
            write(directory, name, payload)
            raise KeyboardInterrupt

        with patch("apply._write_new", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                apply_creations(self.root, self.state, *self.approved_plan())
        self.assertEqual(recover_creations(self.root, self.state), {"removed": [], "conflicts": []})
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertFalse((self.state / "pending").exists())


    def test_apply_rejects_existing_file_modifications(self):
        file = self.root / "CLAUDE.md"
        content = "<!-- init-pro:begin discovery -->\nManual\n<!-- init-pro:end -->\n"
        file.write_text(content)
        saved, approval = self.approved_plan()
        self.assertEqual(saved["actions"][0]["action"], "propose_modify")
        with self.assertRaisesRegex(ValueError, "only supports creating"):
            apply_creations(self.root, self.state, saved, approval)
        self.assertEqual(file.read_text(), content)
        self.assertFalse((self.state / "pending").exists())

    def test_state_directory_must_be_outside_target(self):
        saved, approval = self.approved_plan()
        state = self.root / "local"
        state.mkdir(mode=0o700)
        with self.assertRaisesRegex(ValueError, "outside"):
            apply_creations(self.root, state, saved, approval)
        self.assertEqual(list(state.iterdir()), [])


    def test_process_exit_leaves_recoverable_durable_journal(self):
        saved, approval = self.approved_plan()
        script = """
import json
import os
import os
import sys
import apply

publish = apply._publish
def stop_after_publish(transaction, root_fd, entry):
    publish(transaction, root_fd, entry)
    os._exit(91)
apply._publish = stop_after_publish
apply.apply_creations(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), sys.argv[4])
"""
        run = subprocess.run(
            [sys.executable, "-c", script, str(self.root), str(self.state), json.dumps(saved), approval],
            env={**os.environ, "PYTHONPATH": str(BASE / "skills/init/scripts")},
            check=False, timeout=10,
        )
        self.assertEqual(run.returncode, 91)
        self.assertTrue((self.root / "CLAUDE.md").exists())
        self.assertEqual(recover_creations(self.root, self.state)["removed"], ["CLAUDE.md"])
        self.assertFalse((self.root / "CLAUDE.md").exists())


    def test_retry_after_recovery_with_empty_rules_directory(self):
        import apply
        saved, approval = self.approved_plan()
        publish = apply._publish

        def interrupted(transaction, root_fd, entry):
            publish(transaction, root_fd, entry)
            if entry["path"] == ".claude/rules/tests.md":
                raise KeyboardInterrupt

        with patch("apply._publish", side_effect=interrupted):
            with self.assertRaises(KeyboardInterrupt):
                apply_creations(self.root, self.state, saved, approval)
        self.assertEqual(len(recover_creations(self.root, self.state)["removed"]), 2)
        self.assertEqual(len(apply_creations(self.root, self.state, *self.approved_plan())["created"]), 3)

    def test_claude_directory_symlink_is_refused(self):
        import apply
        saved, approval = self.approved_plan()
        outside = self.base / "outside"
        outside.mkdir()
        replan = apply.prepare_approval
        calls = []

        def swap_after_last_replan(root, supplied, approval=None):
            checked = replan(root, supplied, approval)
            calls.append(root)
            # An earlier swap would be caught by detection, never reaching O_NOFOLLOW.
            if len(calls) == 2:
                (self.root / ".claude").symlink_to(outside, target_is_directory=True)
            return checked

        with patch("apply.prepare_approval", side_effect=swap_after_last_replan):
            with self.assertRaises((ValueError, OSError)):
                apply_creations(self.root, self.state, saved, approval)
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertFalse((self.state / "pending").exists())

    def test_traversal_path_in_supplied_plan_is_refused(self):
        saved, approval = self.approved_plan()
        tampered = copy.deepcopy(saved)
        tampered["actions"][0]["path"] = "../escape.md"
        with self.assertRaisesRegex(ValueError, "portable relative path"):
            apply_creations(self.root, self.state, tampered, approval)
        self.assertFalse((self.base / "escape.md").exists())

    def test_concurrent_edit_during_publication_is_preserved(self):
        import apply
        saved, approval = self.approved_plan()
        publish = apply._publish
        published = []

        def edit_before_second(transaction, root_fd, entry):
            published.append(self.root / entry["path"])
            if len(published) == 2:
                published[1].parent.mkdir(parents=True, exist_ok=True)
                published[1].write_text("manual")
            publish(transaction, root_fd, entry)

        with patch("apply._publish", side_effect=edit_before_second):
            with self.assertRaises((ValueError, FileExistsError)):
                apply_creations(self.root, self.state, saved, approval)
        self.assertEqual(published[1].read_text(), "manual")
        self.assertFalse(published[0].exists())
        self.assertFalse((self.state / "pending").exists())
