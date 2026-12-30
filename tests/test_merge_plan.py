import hashlib
import json
import shutil
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from merge import merge_discovery, merge_settings
from plan import plan, plan_with_results
from render import render_instructions


class MergePlanTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.write("package.json", '{"packageManager":"npm@10.2.0","scripts":{"test":"fixture"}}')

    def write(self, path, text):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text)
        return file

    def actions(self, path):
        return [action for action in plan(self.root)["actions"] if action["path"] == path]

    def test_managed_markdown_previews_only_new_section(self):
        original = "MANUAL_PRIVATE\n<!-- init-pro:begin discovery -->\nPREVIOUS_PRIVATE\n<!-- init-pro:end -->\nTAIL_PRIVATE\n"
        file = self.write("CLAUDE.md", original)
        [action] = self.actions("CLAUDE.md")
        self.assertEqual(action["action"], "propose_modify")
        self.assertEqual(action["strategy"], "managed_discovery")
        self.assertIn("npm run test", action["preview"])
        self.assertNotIn("PRIVATE", str(action))
        merged, _ = merge_discovery(original.encode(), action["preview"])
        self.assertTrue(merged.startswith(b"MANUAL_PRIVATE\n"))
        self.assertTrue(merged.endswith(b"TAIL_PRIVATE\n"))
        self.assertEqual(action["result_sha256"], hashlib.sha256(merged).hexdigest())
        self.assertEqual(file.read_text(), original)

    def test_plan_with_results_matches_hashes(self):
        (self.root / "tests").mkdir()
        self.write("CLAUDE.md", "<!-- init-pro:begin discovery -->\nOld\n<!-- init-pro:end -->\n")
        self.write(".claude/settings.json", '{"permissions":{}}')
        (self.root / ".gitignore").write_bytes(b"node_modules/\r\ndist")
        saved, results = plan_with_results(self.root)
        changes = [a for a in saved["actions"] if a["action"] in {"propose_create", "propose_modify"}]
        self.assertEqual({a["path"] for a in changes}, set(results))
        self.assertEqual({a["action"] for a in changes}, {"propose_create", "propose_modify"})
        for a in changes:
            self.assertEqual(hashlib.sha256(results[a["path"]]).hexdigest(), a["result_sha256"])
        self.assertEqual(saved, plan(self.root))

    def test_duplicate_markers_require_review(self):
        block = "<!-- init-pro:begin discovery -->\nText\n<!-- init-pro:end -->\n"
        self.write("CLAUDE.md", block * 2)
        self.assertEqual(self.actions("CLAUDE.md")[0]["action"], "review")

    def test_markers_in_fenced_example_require_review(self):
        for fence in ("````", "~~~"):
            with self.subTest(fence=fence):
                example = (
                    f"{fence}html\n<!-- init-pro:begin discovery -->\nExample\n"
                    f"<!-- init-pro:end -->\n{fence}\n"
                )
                self.write("CLAUDE.md", example)
                self.assertEqual(self.actions("CLAUDE.md")[0]["action"], "review")

    def test_markers_in_raw_html_example_require_review(self):
        self.write("CLAUDE.md", "<pre>\n<!-- init-pro:begin discovery -->\nExample\n"
                   "<!-- init-pro:end -->\n</pre>\n")
        self.assertEqual(self.actions("CLAUDE.md")[0]["action"], "review")

    def test_cr_only_section_keeps_following_line(self):
        original = "<!-- init-pro:begin discovery -->\rOld\r<!-- init-pro:end -->\r# Manual\r"
        generated = "<!-- init-pro:begin discovery -->\nNew\n<!-- init-pro:end -->\n"
        merged, _ = merge_discovery(original.encode(), generated)
        self.assertEqual(merged, b"<!-- init-pro:begin discovery -->\rNew\r<!-- init-pro:end -->\r# Manual\r")

    def test_settings_numbers_that_would_change_require_review(self):
        for number in ("0.10000000000000000001", "1E2", "-0"):
            with self.subTest(number=number):
                self.write(".claude/settings.json", '{"permissions":{},"x":%s}' % number)
                self.assertEqual(self.actions(".claude/settings.json")[0]["action"], "review")

    def test_settings_preview_exposes_only_new_policy(self):
        original = '{"permissions":{"allow":["Read(./src/**)"],"deny":["Read(./.env)"]},"env":{"TOKEN":"PRIVATE"}}'
        file = self.write(".claude/settings.json", original)
        [action] = self.actions(".claude/settings.json")
        self.assertEqual(action["action"], "propose_modify")
        preview = json.loads(action["preview"])
        self.assertEqual(set(preview), {"ask", "deny"})
        self.assertNotIn("Read(./.env)", preview["deny"])
        self.assertNotIn("PRIVATE", str(action))
        self.assertNotIn("Read(./src/**)", str(action))
        merged, _ = merge_settings(original.encode(), json.dumps({"permissions": preview}))
        settings = json.loads(merged)
        self.assertEqual(settings["env"], {"TOKEN": "PRIVATE"})
        self.assertEqual(settings["permissions"]["allow"], ["Read(./src/**)"])
        self.assertEqual(action["result_sha256"], hashlib.sha256(merged).hexdigest())
        self.assertEqual(file.read_text(), original)

    def test_malformed_settings_stops_file(self):
        self.write(".claude/settings.json", '{"permissions":{},"permissions":{}}')
        self.assertEqual(self.actions(".claude/settings.json")[0]["action"], "review")
        self.assertEqual(self.actions("CLAUDE.md")[0]["action"], "propose_create")

    def test_existing_expected_content_produces_no_write_proposal(self):
        (self.root / "tests").mkdir()
        original = {action["path"]: action for action in plan(self.root)["actions"]}
        paths = ("CLAUDE.md", ".claude/settings.json", ".claude/rules/tests.md")
        for path in paths:
            action = original[path]
            self.assertEqual(action["action"], "propose_create")
            content = "".join(line[1:] for line in action["diff"].splitlines(keepends=True)[3:])
            self.write(path, content)
        for path in paths:
            self.assertEqual(self.actions(path)[0]["action"], "skip")
        self.assertFalse(any(action["action"] == "review" for action in plan(self.root)["actions"]))

    def test_gitignore_still_blocks_mutations_to_ignored_paths(self):
        self.write(".gitignore", "CLAUDE.md\n")
        self.assertEqual(self.actions("CLAUDE.md")[0]["action"], "review")


    def test_ignore_matching_is_per_artifact_and_ignores_can_be_extended(self):
        ignore = self.write(".gitignore", "# MANUAL_PRIVATE\nCLAUDE.md\n")
        self.assertEqual(self.actions("CLAUDE.md")[0]["action"], "review")
        self.assertEqual(self.actions(".claude/settings.json")[0]["action"], "propose_create")
        [action] = self.actions(".gitignore")
        self.assertEqual(action["action"], "propose_modify")
        self.assertIn("/.claude/settings.local.json", action["preview"])
        self.assertNotIn("MANUAL_PRIVATE", str(action))
        self.assertEqual(ignore.read_text(), "# MANUAL_PRIVATE\nCLAUDE.md\n")

    def test_nested_gitignore_matches_future_settings(self):
        self.write(".claude/.gitignore", "settings.json\n")
        self.assertEqual(self.actions(".claude/settings.json")[0]["action"], "review")
        self.assertEqual(self.actions("CLAUDE.md")[0]["action"], "propose_create")

    def test_existing_ignore_rules_for_local_artifacts_skip(self):
        self.write(".gitignore", ".claude/settings.local.json\nCLAUDE.local.md\n.claude/.init-backup/\n")
        self.assertEqual(self.actions(".gitignore")[0]["action"], "skip")


    def test_nested_exception_that_wins_over_root_ignore_requires_review(self):
        self.write(".gitignore", "# existing rules\n")
        self.write(".claude/.gitignore", "!settings.local.json\n")
        self.assertEqual(self.actions(".gitignore")[0]["action"], "review")

    def test_tracked_local_path_requires_review_even_if_it_matches_ignore(self):
        subprocess.run(["git", "init", "--template=", str(self.root)], check=True, capture_output=True)
        self.write("CLAUDE.local.md", "PRIVATE")
        subprocess.run(["git", "-C", str(self.root), "add", "--", "CLAUDE.local.md"],
                       check=True, capture_output=True)
        self.write(".gitignore", "/CLAUDE.local.md\n")
        [action] = self.actions(".gitignore")
        self.assertEqual(action["action"], "review")
        self.assertIn("tracked", action["reason"])
        self.assertNotIn("PRIVATE", str(action))

    def test_instructions_over_the_line_limit_require_review(self):
        def inventory(count):
            return {"facts": [{"kind": "stack", "value": "Node.js", "evidence": "package.json"}],
                    "commands": [{"command": f"npm run s{i}", "evidence": f"package.json:scripts.s{i}"}
                                 for i in range(count)],
                    "existing_configuration": []}
        self.assertEqual(render_instructions(self.root, inventory(1))[0]["action"], "propose_create")
        [action] = render_instructions(self.root, inventory(200))
        self.assertEqual((action["action"], action["path"]), ("review", "CLAUDE.md"))
        self.assertIn("200-line", action["reason"])

    def test_merged_section_over_the_line_limit_is_refused(self):
        section = "<!-- init-pro:begin discovery -->\nNew\n<!-- init-pro:end -->\n"
        original = "<!-- init-pro:begin discovery -->\nOld\n<!-- init-pro:end -->\n"
        merge_discovery(original.encode(), section)
        with self.assertRaisesRegex(ValueError, "200-line"):
            merge_discovery((original + "manual\n" * 198).encode(), section)


class LocalChangesTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / "node-app"
        shutil.copytree(BASE / "tests/fixtures/node-app", self.root)
        (self.root / ".gitignore").write_text("node_modules/\n")
        (self.root / "CLAUDE.md").write_text("<!-- init-pro:begin discovery -->\nOld\n<!-- init-pro:end -->\n")
        self.git("init", "-q", "--template=")
        self.git("add", "--", ".")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "-c", "maintenance.auto=false", "-c", "gc.auto=0", "commit", "-qm", "Fixture")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True).stdout

    def actions(self):
        return {action["path"]: action for action in plan(self.root)["actions"]}

    def snapshot(self):
        files = sorted(path for path in self.root.rglob("*") if path.is_file())
        return [(path, path.read_bytes()) for path in files], self.git("--no-optional-locks", "status", "--porcelain")

    def test_committed_destinations_are_proposed(self):
        actions = self.actions()
        self.assertEqual(actions["CLAUDE.md"]["action"], "propose_modify")
        self.assertEqual(actions[".gitignore"]["action"], "propose_modify")

    def test_uncommitted_destinations_require_review_without_writes(self):
        with (self.root / ".gitignore").open("a") as ignore:
            ignore.write("# LOCAL_PRIVATE\n")
        (self.root / "CLAUDE.md").unlink()
        before = self.snapshot()
        saved, results = plan_with_results(self.root)
        actions = {action["path"]: action for action in saved["actions"]}
        for path in (".gitignore", "CLAUDE.md"):
            self.assertEqual(actions[path]["action"], "review", path)
            self.assertIn("uncommitted", actions[path]["reason"])
            self.assertNotIn(path, results)
        self.assertEqual(actions[".claude/settings.json"]["action"], "propose_create")
        self.assertNotIn("LOCAL_PRIVATE", str(saved))
        self.assertEqual(self.snapshot(), before)
