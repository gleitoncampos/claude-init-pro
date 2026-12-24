"""Review a current plan against a specific target without writing to it."""

import argparse
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets

from contract import canonical_bytes, validate_plan
from node_detection import parse_package
from plan import plan_with_results

MAX_PLAN_BYTES = 1024 * 1024
DIRECTORY_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
APPROVAL_TOKEN = re.compile(r"([0-9a-f]{32})\.([0-9a-f]{64})\Z")


def _root_identity(root):
    try:
        fd = os.open(root, DIRECTORY_FLAGS)
    except OSError as error:
        raise ValueError("Cannot open the target directory without following a symlink") from error
    try:
        entry = os.fstat(fd)
        return {"path": str(root), "device": entry.st_dev, "inode": entry.st_ino}
    finally:
        os.close(fd)


def prepare_approval(root, supplied, approval=None):
    validate_plan(supplied)
    target = Path(os.path.abspath(root))
    identity = _root_identity(target)
    current, results = plan_with_results(target)
    if _root_identity(target) != identity or current["plan_sha256"] != supplied["plan_sha256"]:
        raise ValueError("Target or plan changed; generate and review a new plan")
    if current["inventory"]["conflicts"] or any(
        action["action"] == "review" for action in current["actions"]
    ):
        raise ValueError("Plan requires manual review before approval")

    actions = [
        action for action in current["actions"]
        if action["action"] in ("propose_create", "propose_modify")
    ]
    if not actions:
        raise ValueError("Plan has no changes to approve")
    binding = {
        "approval_schema_version": 1,
        "plan_sha256": current["plan_sha256"],
        "target": identity,
        # This preflight only supports plans with no hook activation.
        "hooks": [],
        "actions": [
            {key: action[key] for key in ("action", "path", "preconditions", "result_sha256")}
            for action in actions
        ],
    }
    # A fresh nonce per preflight makes each approval single-use: apply consumes the token.
    token = APPROVAL_TOKEN.match(approval) if type(approval) is str else None
    nonce = token.group(1) if token else secrets.token_hex(16)
    digest = hashlib.sha256(canonical_bytes({**binding, "nonce": nonce})).hexdigest()
    approval_id = f"{nonce}.{digest}"
    if approval is not None and (token is None or not hmac.compare_digest(token.group(2), digest)):
        raise ValueError("Approval does not match the current plan and target")
    return {
        **binding,
        "approval_id": approval_id,
        "approved": approval is not None,
        "write_available": True,
        # Private: final bytes for apply; never serialized.
        "_results": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--plan-file", type=Path, required=True)
    parser.add_argument("--approval", help="Explicitly confirm the approval ID shown by preflight")
    args = parser.parse_args()
    try:
        with args.plan_file.open("rb") as handle:
            payload = handle.read(MAX_PLAN_BYTES + 1)
        if len(payload) > MAX_PLAN_BYTES:
            parser.error("Plan file exceeds the read limit")
        try:
            supplied = parse_package(payload.decode("utf-8"))
        except (ValueError, RecursionError):
            parser.error("Plan file is not valid JSON")
        checked = prepare_approval(args.root, supplied, args.approval)
        del checked["_results"]
    except (OSError, ValueError, RecursionError) as error:
        parser.error(str(error) if isinstance(error, ValueError) else "Unable to read or validate the plan")
    print(json.dumps(checked, sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
