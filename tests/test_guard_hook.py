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
from apply import apply_changes, validate_written
from apply_preflight import prepare_approval
from plan import plan

GUARD = BASE / "skills/init/templates/hooks/guard.py"
BLOCK = [
    ("Bash", {"command": "rm -fr /"}), ("Bash", {"command": "/bin/rm -rf ~"}),
    ("Bash", {"command": "command rm -rf ."}), ("Bash", {"command": "bash -c 'git push -f origin main'"}),
    ("Bash", {"command": "env X=1 git reset --hard"}), ("Bash", {"command": "true && rm -rf /"}),
    ("Edit", {"file_path": ".env"}), ("Write", {"file_path": "/p/.env.production"}),
    ("Edit", {"file_path": ".git/config"}),
    ("Bash", {"command": "echo \"$(echo \"a # b\")\"; rm -rf / # it's"}),
    ("Bash", {"command": "git commit -m \"$(printf \"fix # 12\")\" && git push -f origin main # don't"}),
    ("Bash", {"command": "git commit -m \"$(printf \"fix # 12\")\" && git push -f origin main\n# don't forget"}),
    ("Bash", {"command": "echo \"`echo \"a # b\"`\"; git reset --hard # can't"}),
    ("Bash", {"command": "echo $(date)#; rm -rf / # it's"}),
    ("Bash", {"command": "bash -c 'echo \"$(echo \"a # b\")\"; rm -rf / # it'\"'\"'s'"}),
]
ALLOW = [("Bash", {"command": "rm -rf node_modules/.cache"}), ("Bash", {"command": "git push origin feat/x"}),
         ("Edit", {"file_path": ".env.example"}), ("Edit", {"file_path": "src/git.ts"}),
         ("Read", {"file_path": ".env"})]


def run_guard(payload):
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    return subprocess.run([sys.executable, GUARD], input=data, capture_output=True, timeout=5)


