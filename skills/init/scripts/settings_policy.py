"""Static, review-required settings for projects with Node.js evidence and opt-in hooks."""

import json
from typing import Sequence

ASK = ("Bash(git push *)",)
DENY = (
    "Read(./.env)",
    "Read(./.env.*)",
    "Edit(./.env)",
    "Edit(./.env.*)",
    "Bash(rm -rf *)",
    "Bash(rm -fr *)",
    "Bash(rm -r -f *)",
    "Bash(rm -f -r *)",
    "Bash(git push --force *)",
    "Bash(git push -f *)",
    "Bash(git push --force-with-lease*)",
    "Bash(git push * --force*)",
    "Bash(git push * -f)",
    "Bash(git push * -f *)",
    "Bash(git push * +*)",
    "Bash(git reset --hard *)",
)
MANAGER_ASK = {
    "npm": "Bash(npm install *)",
    "pnpm": "Bash(pnpm add *)",
    "yarn": "Bash(yarn add *)",
    "bun": "Bash(bun add *)",
}

GUARD_ENTRY = {
    "matcher": "Edit|Write|MultiEdit|NotebookEdit|Bash",
    "hooks": [{"type": "command", "command": "python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/guard.py",
               "timeout": 5}],
}


# Declared formatter_signal value -> argument of the format hook. "format" (a package script) is not one.
FORMATTERS = {"prettier": "prettier", "@biomejs/biome": "biome", "ruff": "ruff"}


def local_formatters(facts) -> list:
    """Return the distinct format hook arguments supported by the declared formatters."""
    return sorted({FORMATTERS[fact["value"]] for fact in facts
                   if fact["kind"] == "formatter_signal" and fact["value"] in FORMATTERS})


def hook_entries(hooks: Sequence[str], formatter: str | None = None) -> dict:
    """Return the value of the settings "hooks" key for the requested hooks.

    The format hook is registered only with exactly one supported formatter."""
    entries = {"PreToolUse": [GUARD_ENTRY]} if "guard" in hooks else {}
    if "format" in hooks and formatter in FORMATTERS.values():
        command = f"python3 \"$CLAUDE_PROJECT_DIR\"/.claude/hooks/format.py {formatter}"
        entries["PostToolUse"] = [{"matcher": "Edit|Write|MultiEdit",
                                   "hooks": [{"type": "command", "command": command, "timeout": 30}]}]
    return entries


def node_settings(facts):
    node = any(fact["kind"] == "stack" and fact["value"] == "Node.js" for fact in facts)
    if not node:
        return None
    managers = {fact["value"] for fact in facts if fact["kind"] == "package_manager_signal"
                and fact["value"] in MANAGER_ASK}
    ask = list(ASK)
    if len(managers) == 1:
        ask.append(MANAGER_ASK[next(iter(managers))])
    settings = {"permissions": {"allow": [], "ask": ask, "deny": list(DENY)}}
    return json.dumps(settings, indent=2) + "\n"
