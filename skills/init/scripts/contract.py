"""Runtime contract for version 1 of the read-only inventory and plan."""

import difflib
import hashlib
import json
import re

SCHEMA_VERSION = 1
HOOKS = ("format", "guard")
PATH_PART = re.compile(r"[A-Za-z0-9_.-]+\Z")
SELECTOR = re.compile(r"(?:[A-Za-z0-9_-]+|@[A-Za-z0-9_-]+/[A-Za-z0-9_-]+)(?:\.(?:[A-Za-z0-9_-]+|@[A-Za-z0-9_-]+/[A-Za-z0-9_-]+))*\Z")
SHA256 = re.compile(r"[0-9a-f]{64}\Z")


def canonical_bytes(document: dict) -> bytes:
    """Encode JSON without insignificant whitespace, preserving array order."""
    return json.dumps(
        document, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode("utf-8")


def _fields(record, keys, location):
    if type(record) is not dict or record.keys() != keys:
        raise ValueError(f"{location}: expected exactly {', '.join(sorted(keys))}")


def _text(value, location):
    if type(value) is not str or not value.strip():
        raise ValueError(f"{location}: expected a nonempty string")


def _relative_path(value, location, *, directory_marker=False):
    _text(value, location)
    path = value.removesuffix("/") if directory_marker else value
    if any(
        part in {".", ".."} or not PATH_PART.fullmatch(part)
        for part in path.split("/")
    ):
        raise ValueError(f"{location}: expected a portable relative path")


def _evidence(value, location):
    _text(value, location)
    path, separator, selector = value.partition(":")
    _relative_path(path, location)
    if separator and not SELECTOR.fullmatch(selector):
        raise ValueError(f"{location}: expected a declared field selector")


def _version(document):
    if type(document["schema_version"]) is not int or document["schema_version"] != SCHEMA_VERSION:
        raise ValueError("schema_version: unsupported version")


def _array(value, location):
    if type(value) is not list:
        raise ValueError(f"{location}: expected an array")
    return value


def validate_inventory(inventory: dict) -> None:
    _fields(inventory, {
        "schema_version", "facts", "commands", "existing_configuration",
        "sensitive_path_presence", "conflicts", "limitations",
    }, "inventory")
    _version(inventory)
    for i, fact in enumerate(_array(inventory["facts"], "facts")):
        label = f"facts[{i}]"
        _fields(fact, {"kind", "value", "evidence", "confidence"}, label)
        if fact["kind"] not in ("stack", "package_manager_signal", "project_signal", "formatter_signal"):
            raise ValueError(f"{label}.kind: unknown fact kind")
        _text(fact["value"], f"{label}.value")
        if fact["confidence"] != "declared":
            raise ValueError(f"{label}.confidence: unsupported confidence")
        _evidence(fact["evidence"], f"{label}.evidence")

    for i, command in enumerate(_array(inventory["commands"], "commands")):
        label = f"commands[{i}]"
        _fields(command, {"command", "evidence", "execution_review_required"}, label)
        _text(command["command"], f"{label}.command")
        _evidence(command["evidence"], f"{label}.evidence")
        if command["execution_review_required"] is not True:
            raise ValueError(f"{label}.execution_review_required: must be true")

    for field in ("existing_configuration", "sensitive_path_presence"):
        for i, path in enumerate(_array(inventory[field], field)):
            _relative_path(path, f"{field}[{i}]")
    for field in ("conflicts", "limitations"):
        for i, message in enumerate(_array(inventory[field], field)):
            _text(message, f"{field}[{i}]")


def create_action(path: str, content: str) -> dict:
    return {
        "action": "propose_create",
        "path": path,
        "diff": "".join(difflib.unified_diff(
            [], content.splitlines(keepends=True), fromfile="/dev/null", tofile=path
        )),
        "preconditions": {"exists": False},
        "result_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
    }


def _validate_create(action, location):
    preconditions = action["preconditions"]
    _fields(preconditions, {"exists"}, f"{location}.preconditions")
    if preconditions["exists"] is not False:
        raise ValueError(f"{location}.preconditions.exists: must be false")
    additions = action["diff"].splitlines(keepends=True)[3:]
    if not additions or any(not line.startswith("+") for line in additions):
        raise ValueError(f"{location}.diff: expected a creation diff")
    content = "".join(line[1:] for line in additions)
    expected = create_action(action["path"], content)
    if action["diff"] != expected["diff"]:
        raise ValueError(f"{location}.diff: inconsistent creation diff")
    if action["result_sha256"] != expected["result_sha256"]:
        raise ValueError(f"{location}.result_sha256: does not match proposed contents")


MODIFY_STRATEGIES = {
    "CLAUDE.md": "managed_discovery",
    ".claude/settings.json": "add_policy_rules",
    ".gitignore": "append_local_ignores",
}


def modify_action(path, strategy, original, result, preview):
    return {
        "action": "propose_modify",
        "path": path,
        "strategy": strategy,
        "preview": preview,
        "preconditions": {"exists": True, "original_sha256": hashlib.sha256(original).hexdigest()},
        "result_sha256": hashlib.sha256(result).hexdigest(),
    }


def _validate_modify(action, label):
    _fields(action, {"action", "path", "strategy", "preview", "preconditions", "result_sha256"}, label)
    _relative_path(action["path"], f"{label}.path")
    if action["path"] not in MODIFY_STRATEGIES or action["strategy"] != MODIFY_STRATEGIES[action["path"]]:
        raise ValueError(f"{label}.strategy: invalid for this path")
    _text(action["preview"], f"{label}.preview")
    conditions = action["preconditions"]
    _fields(conditions, {"exists", "original_sha256"}, f"{label}.preconditions")
    if conditions["exists"] is not True:
        raise ValueError(f"{label}.preconditions.exists: must be true")
    for key, digest in (("original_sha256", conditions["original_sha256"]),
                        ("result_sha256", action["result_sha256"])):
        if type(digest) is not str or not SHA256.fullmatch(digest):
            raise ValueError(f"{label}.{key}: expected a lowercase SHA-256 digest")
    if conditions["original_sha256"] == action["result_sha256"]:
        raise ValueError(f"{label}.result_sha256: modification must change the contents")


def _validate_plan_payload(payload: dict) -> None:
    keys = {"schema_version", "mode", "apply_available", "inventory", "actions"}
    if type(payload) is dict and "hooks_requested" in payload:
        keys.add("hooks_requested")
        hooks = _array(payload["hooks_requested"], "hooks_requested")
        if hooks != [hook for hook in HOOKS if hook in hooks]:
            raise ValueError(f"hooks_requested: expected a sorted, unique subset of {', '.join(HOOKS)}")
    _fields(payload, keys, "plan")
    _version(payload)
    if payload["mode"] != "dry-run" or payload["apply_available"] is not False:
        raise ValueError("plan: version 1 supports read-only plans only")
    validate_inventory(payload["inventory"])
    for i, action in enumerate(_array(payload["actions"], "actions")):
        label = f"actions[{i}]"
        kind = action.get("action") if type(action) is dict else None
        if kind == "propose_modify":
            _validate_modify(action, label)
            continue
        if kind == "propose_create":
            field = "diff"
        elif kind in ("review", "skip", "deferred"):
            field = "reason"
        else:
            raise ValueError(f"{label}.action: unknown action")
        keys = {"action", "path", field}
        has_preconditions = kind == "propose_create" and bool(
            action.keys() & {"preconditions", "result_sha256"}
        )
        if has_preconditions:
            keys.update({"preconditions", "result_sha256"})
        _fields(action, keys, label)
        _relative_path(action["path"], f"{label}.path", directory_marker=kind == "deferred")
        _text(action[field], f"{label}.{field}")
        if has_preconditions:
            _validate_create(action, label)


def with_plan_hash(payload: dict) -> dict:
    _validate_plan_payload(payload)
    return {**payload, "plan_sha256": hashlib.sha256(canonical_bytes(payload)).hexdigest()}


def validate_plan(plan: dict) -> None:
    if type(plan) is not dict or "plan_sha256" not in plan:
        raise ValueError("plan_sha256: required")
    payload = {key: value for key, value in plan.items() if key != "plan_sha256"}
    digest = plan["plan_sha256"]
    if type(digest) is not str or not SHA256.fullmatch(digest):
        raise ValueError("plan_sha256: expected a lowercase SHA-256 digest")
    if with_plan_hash(payload)["plan_sha256"] != digest:
        raise ValueError("plan_sha256: does not match the canonical payload")
