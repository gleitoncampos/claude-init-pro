"""Static, review-required settings for projects with Node.js evidence."""

import json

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
