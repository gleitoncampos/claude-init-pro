"""Apply approved creation proposals using private, recoverable staging."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
from uuid import uuid4

from apply_preflight import DIRECTORY_FLAGS, MAX_PLAN_BYTES, prepare_approval
from contract import SHA256
from node_detection import parse_package

CREATE_PATHS = {"CLAUDE.md", ".claude/settings.json", ".claude/rules/tests.md"}
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
NEW_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
JOURNAL = "journal.json"
JOURNAL_TEMP = "journal.tmp"


def _identity(fd, root):
    info = os.fstat(fd)
    return {"path": str(root), "device": info.st_dev, "inode": info.st_ino}


@contextmanager
def _locked_directories(root, state):
    root = Path(os.path.abspath(root))
    state = Path(os.path.abspath(state))
    if state.resolve().is_relative_to(root.resolve()):
        raise ValueError("The state directory must be outside the target")
    root_fd = os.open(root, DIRECTORY_FLAGS)
    try:
        state_fd = os.open(state, DIRECTORY_FLAGS)
        try:
            info = os.fstat(state_fd)
            if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
                raise ValueError("Use a private state directory owned by the current user with mode 0700")
            if info.st_dev != os.fstat(root_fd).st_dev:
                raise ValueError("State and target must reside on the same filesystem")
            lock_fd = os.open("lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK,
                              0o600, dir_fd=state_fd)
            try:
                lock = os.fstat(lock_fd)
                if not stat.S_ISREG(lock.st_mode) or lock.st_uid != os.getuid() or lock.st_nlink != 1:
                    raise ValueError("State lock is not a private regular file")
                fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                yield root, root_fd, state_fd
            finally:
                os.close(lock_fd)
        finally:
            os.close(state_fd)
    finally:
        os.close(root_fd)


@contextmanager
def _parent(root_fd, path, *, create=False):
    parts = path.split("/")
    fd = os.dup(root_fd)
    try:
        for directory in parts[:-1]:
            try:
                child = os.open(directory, DIRECTORY_FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    raise
                try:
                    os.mkdir(directory, mode=0o700, dir_fd=fd)
                    os.fsync(fd)
                except FileExistsError:
                    pass
                child = os.open(directory, DIRECTORY_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd, parts[-1]
    finally:
        os.close(fd)


def _write_new(directory, name, payload):
    fd = os.open(name, NEW_FLAGS, 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as stream:
        stream.write(payload)
        stream.flush()
        os.fsync(stream.fileno())
        return os.fstat(stream.fileno())


def _read_regular(directory, name, *, expected_identity=None):
    fd = os.open(name, READ_FLAGS, dir_fd=directory)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if expected_identity is not None and (info.st_dev, info.st_ino) != expected_identity:
            return None, info
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_PLAN_BYTES:
            raise ValueError("Expected a bounded regular file")
        data = stream.read(MAX_PLAN_BYTES + 1)
        if len(data) > MAX_PLAN_BYTES:
            raise ValueError("File exceeds the read limit")
        return data, info


def _file_matches(directory, filename, entry):
    data, info = _read_regular(directory, filename,
                               expected_identity=(entry["device"], entry["inode"]))
    if data is None:
        return False
    current = os.stat(filename, dir_fd=directory, follow_symlinks=False)
    return (
        (current.st_dev, current.st_ino) == (info.st_dev, info.st_ino)
        and (info.st_dev, info.st_ino) == (entry["device"], entry["inode"])
        and (current.st_mtime_ns, current.st_ctime_ns) == (info.st_mtime_ns, info.st_ctime_ns)
        and hashlib.sha256(data).hexdigest() == entry["sha256"]
    )


def _publish(transaction, root_fd, entry):
    with _parent(root_fd, entry["path"], create=True) as (parent, filename):
        # Link publishes a complete file and fails if the destination already exists.
        os.link(entry["stage"], filename, src_dir_fd=transaction, dst_dir_fd=parent)
        entry["published"] = True
        os.fsync(parent)
        if not _file_matches(parent, filename, entry):
            raise ValueError("The installed file changed during apply")


def _retire(state_fd, transaction):
    terminal = "finished-" + uuid4().hex
    os.rename("pending", terminal, src_dir_fd=state_fd, dst_dir_fd=state_fd)
    os.fsync(state_fd)
    # Rewind first: btrfs does not show entries created after the descriptor was opened.
    os.lseek(transaction, 0, os.SEEK_SET)
    for name in os.listdir(transaction):
        os.unlink(name, dir_fd=transaction)
    os.rmdir(terminal, dir_fd=state_fd)
    os.fsync(state_fd)


def _rollback(state_fd, transaction, root_fd, entries):
    result = {"removed": [], "conflicts": []}
    for entry in reversed(entries):
        path = entry["path"]
        try:
            with _parent(root_fd, path) as (parent, filename):
                if _file_matches(parent, filename, entry):
                    os.unlink(filename, dir_fd=parent)
                    os.fsync(parent)
                    result["removed"].append(path)
                else:
                    result["conflicts"].append(path)
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            result["conflicts"].append(path)
    if not result["conflicts"]:
        _retire(state_fd, transaction)
    return result


def _journal_entries(journal, identity):
    if not isinstance(journal, dict) or journal.get("version") != 1 or journal.get("target") != identity:
        raise ValueError("Pending journal does not belong to this target")
    entries = journal.get("entries")
    if not isinstance(entries, list) or not 1 <= len(entries) <= len(CREATE_PATHS):
        raise ValueError("Invalid pending journal")
    seen = set()
    for number, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError("Invalid pending entry")
        path = entry.get("path")
        digest = entry.get("sha256")
        if (not isinstance(path, str) or path not in CREATE_PATHS or path in seen
                or entry.get("stage") != f"file-{number}"
                or not isinstance(digest, str) or not SHA256.fullmatch(digest)
                or any(type(entry.get(key)) is not int for key in ("device", "inode"))):
            raise ValueError("Invalid pending entry")
        seen.add(path)
    return entries


def recover_creations(root, state):
    with _locked_directories(root, state) as (root, root_fd, state_fd):
        transaction = os.open("pending", DIRECTORY_FLAGS, dir_fd=state_fd)
        try:
            try:
                data, _ = _read_regular(transaction, JOURNAL)
            except FileNotFoundError:
                allowed = {JOURNAL_TEMP} | {f"file-{i}" for i in range(len(CREATE_PATHS))}
                for name in os.listdir(transaction):
                    info = os.stat(name, dir_fd=transaction, follow_symlinks=False)
                    if name not in allowed or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise ValueError("Missing journal with unexpected staging data; review manually")
                _retire(state_fd, transaction)
                return {"removed": [], "conflicts": []}
            entries = _journal_entries(parse_package(data.decode("utf-8")), _identity(root_fd, root))
            return _rollback(state_fd, transaction, root_fd, entries)
        finally:
            os.close(transaction)


def _stage(transaction, actions):
    entries = []
    for number, action in enumerate(actions):
        added_lines = action["diff"].splitlines(keepends=True)[3:]
        content = "".join(line[1:] for line in added_lines).encode("utf-8")
        content_hash = hashlib.sha256(content).hexdigest()
        if content_hash != action["result_sha256"]:
            raise ValueError("Creation no longer matches the approved output")
        filename = f"file-{number}"
        info = _write_new(transaction, filename, content)
        entries.append({"path": action["path"], "stage": filename, "sha256": content_hash,
                        "device": info.st_dev, "inode": info.st_ino})
    return entries


def apply_creations(root, state, supplied, approval):
    if approval is None:
        raise ValueError("Explicit approval is required")
    with _locked_directories(root, state) as (root, root_fd, state_fd):
        try:
            os.stat("pending", dir_fd=state_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise ValueError("A pending transaction must be recovered first")
        checked = prepare_approval(root, supplied, approval)
        identity = _identity(root_fd, root)
        if identity != checked["target"]:
            raise ValueError("Target changed after opening")
        actions = [action for action in supplied["actions"]
                   if action["action"] in {"propose_create", "propose_modify"}]
        paths = {action["path"] for action in actions}
        if not paths <= CREATE_PATHS or len(paths) != len(actions) or any(
            action["action"] != "propose_create" for action in actions
        ):
            raise ValueError("This apply only supports creating approved files")
        try:
            os.mkdir("pending", mode=0o700, dir_fd=state_fd)
        except FileExistsError as error:
            raise ValueError("A pending transaction must be recovered first") from error
        transaction = os.open("pending", DIRECTORY_FLAGS, dir_fd=state_fd)
        try:
            try:
                entries = _stage(transaction, actions)
                journal = {"version": 1, "target": identity, "entries": entries}
                _write_new(transaction, JOURNAL_TEMP, json.dumps(journal).encode("utf-8"))
                os.rename(JOURNAL_TEMP, JOURNAL, src_dir_fd=transaction, dst_dir_fd=transaction)
                os.fsync(transaction)
                os.fsync(state_fd)
            except Exception:
                _retire(state_fd, transaction)
                raise
            try:
                if prepare_approval(root, supplied, approval)["target"] != identity:
                    raise ValueError("Target changed before publication")
                for entry in entries:
                    _publish(transaction, root_fd, entry)
            except Exception:
                published = [entry for entry in entries if entry.get("published")]
                _rollback(state_fd, transaction, root_fd, published)
                raise
            _retire(state_fd, transaction)
            return {"created": [entry["path"] for entry in entries]}
        finally:
            os.close(transaction)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--plan-file", type=Path)
    parser.add_argument("--approval")
    parser.add_argument("--recover", action="store_true")
    args = parser.parse_args()
    if args.recover and (args.plan_file or args.approval):
        parser.error("Recovery does not take a plan or approval")
    if not args.recover and (not args.plan_file or not args.approval):
        parser.error("Apply requires --plan-file and --approval")
    try:
        if args.recover:
            result = recover_creations(args.root, args.state_dir)
        else:
            with args.plan_file.open("rb") as handle:
                data = handle.read(MAX_PLAN_BYTES + 1)
            if len(data) > MAX_PLAN_BYTES:
                raise ValueError("Plan file exceeds the read limit")
            try:
                supplied = parse_package(data.decode("utf-8"))
            except (ValueError, RecursionError) as error:
                raise ValueError("Plan file is not valid JSON") from error
            result = apply_creations(args.root, args.state_dir, supplied, args.approval)
    except ValueError as error:
        parser.error(str(error))
    except OSError:
        parser.error("Filesystem operation failed; check the target and recovery state")
    print(json.dumps(result, sort_keys=True, indent=2))
    return 1 if result.get("conflicts") else 0


if __name__ == "__main__":
    raise SystemExit(main())
