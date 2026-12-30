import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from apply import apply_changes
from apply_preflight import prepare_approval
from plan import plan

FORMAT = BASE / "skills/init/templates/hooks/format.py"
FAILED = b"init-pro format: prettier failed; the edit was kept as written\n"
# Fake prettier: logs its argv, then normalizes trailing whitespace, fails or hangs on request.
FAKE = """#!{python}
import json, sys, time
mode = {mode!r}
with open({log!r}, "a", encoding="utf-8") as log:
    log.write("formatted:" + json.dumps(sys.argv[1:]) + "\\n")
if mode == "fail":
    sys.exit(3)
if mode == "hang":
    time.sleep(25)
path = sys.argv[-1]
with open(path, encoding="utf-8") as handle:
    text = handle.read()
with open(path, "w", encoding="utf-8") as handle:
    handle.write("\\n".join(line.rstrip() for line in text.splitlines()) + "\\n")
"""


class FormatScriptTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.project = self.base / "project"
        self.project.mkdir()
        self.log = self.base / "formatter.log"

    def fake(self, mode="ok"):
        binary = self.project / "node_modules/.bin/prettier"
        binary.parent.mkdir(parents=True, exist_ok=True)
        binary.write_text(FAKE.format(python=sys.executable, mode=mode, log=str(self.log)))
        binary.chmod(0o700)

    def run_hook(self, path, formatter="prettier"):
        payload = json.dumps({"tool_name": "Write", "tool_input": {"file_path": str(path)}}).encode()
        env = {**os.environ, "CLAUDE_PROJECT_DIR": str(self.project)}
        return subprocess.run([sys.executable, FORMAT, formatter], input=payload, capture_output=True,
                              env=env, cwd=self.base, timeout=30)

    def logged(self):
        if not self.log.exists():
            return []
        return [json.loads(line[len("formatted:"):]) for line in self.log.read_text().splitlines()]

    def test_format_hook_handles_hostile_paths(self):
        self.fake()
        for name in ("a b.ts", "it's.ts", "$(touch pwned).ts", "new\nline.ts"):
            with self.subTest(name=name):
                target = self.project / name
                target.write_text("const a = 1;  \n")
                result = self.run_hook(target)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(self.logged()[-1], ["--write", str(target)])
                self.assertFalse((self.project / "pwned").exists())
                self.assertFalse((self.base / "pwned").exists())
        outside = self.base / "outside.ts"
        outside.write_text("x  \n")
        (self.project / "link.ts").symlink_to(outside)
        before = self.logged()
        for path in (self.project / "link.ts", outside, self.project / "missing.ts"):
            with self.subTest(path=path):
                result = self.run_hook(path)
                self.assertEqual((result.returncode, result.stderr), (0, b""))
                self.assertEqual(self.logged(), before)
        self.assertEqual(outside.read_text(), "x  \n")

    def test_format_hook_skips_other_extensions(self):
        self.fake()
        for name in ("main.py", "notes.txt", "Makefile"):
            (self.project / name).write_text("x  \n")
            self.assertEqual(self.run_hook(self.project / name).returncode, 0)
        self.assertEqual(self.logged(), [])

    def test_format_hook_is_idempotent(self):
        self.fake()
        target = self.project / "src.ts"
        target.write_text("let a = 1;   \nlet b = 2;\t\n")
        self.assertEqual(self.run_hook(target).returncode, 0)
        first = target.read_bytes()
        self.assertEqual(first, b"let a = 1;\nlet b = 2;\n")
        self.assertEqual(self.run_hook(target).returncode, 0)
        self.assertEqual(target.read_bytes(), first)

    def test_formatter_failure_reports_without_undo(self):
        self.fake("fail")
        target = self.project / "src.ts"
        target.write_text("let a = 1;   \n")
        result = self.run_hook(target)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, FAILED)
        self.assertEqual(target.read_text(), "let a = 1;   \n")

    def test_missing_formatter_is_reported_and_allowed(self):
        target = self.project / "src.ts"
        target.write_text("x\n")
        result = self.run_hook(target)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(len(result.stderr.decode().splitlines()), 1)
        self.assertTrue(result.stderr.startswith(b"init-pro format:"))

    def test_format_hook_timeout(self):
        self.fake("hang")
        target = self.project / "src.ts"
        target.write_text("x\n")
        start = time.monotonic()
        result = self.run_hook(target)
        self.assertLess(time.monotonic() - start, 22)
        self.assertEqual(result.returncode, 1)
        self.assertEqual(result.stderr, FAILED)

    def test_format_hook_is_offline_and_never_blocks(self):
        source = FORMAT.read_text(encoding="utf-8")
        for word in ("socket", "urllib", "http", "shell=True", "sys.exit(2)", "return 2"):
            self.assertNotIn(word, source)
        self.assertTrue(source.endswith("\n"))


class FormatPlanTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.state = self.base / "state"
        self.state.mkdir(mode=0o700)

    def node(self, **dev):
        manifest = {"packageManager": "npm@10.2.0", "devDependencies": dev}
        (self.root / "package.json").write_text(json.dumps(manifest))

    def action(self, result, path):
        return next(action for action in result["actions"] if action["path"] == path)

    def created_json(self, action):
        self.assertEqual(action["action"], "propose_create")
        return json.loads("".join(line[1:] for line in action["diff"].splitlines(keepends=True)[3:]))

    def test_prettier_registers_post_tool_use(self):
        self.node(prettier="^3.0.0")
        result = plan(self.root, hooks=("format",))
        settings = self.created_json(self.action(result, ".claude/settings.json"))
        self.assertEqual(settings["hooks"], {"PostToolUse": [{
            "matcher": "Edit|Write|MultiEdit",
            "hooks": [{"type": "command",
                       "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/format.py prettier",
                       "timeout": 30}],
        }]})
        script = self.action(result, ".claude/hooks/format.py")
        self.assertEqual(script["action"], "propose_create")
        content = "".join(line[1:] for line in script["diff"].splitlines(keepends=True)[3:])
        self.assertEqual(content.encode("utf-8"), FORMAT.read_bytes())
        paths = [a["path"] for a in result["actions"]]
        self.assertLess(paths.index(".claude/hooks/format.py"), paths.index(".claude/settings.json"))
        self.assertNotIn(".claude/hooks/", paths)

    def test_biome_and_guard_register_both_hooks(self):
        self.node(**{"@biomejs/biome": "1.9.0"})
        result = plan(self.root, hooks=("format", "guard"))
        hooks = self.created_json(self.action(result, ".claude/settings.json"))["hooks"]
        self.assertEqual(set(hooks), {"PreToolUse", "PostToolUse"})
        self.assertTrue(hooks["PostToolUse"][0]["hooks"][0]["command"].endswith("format.py biome"))
        for path in (".claude/hooks/guard.py", ".claude/hooks/format.py"):
            self.assertEqual(self.action(result, path)["action"], "propose_create")

    def test_no_formatter_no_hook(self):
        (self.root / "package.json").write_text(json.dumps(
            {"packageManager": "npm@10.2.0", "scripts": {"format": "prettier --write ."}}))
        result = plan(self.root, hooks=("format",))
        script = self.action(result, ".claude/hooks/format.py")
        self.assertEqual(script, {"action": "deferred", "path": ".claude/hooks/format.py",
                                  "reason": "No supported local formatter detected; format hook not proposed."})
        settings = self.created_json(self.action(result, ".claude/settings.json"))
        self.assertNotIn("hooks", settings)
        self.assertNotIn("PostToolUse", json.dumps(result))

    def test_two_formatters_conflict(self):
        self.node(prettier="^3.0.0", **{"@biomejs/biome": "1.9.0"})
        saved = plan(self.root, hooks=("format",))
        self.assertIn("Multiple declared formatters; choose scope and precedence manually.",
                      saved["inventory"]["conflicts"])
        self.assertNotEqual(self.action(saved, ".claude/hooks/format.py")["action"], "propose_create")
        self.assertNotIn("PostToolUse", json.dumps(saved))
        with self.assertRaisesRegex(ValueError, "manual review"):
            prepare_approval(self.root, saved)

    def test_formatters_of_two_stacks_are_not_chosen(self):
        self.node(prettier="^3.0.0")
        (self.root / "pyproject.toml").write_text("[tool.ruff]\n")
        result = plan(self.root, hooks=("format",))
        self.assertEqual(self.action(result, ".claude/hooks/format.py")["reason"],
                         "Multiple supported local formatters detected; format hook not proposed.")
        self.assertNotIn("PostToolUse", json.dumps(result))

    def test_python_ruff_format_hook(self):
        shutil.copytree(BASE / "tests/fixtures/python-uv", self.root, dirs_exist_ok=True)
        settings = self.created_json(self.action(plan(self.root, hooks=("format",)), ".claude/settings.json"))
        self.assertEqual(set(settings), {"hooks"})
        [entry] = settings["hooks"]["PostToolUse"]
        self.assertTrue(entry["hooks"][0]["command"].endswith("format.py ruff"))

    def test_existing_format_script_is_never_overwritten(self):
        self.node(prettier="^3.0.0")
        (self.root / ".claude/hooks").mkdir(parents=True)
        (self.root / ".claude/hooks/format.py").write_text("print('mine')\n")
        result = plan(self.root, hooks=("format",))
        self.assertEqual(self.action(result, ".claude/hooks/format.py")["action"], "review")

    def test_format_hook_applies_with_mode_0700(self):
        shutil.copytree(BASE / "tests/fixtures/python-uv", self.root, dirs_exist_ok=True)
        saved = plan(self.root, hooks=("format",))
        checked = prepare_approval(self.root, saved)
        self.assertEqual(checked["hooks"], ["format"])
        result = apply_changes(self.root, self.state, saved, checked["approval_id"])
        self.assertIn(".claude/hooks/format.py", result["created"])
        script = self.root / ".claude/hooks/format.py"
        self.assertEqual(stat.S_IMODE(script.stat().st_mode), 0o700)
        self.assertEqual(script.read_bytes(), FORMAT.read_bytes())
        self.assertEqual(stat.S_IMODE((self.root / ".claude/settings.json").stat().st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
