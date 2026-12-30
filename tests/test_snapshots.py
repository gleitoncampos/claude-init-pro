"""Plan snapshots per fixture. UPDATE_SNAPSHOTS=1 rewrites them; otherwise they are compared."""

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "skills/init/scripts"))
from plan import plan

FIXTURES = BASE / "tests/fixtures"
SNAPSHOTS = BASE / "tests/snapshots"
NAMES = ("node-app", "node-formatter", "python-api", "python-uv", "python-poetry", "python-pip",
         "python-invalid-toml", "python-conflict", "generic", "agents-only", "configured", "empty",
         "secret-trap")


def snapshot(name):
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary).resolve() / name
        shutil.copytree(FIXTURES / name, root, symlinks=True)
        # Git cannot track an empty directory; the placeholder is not part of the fixture.
        (root / ".keep").unlink(missing_ok=True)
        text = json.dumps(plan(root), sort_keys=True, indent=2) + "\n"
        return text.replace(str(root), "<ROOT>")


class SnapshotTests(unittest.TestCase):
    def test_every_fixture_has_a_snapshot(self):
        self.assertEqual(sorted(path.name for path in FIXTURES.iterdir()), sorted(NAMES))

    def test_plans_match_snapshots(self):
        update = os.environ.get("UPDATE_SNAPSHOTS") == "1"
        for name in NAMES:
            with self.subTest(fixture=name):
                actual = snapshot(name)
                path = SNAPSHOTS / f"{name}.plan.json"
                if update:
                    SNAPSHOTS.mkdir(exist_ok=True)
                    path.write_text(actual, encoding="utf-8")
                self.assertEqual(actual, path.read_text(encoding="utf-8"),
                                 f"Snapshot drift for {name}; rerun with UPDATE_SNAPSHOTS=1 and review")


if __name__ == "__main__":
    unittest.main()
