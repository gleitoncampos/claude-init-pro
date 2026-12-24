"""Extract declared Node.js signals without interpreting or running scripts."""

import json
import re

MANAGERS = {"npm", "pnpm", "yarn", "bun"}
DECLARATION = re.compile(
    r"(npm|pnpm|yarn|bun)@(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)(?:-[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?(?:\+[0-9A-Za-z-]+(?:\.[0-9A-Za-z-]+)*)?"
)
KNOWN_SCRIPTS = ("build", "dev", "test", "lint", "format", "typecheck")
FORMATTERS = ("prettier", "@biomejs/biome")


def parse_package(text):
    def unique_fields(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate manifest field")
            result[key] = value
        return result

    return json.loads(text, object_pairs_hook=unique_fields)


def node_signals(manifest, lock_managers, fact, conflicts, limitations):
    managers = MANAGERS.intersection(lock_managers)
    declaration_valid = True
    if "packageManager" in manifest:
        declared = manifest["packageManager"]
        match = DECLARATION.fullmatch(declared) if isinstance(declared, str) else None
        if match is None:
            declaration_valid = False
            conflicts.append("package.json packageManager is unsupported or malformed; choose manually.")
        else:
            manager = match[1]
            managers.add(manager)
            fact("package_manager_signal", manager, "package.json:packageManager")

    for field in ("dependencies", "devDependencies"):
        dependencies = manifest.get(field)
        if not isinstance(dependencies, dict):
            continue
        for name in FORMATTERS:
            version = dependencies.get(name)
            if isinstance(version, str) and version.strip():
                fact("formatter_signal", name, f"package.json:{field}.{name}")

    if len(managers) > 1:
        conflicts.append("Conflicting Node.js package managers; choose manually.")
    scripts = manifest.get("scripts", {})
    if not isinstance(scripts, dict):
        conflicts.append("package.json scripts is not an object; commands require manual review.")
        return []
    names = [name for name in KNOWN_SCRIPTS
             if isinstance(scripts.get(name), str) and scripts[name].strip()]
    if "format" in names:
        fact("formatter_signal", "format", "package.json:scripts.format")
    if not managers and declaration_valid and names:
        limitations.append("No Node.js package manager evidence; script commands were omitted.")
    if not declaration_valid or len(managers) != 1:
        return []

    manager = next(iter(managers))
    return [
        {
            "command": f"{manager} run {name}",
            "evidence": f"package.json:scripts.{name}",
            "execution_review_required": True,
        }
        for name in names
    ]
