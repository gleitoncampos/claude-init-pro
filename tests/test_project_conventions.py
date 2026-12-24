import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from detect import detect


class ProjectConventionsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def create(self, name, content=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def test_ci_and_conventions_are_reported_without_reading_bodies(self):
        for name in (".github/workflows/ci.yml", ".circleci/config.yml",
                     "eslint.config.js", ".prettierrc", "src/index.js"):
            self.create(name, "FIXTURE_PRIVATE_BODY")
        inventory = detect(self.root)
        sources = {(fact["value"], fact["evidence"]) for fact in inventory["facts"]}
        self.assertIn((".github/workflows", ".github/workflows"), sources)
        self.assertIn(("CircleCI", ".circleci/config.yml"), sources)
        self.assertIn(("eslint", "eslint.config.js"), sources)
        self.assertIn(("prettier", ".prettierrc"), sources)
        self.assertIn(("src", "src"), sources)
        self.assertNotIn("FIXTURE_PRIVATE_BODY", str(inventory))

    def test_legacy_and_conflicting_instruction_sources_preserved(self):
        for name in ("AGENTS.md", "CLAUDE.md", ".claude/commands/legacy.md",
                     ".claude/settings.json", ".mcp.json"):
            self.create(name, "FIXTURE_PRIVATE_BODY")
        inventory = detect(self.root)
        self.assertIn(".claude/settings.json", inventory["existing_configuration"])
        self.assertIn(".mcp.json", inventory["existing_configuration"])
        self.assertTrue(any("precedence" in line for line in inventory["conflicts"]))
        self.assertTrue(any("legacy" in line.lower() for line in inventory["conflicts"]))
        self.assertNotIn("FIXTURE_PRIVATE_BODY", str(inventory))

    def test_multiple_formatters_report_conflict(self):
        self.create("package.json", json.dumps({"devDependencies": {"prettier": "^3"}}))
        self.create("biome.json", "FIXTURE_PRIVATE_BODY")
        inventory = detect(self.root)
        self.assertTrue(any("formatters" in line for line in inventory["conflicts"]))

    def test_toml_prettier_and_typescript_eslint_configs_are_detected(self):
        for name in (".prettierrc.toml", "biome.json", "eslint.config.mts"):
            self.create(name, "FIXTURE_PRIVATE_BODY")
        inventory = detect(self.root)
        sources = {(fact["value"], fact["evidence"]) for fact in inventory["facts"]}
        self.assertIn(("prettier", ".prettierrc.toml"), sources)
        self.assertIn(("eslint", "eslint.config.mts"), sources)
        self.assertTrue(any("formatters" in line for line in inventory["conflicts"]))

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory permissions")
    def test_unsearchable_convention_directory_does_not_abort(self):
        self.create(".circleci/config.yml")
        os.chmod(self.root / ".circleci", 0)
        self.addCleanup(os.chmod, self.root / ".circleci", 0o755)
        inventory = detect(self.root)
        self.assertNotIn("CircleCI", {fact["value"] for fact in inventory["facts"]})
