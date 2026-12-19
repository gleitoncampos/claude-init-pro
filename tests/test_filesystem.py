import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from filesystem import ScanLimits, scan_filesystem


class FilesystemTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_walk_is_sorted_and_preserves_real_filenames(self):
        (self.root / "z.js").touch()
        (self.root / "app").mkdir()
        (self.root / "app" / "olá mundo.js").touch()
        result = scan_filesystem(self.root)
        self.assertEqual(result.files, ["app/olá mundo.js", "z.js"])
        self.assertEqual(result.notices, [])

    def test_reports_sensitive_presence_and_skips_vendor(self):
        (self.root / ".env.local").write_text("fixture value")
        (self.root / ".aws").mkdir()
        (self.root / ".aws" / "credentials").touch()
        (self.root / "node_modules").mkdir()
        (self.root / "node_modules" / "library.js").touch()
        result = scan_filesystem(self.root)
        self.assertEqual(result.files, [])
        self.assertEqual([(notice.path, notice.reason) for notice in result.notices],
                         [(".aws", "sensitive"), (".env.local", "sensitive"), ("node_modules", "excluded")])

    def test_broken_symlink_is_reported_without_following(self):
        (self.root / "broken").symlink_to("missing")
        (self.root / "ordinary").mkdir()
        (self.root / "alias").symlink_to("ordinary", target_is_directory=True)
        result = scan_filesystem(self.root)
        self.assertEqual(result.files, [])
        self.assertEqual([(notice.path, notice.reason) for notice in result.notices],
                         [("alias", "symlink"), ("broken", "symlink")])

    def test_depth_and_size_budget(self):
        (self.root / "nested").mkdir()
        (self.root / "nested" / "index.js").touch()
        (self.root / "large").write_bytes(b"123")
        result = scan_filesystem(self.root, ScanLimits(depth=0, file_bytes=2))
        self.assertEqual(result.files, [])
        self.assertEqual([(notice.path, notice.reason) for notice in result.notices],
                         [("large", "file_size_limit"), ("nested", "depth_limit")])

    def test_overfull_directory_omits_arbitrary_subset(self):
        (self.root / "z").touch()
        (self.root / "a").touch()
        result = scan_filesystem(self.root, ScanLimits(entries=1))
        self.assertEqual(result.files, [])
        self.assertEqual([(notice.path, notice.reason) for notice in result.notices], [(".", "entry_limit")])

    def test_empty_and_invalid_root_are_distinct(self):
        self.assertEqual(scan_filesystem(self.root).notices, [])
        with self.assertRaises(ValueError):
            scan_filesystem(self.root / "missing")

    def test_symlink_cannot_be_the_final_root_component(self):
        (self.root / "ordinary").mkdir()
        (self.root / "alias").symlink_to("ordinary", target_is_directory=True)
        with self.assertRaises(ValueError):
            scan_filesystem(self.root / "alias")

    def test_denied_directory_is_reported(self):
        real_open = os.open
        (self.root / "denied").mkdir()

        def open_path(name, *args, **kwargs):
            if name == "denied":
                raise PermissionError
            return real_open(name, *args, **kwargs)

        with patch("filesystem.os.open", side_effect=open_path):
            result = scan_filesystem(self.root)
        self.assertEqual([(notice.path, notice.reason) for notice in result.notices],
                         [("denied", "unreadable")])
