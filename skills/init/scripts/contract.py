"""Runtime contract for version 1 of the read-only inventory and plan."""

import hashlib
import json
import re

SCHEMA_VERSION = 1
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


def _validate_plan_payload(payload: dict) -> None:
    _fields(payload, {"schema_version", "mode", "apply_available", "inventory", "actions"}, "plan")
    _version(payload)
    if payload["mode"] != "dry-run" or payload["apply_available"] is not False:
        raise ValueError("plan: version 1 supports read-only plans only")
    validate_inventory(payload["inventory"])
    for i, action in enumerate(_array(payload["actions"], "actions")):
        label = f"actions[{i}]"
        kind = action.get("action") if type(action) is dict else None
        if kind == "propose_create":
            field = "diff"
        elif kind in ("review", "skip", "deferred"):
            field = "reason"
        else:
            raise ValueError(f"{label}.action: unknown action")
        _fields(action, {"action", "path", field}, label)
        _relative_path(action["path"], f"{label}.path", directory_marker=kind == "deferred")
        _text(action[field], f"{label}.{field}")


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
