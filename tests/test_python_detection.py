import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from detect import detect
from plan import plan

FIX = BASE / "tests/fixtures"
INVALID = "pyproject.toml is invalid, unreadable or exceeds the read limit."
CONFLICT = "Conflicting Python package managers; choose manually."


def commands(root):
    return [item["command"] for item in detect(root)["commands"]]


class PythonDetectionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()

    def write(self, path, text=""):
        (self.root / path).write_text(text)

    def test_uv_fixture_commands(self):
        inv = detect(FIX / "python-uv")
        self.assertEqual([c["command"] for c in inv["commands"]],
                         ["uv run pytest", "uv run ruff check .", "uv run ruff format ."])
        self.assertIn({"kind": "formatter_signal", "value": "ruff", "evidence": "pyproject.toml:tool.ruff",
                       "confidence": "declared"}, inv["facts"])

    def test_poetry_and_pip_fixtures(self):
        self.assertEqual(commands(FIX / "python-poetry"), ["poetry run pytest"])
        self.assertEqual(commands(FIX / "python-pip"), ["pytest"])

    def test_python_stack_without_pyproject(self):
        self.assertIn({"kind": "stack", "value": "Python", "evidence": "requirements.txt",
                       "confidence": "declared"}, detect(FIX / "python-pip")["facts"])
        claude = plan(FIX / "python-pip")["actions"][0]["diff"]
        self.assertIn("- Python (source: `requirements.txt`)", claude)
        self.assertNotIn("Not determined.", claude)

    def test_stack_evidence_follows_declared_order(self):
        order = ["requirements.txt", "Pipfile.lock", "pytest.ini", "uv.lock", "poetry.lock"]
        for path in reversed(order):
            self.write(path)
            stack = [f["evidence"] for f in detect(self.root)["facts"] if f["kind"] == "stack"]
            self.assertEqual(stack, [path])

    def test_tool_tables_and_requirements_declare_managers(self):
        for path, body, manager, evidence in (
            ("pyproject.toml", "[tool.uv]\n", "uv", "pyproject.toml:tool.uv"),
            ("pyproject.toml", "[tool.poetry]\n", "poetry", "pyproject.toml:tool.poetry"),
            ("requirements.txt", "", "pip", "requirements.txt"),
        ):
            with self.subTest(manager=manager), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / path).write_text(body)
                self.assertIn((manager, evidence),
                              [(f["value"], f["evidence"]) for f in detect(Path(tmp))["facts"]])

    def test_ruff_toml_without_manager_has_no_prefix(self):
        self.write("ruff.toml")
        self.assertEqual(commands(self.root), ["ruff check .", "ruff format ."])

    def test_dedicated_config_file_is_the_cited_evidence(self):
        self.write("pyproject.toml", "[tool.pytest.ini_options]\n[tool.ruff]\n")
        self.write("pytest.ini")
        self.write("ruff.toml")
        self.assertEqual([c["evidence"] for c in detect(self.root)["commands"]],
                         ["pytest.ini", "ruff.toml", "ruff.toml"])

    def test_hidden_and_native_config_files_follow_tool_precedence(self):
        self.write("pyproject.toml", "[tool.pytest]\n[tool.ruff]\n")
        self.assertEqual([c["evidence"] for c in detect(self.root)["commands"]],
                         ["pyproject.toml:tool.pytest", "pyproject.toml:tool.ruff",
                          "pyproject.toml:tool.ruff"])
        for path in (".pytest.ini", "pytest.ini", ".pytest.toml", "pytest.toml"):
            self.write(path)
            self.assertEqual(detect(self.root)["commands"][0]["evidence"], path)
        for path in ("ruff.toml", ".ruff.toml"):
            self.write(path)
            self.assertEqual(detect(self.root)["commands"][1]["evidence"], path)

    def test_pytest_toml_declares_python_stack(self):
        self.write("pytest.toml")
        self.assertIn({"kind": "stack", "value": "Python", "evidence": "pytest.toml",
                       "confidence": "declared"}, detect(self.root)["facts"])
        self.assertEqual(commands(self.root), ["pytest"])

    def test_conflicting_python_managers(self):
        inv = detect(FIX / "python-conflict")
        self.assertEqual(inv["commands"], [])
        self.assertIn(CONFLICT, inv["conflicts"])

    def test_pipenv_proposes_no_commands(self):
        self.write("Pipfile.lock")
        self.write("pytest.ini")
        inv = detect(self.root)
        self.assertEqual(inv["commands"], [])
        self.assertIn("pipenv commands are not proposed", inv["limitations"])

    def test_python_invalid_manifests_become_conflicts(self):
        self.write("pytest.ini")
        nested_array = b"a = " + b"[" * 5000 + b"]" * 5000
        nested_table = b"a = " + b"{a=" * 5000 + b"1" + b"}" * 5000
        for body in (b"[tool\n", b"a = 1\na = 2\n", b"\xff\xfe", b"x" * (512 * 1024 + 1),
                     nested_array, nested_table):
            with self.subTest(body=body[:12]):
                (self.root / "pyproject.toml").write_bytes(body)
                inv = detect(self.root)
                self.assertEqual(inv["commands"], [])
                self.assertIn(INVALID, inv["conflicts"])
        self.assertIn(INVALID, detect(FIX / "python-invalid-toml")["conflicts"])

    def test_unexpected_tool_shapes_do_not_raise(self):
        for body in ("tool = 1\n", "[tool]\npytest = 1\n"):
            with self.subTest(body=body):
                self.write("pyproject.toml", body)
                self.assertEqual(commands(self.root), [])

    def test_generic_fixture_has_no_invented_commands(self):
        self.assertEqual(detect(FIX / "generic")["commands"], [])
        self.assertEqual(plan(FIX / "generic")["actions"][0]["action"], "skip")

    def test_python_tests_rule_uses_pytest(self):
        rule = next(a for a in plan(FIX / "python-uv")["actions"] if a["path"] == ".claude/rules/tests.md")
        self.assertIn("uv run pytest", rule["diff"])

    def test_every_pytest_config_feeds_the_tests_rule(self):
        (self.root / "tests").mkdir()
        for path, body in (("pyproject.toml", "[tool.pytest]\n"), (".pytest.ini", ""),
                           (".pytest.toml", ""), ("pytest.toml", "")):
            with self.subTest(path=path):
                self.write(path, body)
                actions = {a["path"]: a["action"] for a in plan(self.root)["actions"]}
                self.assertEqual(actions.get(".claude/rules/tests.md"), "propose_create")

    def test_secret_values_never_read(self):
        shutil.copytree(FIX / "python-uv", self.root, dirs_exist_ok=True)
        self.write(".env", "SECRET_TRAP_VALUE_9f2c")
        self.assertNotIn("SECRET_TRAP_VALUE_9f2c", json.dumps(plan(self.root)))


if __name__ == "__main__":
    unittest.main()
