"""Deterministic planning preview. Never writes to the target repository."""
from __future__ import annotations
import argparse
import difflib
import hashlib
import json
from pathlib import Path
from string import Template
from detect import detect


def plan(root: Path) -> dict:
    inventory = detect(root)
    existing = set(inventory["existing_configuration"])
    actions = []
    if inventory["conflicts"] or existing.intersection({"CLAUDE.md", ".claude/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", ".gitignore"}):
        actions.append({"action": "review", "path": "CLAUDE.md", "reason": "Existing instructions, ignore configuration or conflicts require manual review; no overwrite proposed."})
    elif not inventory["facts"] and not inventory["commands"]:
        actions.append({"action": "skip", "path": "CLAUDE.md", "reason": "No evidence supports useful generation."})
    else:
        stack = [f'- {f["value"]} (source: `{f["evidence"]}`)' for f in inventory["facts"] if f["kind"] == "stack"]
        commands = [f'- `{c["command"]}` (source: `{c["evidence"]}`; review before running)' for c in inventory["commands"]]
        if not stack and not commands:
            actions.append({"action": "skip", "path": "CLAUDE.md", "reason": "No stack or script evidence."})
        else:
            template = Path(__file__).resolve().parent.parent / "templates" / "CLAUDE.md.tmpl"
            content = Template(template.read_text(encoding="utf-8")).substitute(stack="\n".join(stack) or "- Not determined.", commands="\n".join(commands) or "- No command proposed.")
            diff = "".join(difflib.unified_diff([], content.splitlines(keepends=True), fromfile="/dev/null", tofile="CLAUDE.md"))
            actions.append({"action": "propose_create", "path": "CLAUDE.md", "diff": diff})
    for p in (".claude/settings.json", ".claude/rules/", ".claude/hooks/", ".mcp.json"):
        actions.append({"action": "deferred", "path": p, "reason": "Not implemented in the read-only preview."})
    result = {"schema_version": 1, "mode": "dry-run", "apply_available": False, "inventory": inventory, "actions": actions}
    result["plan_sha256"] = hashlib.sha256(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--dry-run", action="store_true", help="Default and only supported mode")
    args = parser.parse_args()
    print(json.dumps(plan(args.root), ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
