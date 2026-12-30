"""The suite runs without network or model calls.

Importing this module blocks name resolution and socket connections for every test that
`unittest discover` runs in the same process. Scripts run as subprocesses are covered by the
static scan below.
"""

import ast
from pathlib import Path
import socket
import unittest

BASE = Path(__file__).resolve().parents[1]
BLOCKED = "network disabled in tests"
NETWORK_MODULES = {"socket", "ssl", "http", "urllib", "ftplib", "smtplib", "requests", "httpx",
                   "aiohttp", "anthropic", "openai"}


def refuse(*args, **kwargs):
    raise OSError(BLOCKED)


socket.socket.connect = refuse
socket.socket.connect_ex = refuse
socket.getaddrinfo = refuse


def imported_modules(path):
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            yield node.module.split(".")[0]


class OfflineTests(unittest.TestCase):
    def test_connections_are_refused(self):
        with self.assertRaisesRegex(OSError, BLOCKED):
            socket.create_connection(("example.com", 443), timeout=1)
        with socket.socket() as sock, self.assertRaisesRegex(OSError, BLOCKED):
            sock.connect(("127.0.0.1", 9))

    def test_shipped_scripts_import_no_network_module(self):
        scripts = sorted((BASE / "skills").rglob("*.py"))
        self.assertTrue(scripts)
        for path in scripts:
            with self.subTest(script=str(path.relative_to(BASE))):
                self.assertEqual(set(imported_modules(path)) & NETWORK_MODULES, set())


if __name__ == "__main__":
    unittest.main()
