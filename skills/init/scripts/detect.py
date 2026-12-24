"""Bounded, read-only discovery of known root-level signals. No target code execution."""
from __future__ import annotations
import argparse
import json
import os
import stat
import tomllib
from pathlib import Path

from contract import SCHEMA_VERSION, validate_inventory

MAX_BYTES = 512 * 1024
LOCKS = {"pnpm-lock.yaml": "pnpm", "yarn.lock": "yarn", "package-lock.json": "npm", "bun.lock": "bun", "bun.lockb": "bun", "uv.lock": "uv", "poetry.lock": "poetry", "Pipfile.lock": "pipenv"}
KNOWN_SCRIPTS = ("build", "dev", "test", "lint", "format", "typecheck")
CONFIGS = ("CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".claude/settings.json", ".claude/settings.local.json", ".claude/rules", ".claude/skills", ".claude/agents", ".claude/commands", ".mcp.json", ".gitignore")


def safe_path(root: Path, relative: str) -> Path | None:
    """Never follow symlink components. Only called with program-owned relative paths."""
    path = root
    for part in Path(relative).parts:
        path /= part
        if path.is_symlink():
            return None
    return path


def present(root: Path, relative: str) -> bool:
    path = safe_path(root, relative)
    return path is not None and path.exists()


def load(root: Path, relative: str, parser):
    path = safe_path(root, relative)
    if path is None or not path.is_file():
        return None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as handle:
            if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                return None
            data = handle.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return None
        value = parser(data.decode("utf-8"))
        return value if isinstance(value, dict) else None
    except (OSError, ValueError, UnicodeError):
        return None


def detect(root: Path) -> dict:
    root = root.resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Target must be a directory")
    facts, conflicts, commands = [], [], []
    def fact(kind, value, evidence):
        facts.append({"kind": kind, "value": value, "evidence": evidence, "confidence": "declared"})
    configs = [p for p in CONFIGS if present(root, p)]
    unsafe = [p for p in CONFIGS if safe_path(root, p) is None]
    if unsafe:
        conflicts.append("Known configuration path contains a symlink; manual review required.")
    locks = {p: m for p, m in LOCKS.items() if present(root, p)}
    for p, m in locks.items():
        fact("package_manager_signal", m, p)
    node = load(root, "package.json", json.loads)
    if present(root, "package.json"):
        fact("stack", "Node.js", "package.json")
        if node is None:
            conflicts.append("package.json is invalid, unreadable or exceeds the read limit.")
    if node is not None:
        managers = {m for m in locks.values() if m in {"npm", "pnpm", "yarn", "bun"}}
        declared = node.get("packageManager")
        if isinstance(declared, str) and declared.split("@", 1)[0] in {"npm", "pnpm", "yarn", "bun"}:
            managers.add(declared.split("@", 1)[0])
        if len(managers) > 1:
            conflicts.append("Conflicting Node.js package managers; choose manually.")
        if len(managers) == 1 and isinstance(node.get("scripts"), dict):
            manager = next(iter(managers))
            for name in KNOWN_SCRIPTS:
                if isinstance(node["scripts"].get(name), str) and node["scripts"][name].strip():
                    commands.append({"command": f"{manager} run {name}", "evidence": f"package.json:scripts.{name}", "execution_review_required": True})
    if present(root, "pyproject.toml"):
        fact("stack", "Python", "pyproject.toml")
        if load(root, "pyproject.toml", tomllib.loads) is None:
            conflicts.append("pyproject.toml is invalid, unreadable or exceeds the read limit.")
    for p, stack in [("go.mod", "Go"), ("Cargo.toml", "Rust"), ("pom.xml", "Java")]:
        if present(root, p):
            fact("stack", stack, p)
    for p in (".github/workflows", ".gitlab-ci.yml", "Dockerfile", "infra", "terraform", "pnpm-workspace.yaml"):
        if present(root, p):
            fact("project_signal", p, p)
    if "AGENTS.md" in configs:
        conflicts.append("AGENTS.md exists; preserve project instruction precedence and choose a strategy manually.")
    if ".mcp.json" in configs:
        conflicts.append("Existing MCP configuration requires manual secret-safe review; contents not read.")
    sensitive = [p for p in (".env", ".env.local", ".env.production", ".env.development", ".aws", "terraform.tfstate") if present(root, p)]
    inventory = {"schema_version": SCHEMA_VERSION, "facts": facts, "commands": commands, "existing_configuration": configs, "sensitive_path_presence": sensitive, "conflicts": conflicts, "limitations": ["Root-level known signals only; recursive inventory, gitignore and tracked-file inspection are not implemented.", "No raw script bodies, secret files or existing Claude/MCP settings are read.", "No target code is executed. A proposed package script can execute untrusted code if later run; review it first."]}

    validate_inventory(inventory)
    return inventory


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--filesystem", action="store_true", help="Return the bounded filesystem and Git report")
    args = parser.parse_args()
    if args.filesystem:
        from project_inventory import inspect_project
        print(json.dumps(inspect_project(args.root), indent=2, sort_keys=True))
    else:
        print(json.dumps(detect(args.root), ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
