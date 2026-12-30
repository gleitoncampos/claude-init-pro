import hashlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from project_inventory import inspect_project


class ProjectInventoryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True)

    def write_index(self, paths):
        """Write a version 2 index by hand: git refuses to stage traversal paths."""
        body = b""
        for path in paths:
            name = path.encode()
            entry = (struct.pack(">10I", 0, 0, 0, 0, 0, 0, 0o100644, 0, 0, 0)
                     + hashlib.sha1(b"blob 0\0").digest() + struct.pack(">H", len(name)) + name)
            body += entry + b"\0" * (8 - len(entry) % 8)
        data = b"DIRC" + struct.pack(">II", 2, len(paths)) + body
        (self.root / ".git/index").write_bytes(data + hashlib.sha1(data).digest())

    def test_nested_ignore_and_negation_with_no_repository(self):
        (self.root / ".gitignore").write_text("*.log\n!needed.log\ncache/\nzignored.txt\n")
        (self.root / "junk.log").touch()
        (self.root / "needed.log").touch()
        (self.root / "zignored.txt").touch()
        (self.root / "cache").mkdir()
        (self.root / "cache" / "data").touch()
        (self.root / "src").mkdir()
        (self.root / "src" / ".gitignore").write_text("private.txt\n")
        (self.root / "src" / "private.txt").touch()
        (self.root / "src" / "olá.js").touch()
        actual = inspect_project(self.root)
        self.assertEqual(actual["git"]["state"], "not_repository")
        self.assertEqual(actual["files"], [".gitignore", "needed.log", "src/.gitignore", "src/olá.js"])

    def test_tracks_ignored_and_sensitive_index_paths_without_values(self):
        self.git("init", "--template=")
        (self.root / "normal").touch()
        (self.root / ".env").write_text("FIXTURE_SECRET=hidden\n")
        self.git("add", "normal", ".env")
        (self.root / ".gitignore").write_text("normal\n.env\nlocal.txt\n")
        (self.root / "local.txt").touch()
        actual = inspect_project(self.root)
        self.assertEqual(actual["git"]["tracked_sensitive"], [".env"])
        self.assertIn("normal", actual["files"])
        self.assertNotIn("local.txt", actual["files"])
        self.assertNotIn("FIXTURE_SECRET", str(actual))
        self.assertEqual(actual["git"]["state"], "changes_detected")

    def test_tracked_changes_checked_with_metadata(self):
        self.git("init", "--template=")
        (self.root / "tracked").write_text("fixture\n")
        self.git("add", "tracked")
        self.git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.invalid", "commit", "-qm", "Fixture")
        self.assertEqual(inspect_project(self.root)["git"]["state"], "unknown")
        (self.root / "tracked").write_text("changed size\n")
        self.assertEqual(inspect_project(self.root)["git"]["state"], "changes_detected")

    def test_symlink_ignore_is_incomplete(self):
        (self.root / ".gitignore").symlink_to("missing")
        actual = inspect_project(self.root)
        self.assertTrue(actual["incomplete"])
        self.assertIn({"path": ".", "reason": "ignore_unavailable"}, actual["notices"])

    def test_traversal_index_entries_are_unsupported(self):
        self.git("init", "--template=")
        (self.root / "tracked").touch()
        self.write_index(["tracked"])
        self.assertEqual(inspect_project(self.root)["git"]["state"], "unknown")
        for path in ("../escape", "a/../b", "./tracked", "a//b"):
            with self.subTest(path=path):
                self.write_index(["tracked", path])
                self.assertEqual(inspect_project(self.root)["git"]["state"], "unsupported")

    def test_linked_metadata_is_explicitly_unsupported(self):
        (self.root / ".git").write_text("gitdir: /outside\n")
        self.assertEqual(inspect_project(self.root)["git"]["state"], "unsupported")
