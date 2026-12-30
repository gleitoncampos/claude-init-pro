"""Render reviewable instructions from the inventory, without target writes."""

import json
from pathlib import Path
from string import Template

from contract import create_action
from merge import is_empty_directory, plan_merge, read_editable
from settings_policy import hook_entries, node_settings

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
GUARD_PATH = ".claude/hooks/guard.py"
FORMAT_PATH = ".claude/hooks/format.py"
NO_FORMATTER = "No supported local formatter detected; format hook not proposed."
MULTIPLE_FORMATTERS = "Multiple supported local formatters detected; format hook not proposed."
TEST_DIRECTORIES = ("test", "tests")
TEST_EVIDENCE = {"package.json:scripts.test", "pyproject.toml:tool.pytest.ini_options", "pyproject.toml:tool.pytest",
                 "pytest.toml", ".pytest.toml", "pytest.ini", ".pytest.ini"}


def _create(path, content, results):
    if results is not None:
        results[path] = content.encode("utf-8")
    return create_action(path, content)


def _template(name, **values):
    return Template((TEMPLATES / name).read_text(encoding="utf-8")).substitute(values)


def render_instructions(root, inventory, ignored=(), results=None):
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

    if "CLAUDE.md" in inventory["existing_configuration"]:
        actions = [plan_merge(root, "CLAUDE.md", "managed_discovery", content, results)]
        if actions[0]["action"] == "review":
            return actions
    else:
        actions = [_create("CLAUDE.md", content, results)]
    sources = {fact["evidence"] for fact in facts if fact["kind"] == "project_signal"
               and fact["value"] == fact["evidence"]}
    scopes = [name for name in TEST_DIRECTORIES if name in sources]
    test_command = next((item for item in inventory["commands"]
                         if item["evidence"] in TEST_EVIDENCE), None)
    path = ".claude/rules/tests.md"
    if scopes and test_command:
        rule = _template(
            "tests-rule.md.tmpl",
            paths="\n".join(f'  - "{name}/**"' for name in scopes),
            sources=", ".join(f"`{name}`" for name in scopes),
            command=test_command["command"],
            evidence=test_command["evidence"],
        )
        if path in ignored:
            actions.append({"action": "review", "path": path,
                            "reason": "The destination is ignored; review it locally."})
        elif ".claude/rules" in inventory["existing_configuration"]:
            try:
                empty = is_empty_directory(root, ".claude/rules")
            except (OSError, ValueError):
                empty = False
            if empty:
                actions.append(_create(path, rule, results))
            else:
                try:
                    same = read_editable(root, path) == rule.encode("utf-8")
                except (OSError, ValueError):
                    same = False
                actions.append({"action": "skip" if same else "review", "path": path,
                                "reason": "The existing rule already matches the proposal." if same
                                else "Existing rules require manual review."})
        else:
            actions.append(_create(path, rule, results))
    return actions


def render_settings(root, inventory, *, blocked=False, hooks=(), formatter=None, results=None):
    path = ".claude/settings.json"
    existing = inventory["existing_configuration"]
    if ".claude/settings.local.json" in existing:
        return {"action": "review", "path": path, "reason": "Existing settings require manual review."}
    if blocked:
        if path in existing:
            return {"action": "review", "path": path, "reason": "Existing settings require manual review."}
        return {"action": "deferred", "path": path,
                "reason": "Existing instructions, ignore configuration or conflicts block a settings proposal; "
                          "manual review required."}
    content = node_settings(inventory["facts"])
    entries = hook_entries(hooks, formatter)
    if entries:
        if path in existing:
            return {"action": "review", "path": path,
                    "reason": "Existing settings require manual review before registering hooks."}
        settings = json.loads(content) if content is not None else {}
        settings["hooks"] = entries
        return _create(path, json.dumps(settings, indent=2) + "\n", results)
    if content is not None:
        if path in existing:
            return plan_merge(root, path, "add_policy_rules", content, results)
        return _create(path, content, results)
    if path in existing:
        return {"action": "review", "path": path, "reason": "Existing settings require manual review."}
    return {"action": "deferred", "path": path,
            "reason": "No unambiguous Node.js evidence supports a settings proposal."}


def _render_hook(root, settings, path, label, ignored, results):
    """Propose a hook script only together with the settings that register it."""
    if path in ignored:
        return {"action": "review", "path": path, "reason": "The destination is ignored; review it locally."}
    content = (TEMPLATES / "hooks" / path.rsplit("/", 1)[1]).read_text(encoding="utf-8")
    try:
        same = read_editable(root, path) == content.encode("utf-8")
    except FileNotFoundError:
        same = None
    except (OSError, ValueError):
        same = False
    if same is not None:
        return {"action": "skip" if same else "review", "path": path,
                "reason": f"The existing {label} already matches the proposal." if same
                else f"An existing {label} script requires manual review."}
    if settings["action"] != "propose_create":
        return {"action": "deferred", "path": path,
                "reason": f"The {label} is created only together with the settings that register it."}
    return _create(path, content, results)


def render_guard(root, settings, ignored=(), results=None):
    return _render_hook(root, settings, GUARD_PATH, "guard", ignored, results)


def render_format(root, settings, formatters, ignored=(), results=None):
    """Propose the format hook only for exactly one supported local formatter."""
    if len(formatters) != 1:
        return {"action": "deferred", "path": FORMAT_PATH,
                "reason": MULTIPLE_FORMATTERS if formatters else NO_FORMATTER}
    return _render_hook(root, settings, FORMAT_PATH, "format hook", ignored, results)
