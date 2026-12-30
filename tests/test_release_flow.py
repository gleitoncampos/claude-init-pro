"""End-to-end plan -> approval -> apply -> plan on copies of the fixtures."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
SCRIPTS = BASE / "skills/init/scripts"
sys.path.insert(0, str(SCRIPTS))
from apply import apply_changes
from apply_preflight import prepare_approval
from detect import GIT_TREE_WARNING
from plan import plan

PROPOSALS = ("propose_create", "propose_modify")
SECRET = b"SECRET_TRAP_VALUE_9f2c"


def tree(root):
    """Map each path under root to its mode and bytes, without following symlinks."""
    result = {}
    for directory, names, files in os.walk(root):
        for name in names + files:
            path = Path(directory, name)
            info = path.lstat()
            data = path.read_bytes() if stat.S_ISREG(info.st_mode) else None
            result[str(path.relative_to(root))] = (info.st_mode, data)
    return result


class ReleaseFlowTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.state = self.base / "state"
        self.state.mkdir(mode=0o700)

    def fixture(self, name):
        root = self.base / name
        shutil.copytree(BASE / "tests/fixtures" / name, root, symlinks=True)
        return root

    def apply(self, root, hooks=()):
        saved = plan(root, hooks=hooks)
        approval = prepare_approval(root, saved)["approval_id"]
        return apply_changes(root, self.state, saved, approval)

    def assert_settled(self, root):
        again = plan(root)
        self.assertEqual([a["path"] for a in again["actions"] if a["action"] in PROPOSALS], [])
        self.assertEqual(again["inventory"]["conflicts"], [])

    def test_node_and_python_reach_a_fixed_point(self):
        for name in ("node-app", "python-uv"):
            with self.subTest(fixture=name):
                root = self.fixture(name)
                self.assertTrue(self.apply(root)["created"])
                self.assert_settled(root)

    def test_first_node_apply_writes_exactly_the_planned_artifacts(self):
        root = self.fixture("node-app")
        before = tree(root)
        saved = plan(root)
        expected = {a["path"]: a["result_sha256"] for a in saved["actions"]
                    if a["action"] == "propose_create"}
        self.assertEqual(set(expected), {"CLAUDE.md", ".claude/settings.json"})
        approval = prepare_approval(root, saved)["approval_id"]
        result = apply_changes(root, self.state, saved, approval)
        self.assertEqual(sorted(result["created"]), sorted(expected))
        self.assertEqual(result["modified"], [])
        for path, digest in expected.items():
            self.assertEqual(hashlib.sha256((root / path).read_bytes()).hexdigest(), digest, path)
        after = tree(root)
        self.assertEqual(set(after) - set(before), set(expected) | {".claude"})
        self.assertEqual({path: after[path] for path in before}, before)
        self.assert_settled(root)

    def test_manual_configuration_is_refused_without_writing(self):
        root = self.fixture("configured")
        before = tree(root)
        with self.assertRaisesRegex(ValueError, "Plan requires manual review before approval"):
            prepare_approval(root, plan(root))
        self.assertEqual(tree(root), before)

    def test_managed_configuration_is_updated_and_keeps_manual_text(self):
        root = self.fixture("node-app")
        self.apply(root)
        manual = "\nManual paragraph kept by the user.\n"
        with (root / "CLAUDE.md").open("a") as stream:
            stream.write(manual)
        package = json.loads((root / "package.json").read_text())
        # node-app already declares lint; typecheck is the next known script it lacks.
        package["scripts"]["typecheck"] = "tsc --noEmit"
        (root / "package.json").write_text(json.dumps(package))
        replan = plan(root)
        modified = [a for a in replan["actions"] if a["action"] == "propose_modify"]
        self.assertEqual([a["path"] for a in modified], ["CLAUDE.md"])
        self.assertEqual(self.apply(root)["modified"], ["CLAUDE.md"])
        self.assert_settled(root)
        text = (root / "CLAUDE.md").read_text()
        self.assertTrue(text.endswith(manual))
        self.assertIn("pnpm run typecheck", text)

    def test_formatter_project_with_both_hooks(self):
        root = self.fixture("node-formatter")
        result = self.apply(root, hooks=("guard", "format"))
        for script in (".claude/hooks/guard.py", ".claude/hooks/format.py"):
            self.assertIn(script, result["created"])
            self.assertEqual((root / script).stat().st_mode & 0o777, 0o700)
        hooks = json.loads((root / ".claude/settings.json").read_text())["hooks"]
        self.assertEqual(set(hooks), {"PreToolUse", "PostToolUse"})

    def test_formatter_project_without_hooks(self):
        root = self.fixture("node-formatter")
        self.apply(root)
        self.assertFalse((root / ".claude/hooks").exists())
        self.assertNotIn("hooks", json.loads((root / ".claude/settings.json").read_text()))

    def test_formatter_project_with_format_hook_refused(self):
        root = self.fixture("node-formatter")
        result = self.apply(root, hooks=("guard",))
        self.assertIn(".claude/hooks/guard.py", result["created"])
        self.assertFalse((root / ".claude/hooks/format.py").exists())
        hooks = json.loads((root / ".claude/settings.json").read_text())["hooks"]
        self.assertEqual(set(hooks), {"PreToolUse"})
        self.assertNotIn("format.py", json.dumps(hooks))

    def run_script(self, name, *args):
        completed = subprocess.run([sys.executable, str(SCRIPTS / name), *args],
                                   capture_output=True, check=True)
        return completed.stdout, completed.stderr

    def test_secret_value_never_leaves_its_file(self):
        root = self.fixture("secret-trap")
        plan_file = self.base / "plan.json"
        outputs = []
        stdout, stderr = self.run_script("plan.py", "--root", str(root), "--dry-run",
                                         "--hooks", "guard,format")
        outputs += [stdout, stderr]
        plan_file.write_bytes(stdout)
        stdout, stderr = self.run_script("apply_preflight.py", "--root", str(root),
                                         "--plan-file", str(plan_file))
        outputs += [stdout, stderr]
        approval = json.loads(stdout)["approval_id"]
        stdout, stderr = self.run_script("apply.py", "--root", str(root), "--state-dir", str(self.state),
                                         "--plan-file", str(plan_file), "--approval", approval)
        outputs += [stdout, stderr]
        created = json.loads(stdout)["created"]
        self.assertIn("CLAUDE.md", created)
        for output in outputs:
            self.assertNotIn(SECRET, output)
        for path in created:
            self.assertNotIn(SECRET, (root / path).read_bytes())
        for path, (_, data) in tree(self.state).items():
            self.assertNotIn(SECRET, data or b"", path)

    def test_git_target_reports_unchecked_working_tree(self):
        root = self.fixture("node-app")
        subprocess.run(["git", "init", "-q", "--template=", str(root)], check=True)
        self.assertIn(GIT_TREE_WARNING, plan(root)["inventory"]["limitations"])
        self.assertIn(GIT_TREE_WARNING, self.apply(root)["warnings"])


if __name__ == "__main__":
    unittest.main()
