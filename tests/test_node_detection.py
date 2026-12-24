import json
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from detect import detect


class NodeDetectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def manifest(self, **data):
        (self.root / "package.json").write_text(json.dumps(data))

    def test_supported_lockfiles(self):
        for manager, lock in (
            ("npm", "package-lock.json"), ("pnpm", "pnpm-lock.yaml"),
            ("yarn", "yarn.lock"), ("bun", "bun.lockb"),
        ):
            with self.subTest(manager=manager):
                self.manifest(scripts={"test": "test-only"})
                (self.root / lock).touch()
                found = detect(self.root)["commands"]
                self.assertEqual([item["command"] for item in found], [f"{manager} run test"])
                (self.root / lock).unlink()

    def test_declared_manager_and_formatter_only_emit_evidence(self):
        self.manifest(packageManager="pnpm@9.0.0", scripts={"format": "PRIVATE_CONTENT"},
                      devDependencies={"prettier": "PRIVATE_CONTENT", "@biomejs/biome": "^2.0.0"})
        inventory = detect(self.root)
        facts = {(fact["kind"], fact["value"], fact["evidence"]) for fact in inventory["facts"]}
        self.assertIn(("package_manager_signal", "pnpm", "package.json:packageManager"), facts)
        self.assertIn(("formatter_signal", "prettier", "package.json:devDependencies.prettier"), facts)
        self.assertIn(("formatter_signal", "@biomejs/biome", "package.json:devDependencies.@biomejs/biome"), facts)
        self.assertEqual([item["command"] for item in inventory["commands"]], ["pnpm run format"])
        self.assertNotIn("PRIVATE_CONTENT", str(inventory))

    def test_invalid_declaration_suppresses_commands_even_with_lockfile(self):
        self.manifest(packageManager="npm@not-a-version", scripts={"test": "placeholder"})
        (self.root / "package-lock.json").touch()
        inventory = detect(self.root)
        self.assertEqual(inventory["commands"], [])
        self.assertTrue(inventory["conflicts"])

    def test_leading_zero_declaration_is_malformed(self):
        self.manifest(packageManager="npm@01.2.3", scripts={"test": "placeholder"})
        inventory = detect(self.root)
        self.assertEqual(inventory["commands"], [])
        self.assertTrue(any("packageManager" in message for message in inventory["conflicts"]))

    def test_empty_suffix_identifier_is_malformed(self):
        for declaration in ("npm@1.2.3-..", "npm@1.2.3+.."):
            with self.subTest(declaration=declaration):
                self.manifest(packageManager=declaration, scripts={"test": "placeholder"})
                inventory = detect(self.root)
                self.assertEqual(inventory["commands"], [])
                self.assertTrue(any("packageManager" in message for message in inventory["conflicts"]))

    def test_prerelease_and_build_declaration_is_valid(self):
        self.manifest(packageManager="npm@1.2.3-alpha.1+build.2", scripts={"test": "placeholder"})
        self.assertEqual([item["command"] for item in detect(self.root)["commands"]], ["npm run test"])

    def test_manager_conflict_is_reported_with_invalid_scripts(self):
        self.manifest(packageManager="pnpm@9.0.0", scripts=[])
        (self.root / "package-lock.json").touch()
        conflicts = detect(self.root)["conflicts"]
        self.assertIn("Conflicting Node.js package managers; choose manually.", conflicts)
        self.assertTrue(any("scripts" in message for message in conflicts))

    def test_duplicate_json_fields_are_an_explicit_conflict(self):
        (self.root / "package.json").write_text('{"scripts":{},"scripts":{}}')
        inventory = detect(self.root)
        self.assertEqual(inventory["commands"], [])
        self.assertTrue(inventory["conflicts"])

    def test_deeply_nested_manifest_is_an_explicit_conflict(self):
        (self.root / "package.json").write_text('{"a":' + "[" * 100_000 + "]" * 100_000 + "}")
        inventory = detect(self.root)
        self.assertEqual(inventory["commands"], [])
        self.assertIn("package.json is invalid, unreadable or exceeds the read limit.", inventory["conflicts"])

    def test_incomplete_manifest_does_not_guess(self):
        self.manifest(scripts={"test": "fixture"}, devDependencies={"prettier": None})
        inventory = detect(self.root)
        self.assertEqual(inventory["commands"], [])
        self.assertFalse(any(fact["kind"] == "formatter_signal" for fact in inventory["facts"]))
        self.assertTrue(any("manager" in message for message in inventory["limitations"]))
