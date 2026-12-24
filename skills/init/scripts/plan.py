"""Deterministic planning preview. Never writes to the target repository."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from contract import SCHEMA_VERSION, with_plan_hash
from detect import detect
from render import render_instructions, render_settings


def plan(root: Path) -> dict:
    inventory = detect(root)
    existing = set(inventory["existing_configuration"])
    actions = []
    blocked = bool(inventory["conflicts"] or existing.intersection(
        {"CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".gitignore"}
    ))
    if blocked:
        actions.append({"action": "review", "path": "CLAUDE.md", "reason": "Existing instructions, ignore configuration or conflicts require manual review; no overwrite proposed."})
    elif not inventory["facts"] and not inventory["commands"]:
        actions.append({"action": "skip", "path": "CLAUDE.md", "reason": "No evidence supports useful generation."})
    else:
        actions.extend(render_instructions(inventory))
        if not actions:
            actions.append({"action": "skip", "path": "CLAUDE.md", "reason": "No stack or script evidence."})
    actions.append(render_settings(inventory, blocked=blocked))
    for p in (".claude/hooks/", ".mcp.json"):
        actions.append({"action": "deferred", "path": p, "reason": "Not implemented in the read-only preview."})
    return with_plan_hash({
        "schema_version": SCHEMA_VERSION,
        "mode": "dry-run",
        "apply_available": False,
        "inventory": inventory,
        "actions": actions,
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--dry-run", action="store_true", help="Default and only supported mode")
    args = parser.parse_args()
    print(json.dumps(plan(args.root), ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