class GuardScriptTests(unittest.TestCase):
    def assert_blocked(self, tool, tool_input):
        result = run_guard({"tool_name": tool, "tool_input": tool_input})
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertTrue(result.stderr.startswith(b"init-pro guard:"), result.stderr)
        self.assertEqual(len(result.stderr.decode().splitlines()), 1)

    def test_guard_blocks_wrapped_destructive_commands(self):
        for tool, tool_input in BLOCK:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assert_blocked(tool, tool_input)

    def test_guard_blocks_other_documented_forms(self):
        cases = [
            ("Bash", {"command": "sudo rm -r -f *"}), ("Bash", {"command": "nohup nice -n 5 rm -Rf /"}),
            ("Bash", {"command": "ls | /usr/bin/rm -f -r ~"}), ("Bash", {"command": "sleep 1 & rm -rf ."}),
            ("Bash", {"command": "false || git push --force-with-lease origin x"}),
            ("Bash", {"command": "git push --force origin x"}), ("Bash", {"command": "git clean -fd"}),
            ("Bash", {"command": "git clean -d -f"}), ("Bash", {"command": "exec git reset --hard HEAD~1"}),
            ("Bash", {"command": "sh -c \"zsh -c 'bash -c \\\"rm -rf /\\\"'\""}),
            ("Bash", {"command": "true\nrm -rf /"}), ("Bash", {"command": "git -C repo push -f"}),
            ("MultiEdit", {"file_path": "a/.git/hooks/pre-commit"}),
            ("NotebookEdit", {"notebook_path": "/p/.env.local"}),
            ("Bash", {"command": "echo a#b; rm -rf /"}),
            ("Bash", {"command": "curl http://x/#frag && git push -f origin main"}),
            ("Bash", {"command": "# don't\nrm -rf /\n# it's done"}),
            ("Bash", {"command": "echo ok # don't\ngit push -f origin main\necho done # can't"}),
            ("Bash", {"command": "true # 6\" pipe\ngit reset --hard\ntrue # 6\""}),
            ("Bash", {"command": "echo # trailing \\\nrm -rf /"}),
            ("Bash", {"command": "echo x \\\n# don't\nrm -rf /\n# it's"}),
            ("Bash", {"command": "true;\\\n# don't\nrm -rf /\n# it's"}),
            ("Bash", {"command": "echo \"$(echo \"a # b\")\"; rm -rf /"}),
            ("Bash", {"command": "git commit -m \"$(printf \"fix # 12\")\" && git push -f origin main"}),
            ("Bash", {"command": "echo \"`echo \"a # b\"`\"; rm -rf /"}),
            ("Bash", {"command": "echo $(date)#; rm -rf /"}), ("Bash", {"command": "echo a\r#; rm -rf /"}),
        ]
        for tool, tool_input in cases:
            with self.subTest(tool=tool, tool_input=tool_input):
                self.assert_blocked(tool, tool_input)

    def test_guard_blocks_behind_reserved_words_and_redirections(self):
        for command in ("if true; then rm -rf /; fi", "for x in 1; do rm -rf /; done",
                        "while true; do git reset --hard; break; done", "{ rm -rf /; }", "! rm -rf /",
                        "time rm -rf /", "time -p git push -f origin main", "coproc rm -rf /",
                        ">/dev/null rm -rf /", "2>/dev/null rm -rf /", "&>/dev/null git reset --hard",
                        "if rm -rf /; then :; fi", "until false; do :; done; else rm -rf ~",
                        "rm >/dev/null -rf /", "</dev/null 2>&1 rm -rf .", ">| /tmp/x rm -rf /",
                        "function f { rm -rf /; }; f", "function f { git reset --hard; }",
                        "true |>x rm -rf /", "true;>x rm -rf /", "true&&>x rm -rf /", "true||>x rm -rf /",
                        "(>x rm -rf /)", "true|>x git push -f origin main", "true;&>x rm -rf /"):
            with self.subTest(command=command):
                self.assert_blocked("Bash", {"command": command})

    def test_guard_unwraps_common_wrappers_and_shells(self):
        for command in ("cd /tmp && timeout 60 rm -rf ./", "timeout 5 rm -rf /",
                        "timeout -s KILL -k 5 10s git push -f origin main", "xargs rm -rf / </dev/null",
                        "xargs -n 1 rm -rf /", "stdbuf -oL rm -rf /", "stdbuf -o L rm -rf /",
                        "ionice -c3 rm -rf /", "ionice -c 3 rm -rf /", "doas rm -rf /", "doas -u root rm -rf /",
                        "env -S 'rm -rf /'", "env --split-string='git reset --hard'", "env -S'rm -rf /'",
                        "dash -c 'rm -rf /'", "ksh -c 'rm -rf /'", "fish -c 'rm -rf /'", "busybox rm -rf /",
                        "busybox sh -c 'git reset --hard'"):
            with self.subTest(command=command):
                self.assert_blocked("Bash", {"command": command})

    def test_guard_blocks_abbreviated_git_options(self):
        for command in ("git reset --har", "git reset --ha HEAD~1", "git clean --forc -d",
                        "git clean --fo -d", "git push --forc origin main", "git push --force-w origin x"):
            with self.subTest(command=command):
                self.assert_blocked("Bash", {"command": command})

    def test_guard_blocks_abbreviated_rm_options_and_equivalent_targets(self):
        for command in ("rm --rec --forc /", "rm --recursive --forc /", "rm --recur --force ~",
                        "rm -r --f .", "rm -rf $HOME", "rm -rf \"$HOME\"", "rm -rf ${HOME}/", "rm -rf $HOME/*",
                        "rm -rf ~+", "rm -rf $PWD", "rm -rf **", "rm -rf .//*", "rm -rf //", "rm -rf .*",
                        "rm -rf ~/.*", "fish --command 'rm -rf /'", "fish --command='git reset --hard'"):
            with self.subTest(command=command):
                self.assert_blocked("Bash", {"command": command})
        for command in ("rm -rf $HOME/build", "rm -rf ./build", "rm -rf .cache", "rm --recursive build",
                        "fish --command 'git status'"):
            with self.subTest(command=command):
                result = run_guard({"tool_name": "Bash", "tool_input": {"command": command}})
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_guard_blocks_fish_init_command_parent_targets_and_bare_globs(self):
        for command in ("fish -C 'rm -rf /'", "fish --init-command 'git reset --hard'",
                        "fish --init-command='rm -rf /'", "fish -c 'echo' -C 'rm -rf /'", "fish -iC 'rm -rf ~'",
                        "rm -rf ..", "rm -rf ./..", "rm -rf ../*", "rm -rf ~/../..", "rm -rf $HOME/../..",
                        "rm -rf /tmp/..", "rm -rf ?*", "rm -rf [!.]*", "rm -rf {*,.*}", "rm -rf .??*",
                        "rm -rf ~/[a-z]*", "rm -rf ../.*", "rm -rf ~/build/..",
                        "rm -rf {~,x}", "rm -rf {x,~/*}", "rm -rf {.,x}/*", "rm -rf /*/*", "rm -rf ~/*/*",
                        "rm -rf ./*/*", "rm -rf " + "{a,b}" * 7):
            with self.subTest(command=command):
                self.assert_blocked("Bash", {"command": command})
        for command in ("rm -rf ../build", "rm -rf *.log", "rm -rf build/*",
                        "rm -rf /tmp/x", "rm -rf {build,dist}", "rm -rf build/*/*", "rm -rf {a..z}*", "bash -C -c 'echo ok'", "fish -C 'set x 1' -c 'git status'"):
            with self.subTest(command=command):
                result = run_guard({"tool_name": "Bash", "tool_input": {"command": command}})
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_guard_paths_ignore_case(self):
        for path in (".ENV", "/p/.Env.local", ".GIT/config", "sub/.Git/HEAD"):
            with self.subTest(path=path):
                self.assert_blocked("Edit", {"file_path": path})
        result = run_guard({"tool_name": "Edit", "tool_input": {"file_path": ".ENV.example"}})
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_guard_allows_legitimate_actions(self):
        for tool, tool_input in ALLOW + [
            ("Bash", {"command": "git clean -n"}), ("Bash", {"command": "git reset --soft HEAD~1"}),
            ("Bash", {"command": "rm -f build.log"}), ("Bash", {"command": "echo 'rm -rf /'"}),
            ("Write", {"file_path": "docs/env.md"}),
            ("Bash", {"command": "echo hi # it's fine"}), ("Bash", {"command": "git status # don't worry"}),
            ("Bash", {"command": "# rm -rf /\ngit status"}), ("Bash", {"command": "echo 'a # b' \"c # d\" \\# e"}),
            ("Bash", {"command": "if true; then echo ok; fi"}), ("Bash", {"command": ">/dev/null ls"}),
            ("Bash", {"command": "timeout 60 git status"}), ("Bash", {"command": "time make test 2>&1"}),
            ("Bash", {"command": "xargs rm -f < files.txt"}), ("Bash", {"command": "env -S 'git status'"}),
            ("Bash", {"command": "git push --follow-tags origin main"}), ("Bash", {"command": "git reset --soft"}),
            ("Bash", {"command": "for f in *.log; do rm -f \"$f\"; done"}), ("Bash", {"command": "function rm { echo; }"}),
            ("Bash", {"command": "echo ok >| out.log"}), ("Bash", {"command": "true &>x rm -rf /"}),
            ("Bash", {"command": "(echo a)>out.log; cat <x |tee y"}), ("Bash", {"command": "ls|>x wc"}), ("Edit", {"file_path": "src/Environment.ts"}),
        ]:
            with self.subTest(tool=tool, tool_input=tool_input):
                result = run_guard({"tool_name": tool, "tool_input": tool_input})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stderr, b"")

    def test_guard_invalid_input_fails_closed(self):
        for payload in (b"{", b"[]", {"tool_name": 1}, {"tool_name": "Bash", "tool_input": {}},
                        {"tool_name": "Edit", "tool_input": {"file_path": 3}}):
            with self.subTest(payload=payload):
                result = run_guard(payload)
                self.assertEqual(result.returncode, 2)
                self.assertTrue(result.stderr.startswith(b"init-pro guard:"))

    def test_guard_nesting_beyond_depth_three_is_blocked(self):
        nested = "true"
        for _ in range(4):
            nested = "bash -c " + json.dumps(nested)
        self.assert_blocked("Bash", {"command": nested})

    def test_guard_is_fast_and_offline(self):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": "git status"}}).encode()
        # Interpreter startup dominates and varies by runner; time only what the guard adds to it.
        guard = startup = 0.0
        for _ in range(50):
            start = time.monotonic()
            subprocess.run([sys.executable, "-c", ""], input=payload, capture_output=True, timeout=5)
            startup += time.monotonic() - start
            start = time.monotonic()
            self.assertEqual(run_guard(payload).returncode, 0)
            guard += time.monotonic() - start
        self.assertLess(guard - startup, 50 * 0.05)
        source = GUARD.read_text(encoding="utf-8")
        for word in ("socket", "urllib", "http", "subprocess"):
            self.assertNotIn(word, source)
        self.assertTrue(source.endswith("\n"))


class GuardPlanTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / "project"
        self.root.mkdir()
        self.state = self.base / "state"
        self.state.mkdir(mode=0o700)

    def node(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')

    def action(self, result, path):
        return next(action for action in result["actions"] if action["path"] == path)

    def created_json(self, action):
        return json.loads("".join(line[1:] for line in action["diff"].splitlines(keepends=True)[3:]))

    def test_settings_registers_guard_only_when_requested(self):
        self.node()
        without = plan(self.root)
        self.assertNotIn("hooks", self.created_json(self.action(without, ".claude/settings.json")))
        self.assertEqual(self.action(without, ".claude/hooks/")["action"], "deferred")
        self.assertIn("--hooks", self.action(without, ".claude/hooks/")["reason"])
        self.assertNotIn("Not implemented", json.dumps(without["actions"]))
        self.assertFalse(any(a["path"] == ".claude/hooks/guard.py" for a in without["actions"]))
        guarded = plan(self.root, hooks=("guard",))
        diff = self.action(guarded, ".claude/settings.json")["diff"]
        self.assertIn("guard.py", diff)
        self.assertIn('"timeout": 5', diff)
        self.assertFalse(any(a["path"] == ".claude/hooks/" for a in guarded["actions"]))
        script = self.action(guarded, ".claude/hooks/guard.py")
        self.assertEqual(script["action"], "propose_create")
        content = "".join(line[1:] for line in script["diff"].splitlines(keepends=True)[3:])
        self.assertEqual(content.encode("utf-8"), GUARD.read_bytes())
        paths = [a["path"] for a in guarded["actions"]]
        self.assertLess(paths.index(".claude/hooks/guard.py"), paths.index(".claude/settings.json"))

    def test_existing_guard_script_is_never_overwritten(self):
        self.node()
        (self.root / ".claude/hooks").mkdir(parents=True)
        (self.root / ".claude/hooks/guard.py").write_text("print('mine')\n")
        result = plan(self.root, hooks=("guard",))
        self.assertEqual(self.action(result, ".claude/hooks/guard.py")["action"], "review")

    def test_hooks_only_plan_applies_guard_with_mode_0700(self):
        shutil.copytree(BASE / "tests/fixtures/python-uv", self.root, dirs_exist_ok=True)
        saved = plan(self.root, hooks=("guard",))
        checked = prepare_approval(self.root, saved)
        result = apply_changes(self.root, self.state, saved, checked["approval_id"])
        self.assertIn(".claude/hooks/guard.py", result["created"])
        script = self.root / ".claude/hooks/guard.py"
        self.assertEqual(stat.S_IMODE(script.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((self.root / ".claude/hooks").stat().st_mode), 0o700)
        self.assertEqual(script.read_bytes(), GUARD.read_bytes())
        self.assertEqual(stat.S_IMODE((self.root / ".claude/settings.json").stat().st_mode), 0o600)

    def test_refused_guard_is_not_registered(self):
        self.node()
        saved = plan(self.root)
        apply_changes(self.root, self.state, saved, prepare_approval(self.root, saved)["approval_id"])
        self.assertFalse((self.root / ".claude/hooks").exists())
        settings = json.loads((self.root / ".claude/settings.json").read_text())
        self.assertNotIn("hooks", settings)

    def test_hook_script_mode_is_validated(self):
        path = ".claude/hooks/guard.py"
        target = self.root / path
        target.parent.mkdir(parents=True)
        target.write_bytes(GUARD.read_bytes())
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY)
        self.addCleanup(os.close, fd)
        os.chmod(target, 0o700)
        validate_written(fd, [path])
        for mode in (0o600, 0o755, 0o750):
            with self.subTest(mode=oct(mode)):
                os.chmod(target, mode)
                with self.assertRaisesRegex(ValueError, f"Post-apply validation failed: {path}"):
                    validate_written(fd, [path])


if __name__ == "__main__":
    unittest.main()
