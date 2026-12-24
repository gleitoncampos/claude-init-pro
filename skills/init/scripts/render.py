"""Render reviewable instructions from the inventory, without target writes."""

import difflib
from pathlib import Path
from string import Template

from settings_policy import node_settings

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
TEST_DIRECTORIES = ("test", "tests")


def _template(name, **values):
    return Template((TEMPLATES / name).read_text(encoding="utf-8")).substitute(values)


def _create(path, content):
    diff = "".join(difflib.unified_diff(
        [], content.splitlines(keepends=True), fromfile="/dev/null", tofile=path
    ))
    return {"action": "propose_create", "path": path, "diff": diff}


def render_instructions(inventory):
    facts = inventory["facts"]
    stack = [f'- {fact["value"]} (source: `{fact["evidence"]}`)'
             for fact in facts if fact["kind"] == "stack"]
    commands = [
        f'- `{item["command"]}` (source: `{item["evidence"]}`; review before running)'
        for item in inventory["commands"]
    ]
    if not stack and not commands:
        return []

    content = _template(
        "CLAUDE.md.tmpl",
        stack="\n".join(stack) or "- Not determined.",
        commands="\n".join(commands) or "- No command proposed.",
    )
    if len(content.splitlines()) > 200:
        return [{"action": "review", "path": "CLAUDE.md",
                 "reason": "The generated instructions exceed the 200-line limit."}]

    actions = [_create("CLAUDE.md", content)]
    if ".claude/rules" in inventory["existing_configuration"]:
        actions.append({"action": "review", "path": ".claude/rules",
                        "reason": "Existing rules require manual review."})
        return actions

    sources = {fact["evidence"] for fact in facts if fact["kind"] == "project_signal"
               and fact["value"] == fact["evidence"]}
    scopes = [name for name in TEST_DIRECTORIES if name in sources]
    test_command = next((item for item in inventory["commands"]
                         if item["evidence"] == "package.json:scripts.test"), None)
    if scopes and test_command:
        actions.append(_create(".claude/rules/tests.md", _template(
            "tests-rule.md.tmpl",
            paths="\n".join(f'  - "{name}/**"' for name in scopes),
            sources=", ".join(f"`{name}`" for name in scopes),
            command=test_command["command"],
            evidence=test_command["evidence"],
        )))
    return actions


def render_settings(inventory, *, blocked=False):
    path = ".claude/settings.json"
    existing = inventory["existing_configuration"]
    if path in existing or ".claude/settings.local.json" in existing:
        return {"action": "review", "path": path, "reason": "Existing settings require manual review."}
    if blocked:
        return {"action": "deferred", "path": path,
                "reason": "Existing instructions, ignore configuration or conflicts block a settings proposal."}
    content = node_settings(inventory["facts"])
    if content is not None:
        return _create(path, content)
    return {"action": "deferred", "path": path,
            "reason": "No unambiguous Node.js evidence supports a settings proposal."}
