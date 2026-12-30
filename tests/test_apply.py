import copy
import hashlib
import json
import os
import subprocess
from pathlib import Path
import shutil
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from apply import apply_changes, apply_creations, recover_creations, validate_written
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

    def test_plan_with_hooks_applies_with_its_own_approval(self):
        saved = plan(self.root, hooks=("guard",))
        checked = prepare_approval(self.root, saved)
        self.assertEqual(checked["hooks"], ["guard"])
        result = apply_changes(self.root, self.state, saved, checked["approval_id"])
        self.assertEqual(set(result["created"]), {
            "CLAUDE.md", ".claude/rules/tests.md", ".claude/settings.json", ".claude/hooks/guard.py",
        })
        self.assertEqual((self.root / ".claude/hooks/guard.py").stat().st_mode & 0o777, 0o700)
        self.assertIn("hooks", json.loads((self.root / ".claude/settings.json").read_text()))

    def apply_then_undo(self):
        saved, approval = self.approved_plan()
        apply_changes(self.root, self.state, saved, approval)
        shutil.rmtree(self.root / ".claude")
        (self.root / "CLAUDE.md").unlink()
        return saved, approval

    def test_consumed_approval_is_refused_without_writing(self):
        saved, approval = self.apply_then_undo()
        with self.assertRaisesRegex(ValueError, "already used"):
            apply_changes(self.root, self.state, saved, approval)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ["package.json", "tests"])
        self.assertFalse((self.state / "pending").exists())

    def test_new_preflight_gives_a_new_approval_that_applies(self):
        saved, approval = self.apply_then_undo()
        again, fresh = self.approved_plan()
        self.assertNotEqual(fresh, approval)
        self.assertEqual(len(apply_changes(self.root, self.state, again, fresh)["created"]), 3)

    def test_approval_stays_consumed_after_rollback(self):
        saved, approval = self.approved_plan()
        with patch("apply.validate_written", side_effect=ValueError("Post-apply validation failed: CLAUDE.md")):
            with self.assertRaisesRegex(ValueError, "Post-apply"):
                apply_changes(self.root, self.state, saved, approval)
        self.assertFalse((self.root / "CLAUDE.md").exists())
        with self.assertRaisesRegex(ValueError, "already used"):
            apply_changes(self.root, self.state, saved, approval)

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
        self.assertEqual(recover_creations(self.root, self.state),
                         {"removed": [], "restored": [], "conflicts": []})
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertFalse((self.state / "pending").exists())


    def manual_claude(self):
        original = b"# Projeto\n<!-- init-pro:begin discovery -->\nAntigo\n<!-- init-pro:end -->\ntexto manual\n"
        (self.root / "CLAUDE.md").write_bytes(original)
        os.chmod(self.root / "CLAUDE.md", 0o644)
        return original

    def test_apply_modify_claude_md_with_backup(self):
        apply_changes(self.root, self.state, *self.approved_plan())
        claude = self.root / "CLAUDE.md"
        claude.write_bytes(claude.read_bytes() + b"\ntexto manual\n")
        os.chmod(claude, 0o644)
        original = claude.read_bytes()
        package = json.loads((self.root / "package.json").read_text())
        package["scripts"]["lint"] = "fixture"
        (self.root / "package.json").write_text(json.dumps(package))
        saved, approval = self.approved_plan()
        result = apply_changes(self.root, self.state, saved, approval)
        self.assertEqual(result["created"], [])
        self.assertEqual(result["modified"], ["CLAUDE.md"])
        backup = self.state / "backups" / result["backup"] / "CLAUDE.md"
        self.assertEqual(backup.read_bytes(), original)
        self.assertEqual(stat.S_IMODE(backup.stat().st_mode), 0o600)
        self.assertIn("npm run lint", claude.read_text())
        self.assertIn("texto manual", claude.read_text())
        self.assertFalse((self.state / "pending").exists())
        self.assertFalse(any(a["action"] in {"propose_create", "propose_modify"}
                             for a in plan(self.root)["actions"]))

    def test_modify_preserves_crlf_and_backup_bytes(self):
        original = b"node_modules/\r\ndist"
        (self.root / ".gitignore").write_bytes(original)
        saved, approval = self.approved_plan()
        [action] = [a for a in saved["actions"] if a["path"] == ".gitignore"]
        self.assertEqual(action["action"], "propose_modify")
        result = apply_changes(self.root, self.state, saved, approval)
        self.assertEqual(result["modified"], [".gitignore"])
        written = (self.root / ".gitignore").read_bytes()
        self.assertEqual(hashlib.sha256(written).hexdigest(), action["result_sha256"])
        self.assertTrue(written.startswith(b"node_modules/\r\ndist\r\n/"))
        backup = self.state / "backups" / result["backup"] / ".gitignore"
        self.assertEqual(backup.read_bytes(), original)

    def test_edit_before_takeout_is_preserved(self):
        import apply
        self.manual_claude()
        saved, approval = self.approved_plan()
        take_out = apply._take_out

        def edit_first(transaction, root_fd, entry):
            (self.root / "CLAUDE.md").write_bytes(b"editado")
            take_out(transaction, root_fd, entry)

        with patch("apply._take_out", side_effect=edit_first):
            with self.assertRaisesRegex(ValueError, "Target changed before publication: CLAUDE.md"):
                apply_changes(self.root, self.state, saved, approval)
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), b"editado")
        self.assertFalse((self.root / ".claude").exists())
        self.assertFalse((self.state / "pending").exists())

    def test_file_recreated_after_takeout_is_preserved(self):
        import apply
        original = self.manual_claude()
        saved, approval = self.approved_plan()
        take_out = apply._take_out

        def recreate_after(transaction, root_fd, entry):
            take_out(transaction, root_fd, entry)
            (self.root / "CLAUDE.md").write_bytes(b"novo")

        with patch("apply._take_out", side_effect=recreate_after):
            with self.assertRaisesRegex(ValueError, r"CLAUDE\.md \(original kept in backups/[0-9a-f]{32}/CLAUDE\.md\)"):
                apply_changes(self.root, self.state, saved, approval)
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), b"novo")
        retained = next((self.state / "backups").glob("*/CLAUDE.md"))
        self.assertEqual(retained.read_bytes(), original)
        self.assertFalse((self.root / ".claude").exists())
        location = f"backups/{retained.parent.name}/CLAUDE.md"
        # Recovery keeps reporting the retained original instead of claiming a clean state.
        for _ in range(2):
            [conflict] = recover_creations(self.root, self.state)["conflicts"]
            self.assertIn(location, conflict)
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), b"novo")
        self.assertTrue((self.state / "pending").exists())
        # Once the user takes the original out of the backups, recovery can finish.
        retained.rename(self.base / "CLAUDE.md.original")
        self.assertEqual(recover_creations(self.root, self.state)["conflicts"], [])
        self.assertFalse((self.state / "pending").exists())

    def assert_recover_reports(self, location, times=2):
        for _ in range(times):
            [conflict] = recover_creations(self.root, self.state)["conflicts"]
            self.assertIn(location, conflict)
        self.assertTrue((self.state / "pending").exists())

    def test_atomic_save_before_takeout_keeps_reporting_retained_file(self):
        import apply
        self.manual_claude()
        saved, approval = self.approved_plan()
        take_out = apply._take_out
        claude = self.root / "CLAUDE.md"

        def atomic_saves(transaction, root_fd, entry):
            (self.root / "save.tmp").write_bytes(b"save1")
            os.replace(self.root / "save.tmp", claude)
            take_out(transaction, root_fd, entry)
            claude.write_bytes(b"save2")

        with patch("apply._take_out", side_effect=atomic_saves):
            with self.assertRaisesRegex(ValueError, r"original kept in backups/[0-9a-f]{32}/CLAUDE\.md"):
                apply_changes(self.root, self.state, saved, approval)
        self.assertEqual(claude.read_bytes(), b"save2")
        [retained] = (self.state / "backups").glob("*/CLAUDE.md")
        self.assertEqual(retained.read_bytes(), b"save1")
        self.assert_recover_reports(f"backups/{retained.parent.name}/CLAUDE.md")
        retained.rename(self.base / "CLAUDE.md.save1")
        self.assertEqual(recover_creations(self.root, self.state)["conflicts"], [])
        self.assertFalse((self.state / "pending").exists())

    def test_kill_after_atomic_save_takeout_keeps_reporting_retained_file(self):
        self.manual_claude()
        saved, approval = self.approved_plan()
        script = """
import json
import os
import sys
import apply

take_out = apply._take_out
def atomic_save_then_die(transaction, root_fd, entry):
    with open(sys.argv[1] + "/save.tmp", "wb") as stream:
        stream.write(b"save1")
    os.replace(sys.argv[1] + "/save.tmp", sys.argv[1] + "/CLAUDE.md")
    take_out(transaction, root_fd, entry)
    os._exit(9)
apply._take_out = atomic_save_then_die
apply.apply_changes(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), sys.argv[4])
"""
        run = subprocess.run(
            [sys.executable, "-c", script, str(self.root), str(self.state), json.dumps(saved), approval],
            env={**os.environ, "PYTHONPATH": str(BASE / "skills/init/scripts")},
            check=False, timeout=10,
        )
        self.assertEqual(run.returncode, 9)
        self.assertFalse((self.root / "CLAUDE.md").exists())
        (self.root / "CLAUDE.md").write_bytes(b"save2")
        self.assert_recover_reports("backups/", times=1)
        [retained] = (self.state / "backups").glob("*/CLAUDE.md")
        self.assertEqual(retained.read_bytes(), b"save1")
        self.assert_recover_reports(f"backups/{retained.parent.name}/CLAUDE.md")
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), b"save2")

    def test_cli_reports_retained_backup_location(self):
        original = self.manual_claude()
        saved, approval = self.approved_plan()
        plan_file = self.base / "plan.json"
        plan_file.write_text(json.dumps(saved))
        script = """
import sys
import apply

take_out = apply._take_out
def recreate_after(transaction, root_fd, entry):
    take_out(transaction, root_fd, entry)
    with open(sys.argv[2] + "/CLAUDE.md", "wb") as stream:
        stream.write(b"novo")
apply._take_out = recreate_after
sys.argv = sys.argv[1:]
raise SystemExit(apply.main())
"""
        run = subprocess.run(
            [sys.executable, "-c", script, "apply.py", "--root", str(self.root),
             "--state-dir", str(self.state), "--plan-file", str(plan_file), "--approval", approval],
            env={**os.environ, "PYTHONPATH": str(BASE / "skills/init/scripts")},
            check=False, timeout=10, capture_output=True, text=True,
        )
        self.assertEqual(run.returncode, 2)
        retained = next((self.state / "backups").glob("*/CLAUDE.md"))
        self.assertEqual(retained.read_bytes(), original)
        self.assertIn(f"backups/{retained.parent.name}/CLAUDE.md", run.stderr)

    def test_rollback_restores_modified_file_after_later_failure(self):
        import apply
        original = self.manual_claude()
        saved, approval = self.approved_plan()
        publish = apply._publish

        def fail_on_create(transaction, root_fd, entry):
            if entry["kind"] == "create":
                raise OSError("simulated failure")
            publish(transaction, root_fd, entry)
            self.assertNotEqual((self.root / "CLAUDE.md").read_bytes(), original)

        with patch("apply._publish", side_effect=fail_on_create):
            with self.assertRaisesRegex(OSError, "simulated"):
                apply_changes(self.root, self.state, saved, approval)
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), original)
        self.assertEqual(stat.S_IMODE((self.root / "CLAUDE.md").stat().st_mode), 0o644)
        self.assertFalse((self.root / ".claude").exists())
        self.assertFalse((self.state / "pending").exists())

    def test_recover_after_kill_between_modify_and_create(self):
        original = self.manual_claude()
        saved, approval = self.approved_plan()
        script = """
import json
import os
import sys
import apply

publish = apply._publish
def stop_after_publish(transaction, root_fd, entry):
    publish(transaction, root_fd, entry)
    os._exit(9)
apply._publish = stop_after_publish
apply.apply_changes(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), sys.argv[4])
"""
        run = subprocess.run(
            [sys.executable, "-c", script, str(self.root), str(self.state), json.dumps(saved), approval],
            env={**os.environ, "PYTHONPATH": str(BASE / "skills/init/scripts")},
            check=False, timeout=10,
        )
        self.assertEqual(run.returncode, 9)
        self.assertNotEqual((self.root / "CLAUDE.md").read_bytes(), original)
        result = recover_creations(self.root, self.state)
        self.assertEqual(result["conflicts"], [])
        self.assertEqual(result["restored"], ["CLAUDE.md"])
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), original)
        self.assertFalse((self.state / "pending").exists())

    def test_kill_after_retire_keeps_results_and_original(self):
        original = self.manual_claude()
        saved, approval = self.approved_plan()
        [action] = [a for a in saved["actions"] if a["path"] == "CLAUDE.md"]
        script = """
import json
import os
import sys
import apply

def stop_before_backup_move(*args):
    os._exit(9)
apply._keep_backups = stop_before_backup_move
apply.apply_changes(sys.argv[1], sys.argv[2], json.loads(sys.argv[3]), sys.argv[4])
"""
        run = subprocess.run(
            [sys.executable, "-c", script, str(self.root), str(self.state), json.dumps(saved), approval],
            env={**os.environ, "PYTHONPATH": str(BASE / "skills/init/scripts")},
            check=False, timeout=10,
        )
        self.assertEqual(run.returncode, 9)
        applied = {path: (self.root / path).read_bytes()
                   for path in ("CLAUDE.md", ".claude/settings.json", ".claude/rules/tests.md")}
        self.assertEqual(hashlib.sha256(applied["CLAUDE.md"]).hexdigest(), action["result_sha256"])
        self.assertEqual(recover_creations(self.root, self.state)["conflicts"], [])
        self.assertEqual({path: (self.root / path).read_bytes() for path in applied}, applied)
        self.assertTrue(any(file.read_bytes() == original
                            for file in self.state.rglob("*") if file.is_file()))

    def rollback_race(self, second_save=None):
        """Fail validation; an editor saves CLAUDE.md right after rollback checks it (and again after take-out)."""
        import apply
        saved, approval = self.approved_plan()
        matches, read = apply._file_matches, apply._read_regular
        claude = self.root / "CLAUDE.md"
        armed = []

        def save(data):
            (self.root / "save.tmp").write_bytes(data)
            os.replace(self.root / "save.tmp", claude)

        def check_then_save(directory, filename, entry):
            result = matches(directory, filename, entry)
            if armed == ["rollback"] and entry["path"] == "CLAUDE.md":
                armed.append("saved")
                save(b"save1")
            return result

        def save_again(directory, name, **kwargs):
            if second_save and name.startswith("rollback-") and armed == ["rollback", "saved"]:
                armed.append("saved again")
                save(second_save)
            return read(directory, name, **kwargs)

        def fail(root_fd, paths):
            armed.append("rollback")
            raise ValueError("Post-apply validation failed: CLAUDE.md")

        with patch("apply._file_matches", side_effect=check_then_save), \
                patch("apply._read_regular", side_effect=save_again), \
                patch("apply.validate_written", side_effect=fail):
            with self.assertRaises(ValueError) as caught:
                apply_changes(self.root, self.state, saved, approval)
        self.assertIn("saved", armed)
        return str(caught.exception)

    def test_rollback_of_creation_keeps_concurrent_save(self):
        message = self.rollback_race()
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), b"save1")
        self.assertIn("rollback left conflicts: CLAUDE.md", message)
        self.assertFalse((self.root / ".claude/settings.json").exists())

    def test_rollback_of_modification_keeps_concurrent_save(self):
        original = self.manual_claude()
        message = self.rollback_race()
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), b"save1")
        [retained] = (self.state / "backups").glob("*/CLAUDE.md")
        self.assertEqual(retained.read_bytes(), original)
        location = f"backups/{retained.parent.name}/CLAUDE.md"
        self.assertIn(location, message)
        self.assert_recover_reports(location)

    def test_rollback_keeps_save_displaced_by_second_save(self):
        message = self.rollback_race(second_save=b"save2")
        self.assertEqual((self.root / "CLAUDE.md").read_bytes(), b"save2")
        [kept] = (self.state / "pending").glob("rollback-*")
        self.assertEqual(kept.read_bytes(), b"save1")
        location = f"pending/{kept.name}"
        self.assertIn(location, message)
        for _ in range(2):
            self.assertTrue(any(location in item for item in recover_creations(self.root, self.state)["conflicts"]))
        self.assertEqual(kept.read_bytes(), b"save1")

    def test_backup_mode_failure_after_commit_still_reports_backup(self):
        original = self.manual_claude()
        saved, approval = self.approved_plan()
        with patch("apply.os.fchmod", side_effect=PermissionError(1, "Operation not permitted")):
            result = apply_changes(self.root, self.state, saved, approval)
        self.assertEqual(result["modified"], ["CLAUDE.md"])
        backup = self.state / "backups" / result["backup"] / "CLAUDE.md"
        self.assertEqual(backup.read_bytes(), original)
        self.assertTrue(any("CLAUDE.md" in warning and "0600" in warning for warning in result["warnings"]))
        self.assertEqual(recover_creations(self.root, self.state)["conflicts"], [])

    def test_failure_moving_backups_after_commit_reports_location(self):
        original = self.manual_claude()
        saved, approval = self.approved_plan()
        with patch("apply._keep_backups", side_effect=OSError("simulated")):
            result = apply_changes(self.root, self.state, saved, approval)
        [action] = [a for a in saved["actions"] if a["path"] == "CLAUDE.md"]
        [finished] = self.state.glob("finished-*")
        [backup] = finished.glob("backup-*")
        self.assertEqual(backup.read_bytes(), original)
        self.assertTrue(any(finished.name in warning for warning in result["warnings"]))
        self.assertEqual(hashlib.sha256((self.root / "CLAUDE.md").read_bytes()).hexdigest(), action["result_sha256"])

    def test_fsync_failure_right_after_commit_reports_location(self):
        original = self.manual_claude()
        saved, approval = self.approved_plan()
        rename, fsync = os.rename, os.fsync
        committed = []

        def mark_commit(src, dst, **kwargs):
            rename(src, dst, **kwargs)
            if src == "pending" and str(dst).startswith("finished-"):
                committed.append(dst)

        def fail_after_commit(fd):
            if len(committed) == 1:
                committed.append("failed")
                raise OSError(5, "Input/output error")
            fsync(fd)

        with patch("apply.os.rename", side_effect=mark_commit), \
                patch("apply.os.fsync", side_effect=fail_after_commit):
            result = apply_changes(self.root, self.state, saved, approval)
        self.assertEqual(committed[1], "failed")
        [finished] = self.state.glob("finished-*")
        [backup] = finished.glob("backup-*")
        self.assertEqual(backup.read_bytes(), original)
        self.assertTrue(any(finished.name in warning for warning in result["warnings"]))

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

    def test_report_lists_validated_paths_and_checklist(self):
        result = apply_changes(self.root, self.state, *self.approved_plan())
        self.assertIn(".claude/rules/tests.md", result["validated"])
        self.assertEqual(set(result["validated"]), set(result["created"]) | set(result["modified"]))
        self.assertEqual(result["checklist"], ["/context", "/permissions", "/hooks", "/mcp", "claude doctor"])
        self.assertEqual(result["warnings"], [])

    def test_invalid_written_rule_triggers_rollback(self):
        failure = ValueError("Post-apply validation failed: .claude/rules/tests.md")
        with patch("apply.validate_written", side_effect=failure):
            with self.assertRaisesRegex(ValueError, "Post-apply validation failed"):
                apply_changes(self.root, self.state, *self.approved_plan())
        self.assertFalse((self.root / "CLAUDE.md").exists())
        self.assertFalse((self.root / ".claude/rules/tests.md").exists())
        self.assertFalse((self.state / "pending").exists())

    def test_git_tree_check_scope_is_declared(self):
        msg = "Git working tree is checked only for tracked destinations, against the index (missing file, size or mtime); a changed one requires review. Staged-only changes, untracked files, other paths and edits that keep size and mtime are not detected; review git status before approving."
        root = self.base / "node-app"
        shutil.copytree(BASE / "tests/fixtures/node-app", root)
        self.assertNotIn(msg, plan(root)["inventory"]["limitations"])
        (root / ".git").mkdir()
        saved = plan(root)
        self.assertIn(msg, saved["inventory"]["limitations"])
        approval = prepare_approval(root, saved)["approval_id"]
        self.assertEqual(apply_changes(root, self.state, saved, approval)["warnings"], [msg])

    def validate(self, path, content):
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        validate_written(fd, [path])

    def test_validate_written_rejects_rule_without_paths(self):
        self.validate(".claude/rules/tests.md", '---\npaths:\n  - "tests/**"\n---\n# Rule\n')
        for content in ("---\n---\n# Rule\n", "---\npaths:\n---\n# Rule\n",
                        '# Rule\npaths:\n  - "tests/**"\n', '---\npaths:\n  - "tests/**"\n---'):
            with self.subTest(content=content):
                with self.assertRaisesRegex(ValueError, "Post-apply validation failed: .claude/rules/tests.md"):
                    self.validate(".claude/rules/tests.md", content)

    def test_validate_written_rejects_invalid_settings_and_long_claude_md(self):
        self.validate(".claude/settings.json", "{}")
        self.validate("CLAUDE.md", "line\n" * 200)
        for path, content in ((".claude/settings.json", "[]"), (".claude/settings.json", '{"a": 1, "a": 2}'),
                              ("CLAUDE.md", "line\n" * 201)):
            with self.subTest(path=path, content=content[:20]):
                with self.assertRaisesRegex(ValueError, f"Post-apply validation failed: {path}"):
                    self.validate(path, content)

    def test_validate_written_does_not_follow_symlinks(self):
        (self.root / "real.json").write_text("{}")
        (self.root / ".claude").mkdir()
        (self.root / ".claude/settings.json").symlink_to(self.root / "real.json")
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        with self.assertRaisesRegex(ValueError, "Post-apply validation failed: .claude/settings.json"):
            validate_written(fd, [".claude/settings.json"])
