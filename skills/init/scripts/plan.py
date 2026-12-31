"""Deterministic planning preview. Never writes to the target repository."""
from __future__ import annotations
import argparse
import json
from pathlib import Path

from contract import HOOKS, SCHEMA_VERSION, with_plan_hash
from detect import detect
from merge import LOCAL_IGNORE_RULES, plan_ignore_edit
from project_inventory import plan_ignore_status
from render import FORMAT_PATH, GUARD_PATH, render_format, render_guard, render_instructions, render_settings
from settings_policy import local_formatters


def _local_changes(action, results):
    """A tracked destination with uncommitted changes is never written by the plan."""
    if action["action"] not in ("propose_create", "propose_modify"):
        return action
    results.pop(action["path"], None)
    return {"action": "review", "path": action["path"],
            "reason": "The destination has uncommitted local changes; commit or discard them first."}


def plan(root: Path, hooks=()) -> dict:
    return plan_with_results(root, hooks)[0]


def plan_with_results(root: Path, hooks=()) -> tuple[dict, dict[str, bytes]]:
    """Return the plan and the final bytes of each proposed creation or modification."""
    results = {}
    inventory = detect(root)
    existing = set(inventory["existing_configuration"])
    actions = []
    candidates = ("CLAUDE.md", ".claude/settings.json", ".claude/rules/tests.md", ".gitignore",
                  *((GUARD_PATH,) if "guard" in hooks else ()),
                  *((FORMAT_PATH,) if "format" in hooks else ()))
    # The optional Git check is needed only when the target has relevant metadata.
    ignore_metadata = (".git", ".gitignore", ".claude/.gitignore", ".claude/rules/.gitignore")
    ignore_status = plan_ignore_status(root, (*candidates, *LOCAL_IGNORE_RULES)) if any(
        (root / path).exists() or (root / path).is_symlink() for path in ignore_metadata
    ) else (set(), set(), set())
    ignored, tracked, changed = (set(candidates), set(), set()) if ignore_status is None else ignore_status
    blocked = bool(inventory["conflicts"] or existing.intersection(
        {".claude/CLAUDE.md", "CLAUDE.local.md", "AGENTS.md"}
    ))
    if blocked or "CLAUDE.md" in ignored:
        actions.append({"action": "review", "path": "CLAUDE.md", "reason": "Existing instructions, ignore configuration or conflicts require manual review; no overwrite proposed."})
    elif "CLAUDE.md" in existing and not inventory["facts"]:
        actions.append({"action": "review", "path": "CLAUDE.md", "reason": "Existing instructions require manual review."})
    elif not inventory["facts"] and not inventory["commands"]:
        actions.append({"action": "skip", "path": "CLAUDE.md", "reason": "No evidence supports useful generation."})
    else:
        actions.extend(render_instructions(root, inventory, ignored, results))
        if not actions:
            actions.append({"action": "skip", "path": "CLAUDE.md", "reason": "No stack or script evidence."})
    formatters = local_formatters(inventory["facts"]) if "format" in hooks else []
    formatter = formatters[0] if len(formatters) == 1 else None
    settings_path = ".claude/settings.json"
    if settings_path in ignored:
        settings = {"action": "review", "path": settings_path, "reason": "The destination is ignored or ignore rules are unavailable."}
    else:
        settings = render_settings(root, inventory, blocked=blocked, hooks=hooks, formatter=formatter,
                                   results=results)
        if settings_path in changed:
            settings = _local_changes(settings, results)
    # Hook scripts come before the settings: each exists by the time its registration is published.
    if "guard" in hooks:
        actions.append(render_guard(root, settings, ignored, results))
    if "format" in hooks:
        actions.append(render_format(root, settings, formatters, ignored, results))
    actions.append(settings)
    if ".gitignore" in existing and any(fact["kind"] == "stack" for fact in inventory["facts"]):
        local_paths = {rule for rule in LOCAL_IGNORE_RULES if not rule.endswith("/")}
        local_directories = tuple(rule for rule in LOCAL_IGNORE_RULES if rule.endswith("/"))
        if any(path in local_paths or path.startswith(local_directories) for path in tracked):
            actions.append({"action": "review", "path": ".gitignore",
                            "reason": "Local artifacts are already tracked; ignore rules do not untrack them."})
        elif blocked or ".gitignore" in ignored:
            actions.append({"action": "review", "path": ".gitignore",
                            "reason": "Ignore rules require manual review."})
        else:
            actions.append(plan_ignore_edit(root, ignored, results))
    actions = [_local_changes(action, results) if action["path"] in changed else action for action in actions]
    if not hooks:
        actions.append({"action": "deferred", "path": ".claude/hooks/",
                        "reason": "No hooks requested; replan with --hooks guard, --hooks format or --hooks guard,format to propose them."})
    actions.append({"action": "deferred", "path": ".mcp.json", "reason": "MCP configuration is not generated in 0.1.0."})
    payload = {
        "schema_version": SCHEMA_VERSION,
        "mode": "dry-run",
        "apply_available": False,
        "inventory": inventory,
        "actions": actions,
    }
    # Omitted when empty, so plans without hooks keep their hash.
    if hooks:
        payload["hooks_requested"] = sorted(set(hooks))
    return with_plan_hash(payload), results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--dry-run", action="store_true", help="Default and only supported mode")
    parser.add_argument("--hooks", type=lambda value: value.split(","), default=(),
                        help=f"Comma-separated opt-in hooks: {', '.join(HOOKS)}")
    args = parser.parse_args()
    if set(args.hooks) - set(HOOKS):
        parser.error(f"--hooks: hooks_requested accepts only {', '.join(HOOKS)}")
    print(json.dumps(plan(args.root, args.hooks), ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
