import json
import shutil
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from plan import plan


class SettingsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def settings_actions(self):
        return [action for action in plan(self.root)["actions"]
                if action["path"] == ".claude/settings.json"]

    def test_default_policy_does_not_authorize_declared_scripts(self):
        (self.root / "package.json").write_text(json.dumps({
            "packageManager": "npm@10.2.0",
            "scripts": {"test": "PRIVATE_SCRIPT && task"},
        }))
        [action] = self.settings_actions()
        self.assertEqual(action["action"], "propose_create")
        text = "\n".join(line[1:] for line in action["diff"].splitlines()[3:])
        settings = json.loads(text)
        self.assertEqual(set(settings), {"permissions"})
        rules = settings["permissions"]
        self.assertEqual(rules["allow"], [])
        self.assertIn("Bash(git push *)", rules["ask"])
        self.assertIn("Read(./.env)", rules["deny"])
        for rule in ("Bash(rm -fr *)", "Bash(rm -r -f *)", "Bash(rm -f -r *)",
                     "Bash(git push --force-with-lease*)", "Bash(git push * --force*)",
                     "Bash(git push * -f)", "Bash(git push * -f *)", "Bash(git push * +*)"):
            self.assertIn(rule, rules["deny"])
        self.assertNotIn("PRIVATE_SCRIPT", text)
        self.assertFalse((self.root / ".claude").exists())

    def test_existing_settings_require_review(self):
        (self.root / "package.json").write_text("{}")
        directory = self.root / ".claude"
        directory.mkdir()
        settings = directory / "settings.json"
        settings.write_text('{"token":"PRIVATE"}')
        self.assertEqual(self.settings_actions()[0]["action"], "review")
        self.assertNotIn("PRIVATE", str(plan(self.root)))
        self.assertEqual(settings.read_text(), '{"token":"PRIVATE"}')

    def test_no_evidence_keeps_settings_deferred(self):
        self.assertEqual(self.settings_actions()[0]["action"], "deferred")

    def test_blocked_plan_reports_block_reason(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')
        (self.root / "package-lock.json").touch()
        (self.root / "AGENTS.md").write_text("# Agents\n")
        [action] = self.settings_actions()
        self.assertEqual(action["action"], "deferred")
        self.assertNotIn("No unambiguous Node.js evidence", action["reason"])

    def test_ambiguous_manager_never_proposes_settings(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')
        (self.root / "yarn.lock").touch()
        self.assertEqual(self.settings_actions()[0]["action"], "deferred")

    def test_file_in_place_of_claude_dir_blocks_proposals(self):
        (self.root / "package.json").write_text("{}")
        (self.root / ".claude").touch()
        self.assertFalse(any(action["action"] == "propose_create" for action in plan(self.root)["actions"]))

    def blocked_fixture(self):
        (self.root / "AGENTS.md").write_text("# Agents\n")
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')

    def test_blocked_settings_reason_with_agents_and_npm(self):
        self.blocked_fixture()
        [action] = self.settings_actions()
        self.assertEqual(action["action"], "deferred")
        self.assertIn("manual review", action["reason"])

    def test_blocked_with_existing_settings_is_review(self):
        self.blocked_fixture()
        directory = self.root / ".claude"
        directory.mkdir()
        (directory / "settings.json").write_text("{}")
        [action] = self.settings_actions()
        self.assertEqual(action["action"], "review")

    def created_settings(self, hooks):
        [action] = [action for action in plan(self.root, hooks=hooks)["actions"]
                    if action["path"] == ".claude/settings.json"]
        self.assertEqual(action["action"], "propose_create")
        return json.loads("".join(line[1:] for line in action["diff"].splitlines(keepends=True)[3:]))

    def test_guard_settings_for_python_contains_only_hooks(self):
        shutil.copytree(BASE / "tests/fixtures/python-uv", self.root, dirs_exist_ok=True)
        settings = self.created_settings(("guard",))
        self.assertEqual(set(settings), {"hooks"})
        self.assertEqual(settings["hooks"], {"PreToolUse": [{
            "matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash",
            "hooks": [{"type": "command",
                       "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/guard.py", "timeout": 5}],
        }]})

    def test_guard_settings_for_node_keep_the_policy(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')
        settings = self.created_settings(("guard",))
        self.assertEqual(set(settings), {"permissions", "hooks"})
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["hooks"][0]["timeout"], 5)

    def test_format_alone_does_not_register_hooks(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')
        self.assertNotIn("hooks", self.created_settings(("format",)))

    def test_existing_settings_with_guard_require_review(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')
        (self.root / ".claude").mkdir()
        (self.root / ".claude/settings.json").write_text('{"permissions": {}}')
        actions = plan(self.root, hooks=("guard",))["actions"]
        by_path = {action["path"]: action["action"] for action in actions}
        self.assertEqual(by_path[".claude/settings.json"], "review")
        self.assertNotEqual(by_path[".claude/hooks/guard.py"], "propose_create")

    def test_existing_broad_permissions_are_flagged(self):
        (self.root / "package.json").write_text('{"packageManager":"npm@10.2.0"}')
        (self.root / ".claude").mkdir()
        settings = self.root / ".claude/settings.json"
        broad = (
            {"defaultMode": "bypassPermissions"},
            {"allow": ["Bash"]},
            {"allow": ["Bash(*)"]},
            {"allow": ["Bash(:*)"]},
            {"allow": ["Bash(git push *)"]},
            {"allow": ["Bash(rm -rf *)"]},
            {"allow": ["Bash(**)"]},
            {"allow": ["Bash(bash *)"]},
            {"allow": ["Bash(sh -c *)"]},
            {"allow": ["Bash(env *)"]},
            {"allow": ["Bash(sudo:*)"]},
            {"allow": ["Bash(rm -rf:*)"]},
            {"allow": ["Bash(git push*)"]},
            {"allow": ["Bash(/bin/bash *)"]},
            {"allow": ["Bash(/usr/bin/env *)"]},
            {"allow": ["Bash(FOO=1 *)"]},
            {"allow": ["Bash(env FOO=1 *)"]},
            {"allow": ["Bash(bash -c*)"]},
            {"allow": ["Bash(zsh -c *)"]},
            {"allow": ["Bash(stdbuf -o0 *)"]},
            {"allow": ["Bash(ionice *)"]},
            {"allow": ["Bash(busybox *)"]},
            {"allow": ["Bash(python3.12 *)"]},
            {"allow": ["Bash(deno *)"]},
            {"allow": ["Bash(php *)"]},
            {"allow": ["Bash(npx *)"]},
            {"allow": ["Bash(pwsh *)"]},
            {"allow": ["Bash(timeout 5 *)"]},
            {"allow": ["Bash(sudo -u root *)"]},
            {"allow": ["Bash(find *)"]},
            {"allow": ["Bash(git -c *)"]},
            {"allow": ["Bash(rm -Rf *)"]},
            {"allow": ["Bash(git -C . push *)"]},
            {"allow": ["Bash(git --no-pager push *)"]},
            {"allow": ["Bash(npm exec *)"]},
            {"allow": ["Bash(uv run *)"]},
            {"allow": ["Bash(py*)"]},
            {"allow": ["Bash(LC_ALL=C sudo make *)"]},
            {"allow": ["Bash(uv --quiet run *)"]},
            {"allow": ["Bash(npm --prefix . exec *)"]},
            {"allow": ["Bash(kubectl -n prod exec *)"]},
            {"allow": ["Bash(docker --context x run *)"]},
            {"allow": ["Bash(docker compose run *)"]},
            {"allow": ["Bash(docker compose exec *)"]},
            {"allow": ["Bash(git -C. push *)"]},
            {"allow": ["Bash(git --git-dir .git push *)"]},
            {"allow": ["Bash(/usr/bin/timeout 5 *)"]},
            {"allow": ["Bash(npm:*)"]},
            {"allow": ["Bash(pnpm:*)"]},
            {"allow": ["Bash(yarn:*)"]},
            {"allow": ["Bash(uv:*)"]},
            {"allow": ["Bash(docker:*)"]},
            {"allow": ["Bash(podman *)"]},
            {"allow": ["Bash(kubectl:*)"]},
            {"allow": ["Bash(poetry *)"]},
            {"allow": ["Bash(npm --silent *)"]},
            {"allow": ["Bash(docker compose *)"]},
            {"allow": ["Bash(npm --prefix . *)"]},
            {"allow": ["Bash(npm ex*)"]},
            {"allow": ["Bash(docker exec app *)"]},
            {"allow": ["Bash(kubectl exec pod -- *)"]},
            {"allow": ["Bash(uv run python *)"]},
            {"allow": ["Bash(uv run --with x *)"]},
            {"allow": ["Bash(npm --silent --prefix . *)"]},
            {"allow": ["Bash(docker exec -it app uv run *)"]},
            {"allow": ["Bash(docker compose exec -T app uv run *)"]},
            {"allow": ["Bash(kubectl -n prod exec -it api uv run *)"]},
            {"allow": ["Bash(docker exec -it app pnpm dlx *)"]},
            {"allow": ["Bash(docker exec --privileged app timeout 5 *)"]},
            {"allow": ["Bash(docker run --rm img timeout 30 *)"]},
            {"allow": ["Bash(kubectl exec api -c app -- bash *)"]},
        )
        for permissions in broad:
            with self.subTest(permissions=permissions):
                settings.write_text(json.dumps({"permissions": permissions}))
                [action] = self.settings_actions()
                self.assertEqual(action["action"], "review")
                self.assertIn("broad permissions", action["reason"])
                self.assertEqual(json.loads(settings.read_text()), {"permissions": permissions})
        for allow in (["Bash(npm test)"], ["Bash(npm run test:*)"], ["Bash(python -m pytest *)"],
                      ["Bash(git status)"], ["Bash(git log *)"], ["Bash(npm run build *)"],
                      ["Bash(bash --version)"], ["Bash(sh -c)"], ["Bash(git --version)"], ["Read(./src/**)"],
                      ["Bash(ls:*)"], ["Bash(cat *)"], ["Bash(grep *)"], ["Bash(rg *)"], ["Bash(pytest *)"],
                      ["Bash(eslint *)"], ["Bash(prettier --write *)"], ["Bash(mkdir -p *)"], ["Bash(tree *)"],
                      ["Bash(./scripts/test.sh *)"],
                      ["Bash(pnpm exec vitest:*)"],
                      ["Bash(uv run pytest:*)"],
                      ["Bash(docker compose exec app npm test:*)"],
                      ["Bash(npm --prefix . test *)"],
                      ["Bash(docker compose up *)"],
                      ["Bash(uv run --with x pytest *)"],
                      ["Bash(uv run --with=x pytest *)"],
                      ["Bash(kubectl exec pod -- pytest *)"]):
            with self.subTest(allow=allow):
                settings.write_text(json.dumps({"permissions": {"allow": allow, "defaultMode": "default"}}))
                self.assertEqual(self.settings_actions()[0]["action"], "propose_modify")
