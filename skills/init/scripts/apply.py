"""Apply approved creations and modifications using private, recoverable staging."""

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
from uuid import uuid4

from apply_preflight import APPROVAL_TOKEN, DIRECTORY_FLAGS, MAX_PLAN_BYTES, prepare_approval
from contract import SHA256
from detect import GIT_TREE_WARNING
from node_detection import parse_package

CREATE_PATHS = {"CLAUDE.md", ".claude/settings.json", ".claude/rules/tests.md", ".claude/hooks/guard.py",
                ".claude/hooks/format.py"}
MODIFY_PATHS = {"CLAUDE.md", ".claude/settings.json", ".gitignore"}
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
NEW_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
JOURNAL = "journal.json"
JOURNAL_TEMP = "journal.tmp"
APPROVALS = "approvals"
USED_APPROVAL = "Approval was already used; run the preflight again and approve the new approval_id"
CHECKLIST = ["/context", "/permissions", "/hooks", "/mcp", "claude doctor"]
RULE_PATH_ITEM = re.compile(r'  - "[^"]+"')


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


def _is_hook_script(path):
    return path.startswith(".claude/hooks/") and path.endswith(".py")


def _write_new(directory, name, payload, mode=0o600):
    fd = os.open(name, NEW_FLAGS, 0o600, dir_fd=directory)
    with os.fdopen(fd, "wb") as stream:
        if mode != 0o600:
            os.fchmod(stream.fileno(), mode)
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


def _take_out(transaction, root_fd, entry):
    with _parent(root_fd, entry["path"]) as (parent, filename):
        os.rename(filename, entry["backup"], src_dir_fd=parent, dst_dir_fd=transaction)


def _is_original(transaction, entry):
    try:
        data, _ = _read_regular(transaction, entry["backup"],
                                expected_identity=tuple(entry["original_identity"]))
    except (OSError, ValueError):
        return False
    return data is not None and hashlib.sha256(data).hexdigest() == entry["original_sha256"]


def _publish(transaction, root_fd, entry):
    with _parent(root_fd, entry["path"], create=entry["kind"] == "create") as (parent, filename):
        if entry["kind"] == "modify":
            _take_out(transaction, root_fd, entry)
            entry["taken"] = True
            if not _is_original(transaction, entry):
                # An editor saved before the take-out: hand its file back untouched.
                os.link(entry["backup"], filename, src_dir_fd=transaction, dst_dir_fd=parent,
                        follow_symlinks=False)
                os.unlink(entry["backup"], dir_fd=transaction)
                os.fsync(parent)
                raise ValueError(f"Target changed before publication: {entry['path']}")
        # Link publishes a complete file and fails if the destination already exists.
        os.link(entry["stage"], filename, src_dir_fd=transaction, dst_dir_fd=parent)
        entry["published"] = True
        os.fsync(parent)
        os.fsync(transaction)
        if not _file_matches(parent, filename, entry):
            raise ValueError("The installed file changed during apply")


def _keep_backups(state_fd, transaction, entries, name, warnings):
    """Move originals out of the transaction into <state>/backups/<name>/."""
    try:
        os.mkdir("backups", mode=0o700, dir_fd=state_fd)
    except FileExistsError:
        pass
    backups = os.open("backups", DIRECTORY_FLAGS, dir_fd=state_fd)
    try:
        os.mkdir(name, mode=0o700, dir_fd=backups)
        folder = os.open(name, DIRECTORY_FLAGS, dir_fd=backups)
        try:
            for entry in entries:
                info = os.stat(entry["backup"], dir_fd=transaction, follow_symlinks=False)
                if stat.S_ISREG(info.st_mode):
                    fd = os.open(entry["backup"], READ_FLAGS, dir_fd=transaction)
                    try:
                        os.fchmod(fd, 0o600)
                    except OSError:
                        # An original owned by someone else keeps its mode; the folder stays 0700.
                        warnings.append(f"Backup of {entry['path']} keeps its original mode; "
                                        "it could not be set to 0600")
                    finally:
                        os.close(fd)
                os.rename(entry["backup"], _backup_name(entry),
                          src_dir_fd=transaction, dst_dir_fd=folder)
            os.fsync(folder)
        finally:
            os.close(folder)
        os.fsync(backups)
    finally:
        os.close(backups)
    os.fsync(transaction)
    os.fsync(state_fd)


def _commit(state_fd):
    """Rename pending out of reach of recovery; the caller syncs and handles any later failure."""
    terminal = "finished-" + uuid4().hex
    os.rename("pending", terminal, src_dir_fd=state_fd, dst_dir_fd=state_fd)
    return terminal


def _clear(state_fd, transaction, terminal):
    # Rewind first: btrfs does not show entries created after the descriptor was opened.
    os.lseek(transaction, 0, os.SEEK_SET)
    for name in os.listdir(transaction):
        os.unlink(name, dir_fd=transaction)
    os.rmdir(terminal, dir_fd=state_fd)
    os.fsync(state_fd)


def _retire(state_fd, transaction):
    terminal = _commit(state_fd)
    os.fsync(state_fd)
    _clear(state_fd, transaction, terminal)


def _rollback_name(entry):
    return "rollback-" + entry["stage"].removeprefix("file-")


def _settle(transaction, root_fd, entry):
    """Delete what rollback took out of the target only if it is ours; hand anything else back.

    Return (removed, conflict); the conflict names where a file that cannot go back is kept."""
    name = _rollback_name(entry)
    try:
        data, _ = _read_regular(transaction, name, expected_identity=(entry["device"], entry["inode"]))
    except FileNotFoundError:
        return False, None
    except (OSError, ValueError):
        data = None
    if data is not None and hashlib.sha256(data).hexdigest() == entry["sha256"]:
        os.unlink(name, dir_fd=transaction)
        os.fsync(transaction)
        return True, None
    try:
        with _parent(root_fd, entry["path"]) as (parent, filename):
            # Link never replaces a file that an editor created in the meantime.
            os.link(name, filename, src_dir_fd=transaction, dst_dir_fd=parent, follow_symlinks=False)
            os.fsync(parent)
    except OSError:
        return False, f"{entry['path']} (concurrent version kept in pending/{name})"
    os.unlink(name, dir_fd=transaction)
    os.fsync(transaction)
    return False, None


def _take_back(transaction, root_fd, entry):
    """Remove our file from the target: rename it out, then verify what was taken."""
    removed, conflict = _settle(transaction, root_fd, entry)  # Left by an interrupted rollback.
    if removed or conflict:
        return removed, conflict
    try:
        with _parent(root_fd, entry["path"]) as (parent, filename):
            if _file_matches(parent, filename, entry):
                # An editor may save between the check and the rename; _settle verifies what moved.
                os.rename(filename, _rollback_name(entry), src_dir_fd=parent, dst_dir_fd=transaction)
                os.fsync(parent)
    except (OSError, ValueError):
        pass
    return _settle(transaction, root_fd, entry)


def _restore(transaction, root_fd, entry):
    """Put the original back; return the path if other content now occupies it."""
    # FileNotFoundError here means the original was never taken out.
    backup = os.stat(entry["backup"], dir_fd=transaction, follow_symlinks=False)
    try:
        with _parent(root_fd, entry["path"]) as (parent, filename):
            try:
                current = os.stat(filename, dir_fd=parent, follow_symlinks=False)
            except FileNotFoundError:
                current = None
            if current is not None and (current.st_dev, current.st_ino) == (backup.st_dev, backup.st_ino):
                return None
            if current is not None:
                # _take_back already removed our file: what is here belongs to someone else.
                return entry["path"]
            # Link never replaces a file that an editor created in the meantime.
            os.link(entry["backup"], filename, src_dir_fd=transaction, dst_dir_fd=parent,
                    follow_symlinks=False)
            os.fsync(parent)
    except (OSError, ValueError):
        return entry["path"]
    return None


def _backup_name(entry):
    return entry["path"].replace("/", "__")


def _retained_location(state_fd, entry):
    """Find a file that an earlier rollback kept, by the inode recorded in the journal."""
    identity = entry.get("retained_identity")
    if identity is None:
        return None
    try:
        backups = os.open("backups", DIRECTORY_FLAGS, dir_fd=state_fd)
    except FileNotFoundError:
        return None
    try:
        for folder in sorted(os.listdir(backups)):
            if not stat.S_ISDIR(os.stat(folder, dir_fd=backups, follow_symlinks=False).st_mode):
                continue
            try:
                info = os.stat(f"{folder}/{_backup_name(entry)}", dir_fd=backups, follow_symlinks=False)
            except FileNotFoundError:
                continue
            if [info.st_dev, info.st_ino] == identity:
                return f"backups/{folder}/{_backup_name(entry)}"
    finally:
        os.close(backups)
    return None


def _record_retained(transaction, retained):
    """Durably record the inode of each backup-N before it moves to backups/."""
    data, _ = _read_regular(transaction, JOURNAL)
    journal = parse_package(data.decode("utf-8"))
    for entry in retained:
        info = os.stat(entry["backup"], dir_fd=transaction, follow_symlinks=False)
        entry["retained_identity"] = [info.st_dev, info.st_ino]
        for item in journal["entries"]:
            if item["path"] == entry["path"]:
                item["retained_identity"] = entry["retained_identity"]
    try:
        os.unlink(JOURNAL_TEMP, dir_fd=transaction)
    except FileNotFoundError:
        pass
    _write_new(transaction, JOURNAL_TEMP, json.dumps(journal).encode("utf-8"))
    os.rename(JOURNAL_TEMP, JOURNAL, src_dir_fd=transaction, dst_dir_fd=transaction)
    os.fsync(transaction)


def _kept_message(entry, location):
    return f"{entry['path']} (original kept in {location})"


def _valid_rule(text):
    lines = text.split("\n")
    if lines[0] != "---" or "---" not in lines[1:-1]:
        return False
    header = lines[1:lines.index("---", 1)]
    return any(line == "paths:" and number + 1 < len(header) and RULE_PATH_ITEM.fullmatch(header[number + 1])
               for number, line in enumerate(header))


def validate_written(root_fd, paths):
    """Re-read each written file without following symlinks and check its expected shape."""
    for path in paths:
        try:
            with _parent(root_fd, path) as (parent, filename):
                data, info = _read_regular(parent, filename)
            text = data.decode("utf-8")
            if _is_hook_script(path):
                valid = stat.S_IMODE(info.st_mode) == 0o700
            elif path == ".claude/settings.json":
                valid = isinstance(parse_package(text), dict)
            elif path.startswith(".claude/rules/") and path.endswith(".md"):
                valid = _valid_rule(text)
            elif path == "CLAUDE.md":
                valid = len(text.splitlines()) <= 200
            else:
                valid = True
        except (OSError, ValueError, RecursionError):
            valid = False
        if not valid:
            raise ValueError(f"Post-apply validation failed: {path}")


def _rollback(state_fd, transaction, root_fd, entries):
    result = {"removed": [], "restored": [], "conflicts": []}
    retained = []
    for entry in reversed(entries):
        path = entry["path"]
        removed, kept = _take_back(transaction, root_fd, entry)
        if kept is not None:
            result["conflicts"].append(kept)
        if entry["kind"] == "modify":
            try:
                conflict = _restore(transaction, root_fd, entry)
            except FileNotFoundError:
                # Not in the transaction: never taken out, or kept by an earlier rollback.
                location = _retained_location(state_fd, entry)
                if location is not None:
                    result["conflicts"].append(_kept_message(entry, location))
                continue
            if conflict is None:
                result["restored"].append(path)
            else:
                retained.append(entry)
            continue
        if removed:
            result["removed"].append(path)
            continue
        if kept is not None:
            continue
        try:
            with _parent(root_fd, path) as (parent, filename):
                os.stat(filename, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            continue
        except OSError:
            pass
        result["conflicts"].append(path)
    if retained:
        _record_retained(transaction, retained)
        backups = uuid4().hex
        _keep_backups(state_fd, transaction, retained, backups, [])
        result["conflicts"].extend(
            _kept_message(entry, f"backups/{backups}/{_backup_name(entry)}") for entry in retained
        )
    if not result["conflicts"]:
        _retire(state_fd, transaction)
    return result


def _journal_entries(journal, identity):
    if not isinstance(journal, dict) or journal.get("version") != 1 or journal.get("target") != identity:
        raise ValueError("Pending journal does not belong to this target")
    entries = journal.get("entries")
    if not isinstance(entries, list) or not 1 <= len(entries) <= len(CREATE_PATHS | MODIFY_PATHS):
        raise ValueError("Invalid pending journal")
    seen = set()
    for number, entry in enumerate(entries):
        if not isinstance(entry, dict):
            raise ValueError("Invalid pending entry")
        path = entry.get("path")
        digest = entry.get("sha256")
        kind = entry.get("kind")
        if (not isinstance(path, str) or path in seen
                or path not in {"create": CREATE_PATHS, "modify": MODIFY_PATHS}.get(kind, ())
                or entry.get("stage") != f"file-{number}"
                or not isinstance(digest, str) or not SHA256.fullmatch(digest)
                or any(type(entry.get(key)) is not int for key in ("device", "inode"))):
            raise ValueError("Invalid pending entry")
        if kind == "modify":
            original = entry.get("original_sha256")
            identity = entry.get("original_identity")
            if (entry.get("backup") != f"backup-{number}"
                    or not isinstance(original, str) or not SHA256.fullmatch(original)
                    or not isinstance(identity, list) or len(identity) != 2
                    or any(type(value) is not int for value in identity)):
                raise ValueError("Invalid pending entry")
            kept = entry.get("retained_identity")
            if kept is not None and (not isinstance(kept, list) or len(kept) != 2
                                     or any(type(value) is not int for value in kept)):
                raise ValueError("Invalid pending entry")
        seen.add(path)
    return entries


def recover_creations(root, state):
    with _locked_directories(root, state) as (root, root_fd, state_fd):
        try:
            transaction = os.open("pending", DIRECTORY_FLAGS, dir_fd=state_fd)
        except FileNotFoundError:
            return {"removed": [], "restored": [], "conflicts": []}
        try:
            try:
                data, _ = _read_regular(transaction, JOURNAL)
            except FileNotFoundError:
                limit = len(CREATE_PATHS | MODIFY_PATHS)
                allowed = {JOURNAL, JOURNAL_TEMP} | {f"{prefix}-{i}" for prefix in ("file", "backup")
                                                     for i in range(limit)}
                for name in os.listdir(transaction):
                    info = os.stat(name, dir_fd=transaction, follow_symlinks=False)
                    if name not in allowed or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                        raise ValueError("Missing journal with unexpected staging data; review manually")
                _retire(state_fd, transaction)
                return {"removed": [], "restored": [], "conflicts": []}
            entries = _journal_entries(parse_package(data.decode("utf-8")), _identity(root_fd, root))
            return _rollback(state_fd, transaction, root_fd, entries)
        finally:
            os.close(transaction)


def _consumed_name(approval):
    return hashlib.sha256(approval.encode("ascii")).hexdigest()


def _consume_approval(state_fd, approval):
    """Record the token durably before the first write to the target; refuse a used one."""
    try:
        os.mkdir(APPROVALS, mode=0o700, dir_fd=state_fd)
        os.fsync(state_fd)
    except FileExistsError:
        pass
    approvals = os.open(APPROVALS, DIRECTORY_FLAGS, dir_fd=state_fd)
    try:
        # O_EXCL makes the check and the registration one atomic step.
        _write_new(approvals, _consumed_name(approval), b"")
        os.fsync(approvals)
    except FileExistsError as error:
        raise ValueError(USED_APPROVAL) from error
    finally:
        os.close(approvals)


def _stage(transaction, root_fd, actions, results):
    entries = []
    for number, action in enumerate(actions):
        path = action["path"]
        entry = {"path": path, "kind": "create"}
        if action["action"] == "propose_modify":
            with _parent(root_fd, path) as (parent, filename):
                original, info = _read_regular(parent, filename)
            original_hash = hashlib.sha256(original).hexdigest()
            if original_hash != action["preconditions"]["original_sha256"]:
                raise ValueError(f"Target changed before publication: {path}")
            entry.update({"kind": "modify", "backup": f"backup-{number}",
                          "original_sha256": original_hash,
                          "original_identity": [info.st_dev, info.st_ino]})
        content = results.get(path)
        content_hash = hashlib.sha256(content).hexdigest() if content is not None else None
        if content_hash != action["result_sha256"]:
            raise ValueError("Change no longer matches the approved output")
        filename = f"file-{number}"
        info = _write_new(transaction, filename, content, 0o700 if _is_hook_script(path) else 0o600)
        entry.update({"stage": filename, "sha256": content_hash,
                      "device": info.st_dev, "inode": info.st_ino})
        entries.append(entry)
    return entries


def apply_changes(root, state, supplied, approval):
    if approval is None:
        raise ValueError("Explicit approval is required")
    with _locked_directories(root, state) as (root, root_fd, state_fd):
        try:
            os.stat("pending", dir_fd=state_fd, follow_symlinks=False)
        except FileNotFoundError:
            pass
        else:
            raise ValueError("A pending transaction must be recovered first")
        if type(approval) is str and APPROVAL_TOKEN.match(approval):
            # Before replanning: a rollback can leave the target in a state that no longer plans the same.
            try:
                os.stat(f"{APPROVALS}/{_consumed_name(approval)}", dir_fd=state_fd, follow_symlinks=False)
            except FileNotFoundError:
                pass
            else:
                raise ValueError(USED_APPROVAL)
        checked = prepare_approval(root, supplied, approval)
        identity = _identity(root_fd, root)
        if identity != checked["target"]:
            raise ValueError("Target changed after opening")
        actions = [action for action in supplied["actions"]
                   if action["action"] in {"propose_create", "propose_modify"}]
        allowed = {"propose_create": CREATE_PATHS, "propose_modify": MODIFY_PATHS}
        if len({action["path"] for action in actions}) != len(actions) or any(
            action["path"] not in allowed[action["action"]] for action in actions
        ):
            raise ValueError("This apply only supports approved changes to known files")
        # Stays consumed even if the apply rolls back: a new preflight gives a new token.
        _consume_approval(state_fd, approval)
        try:
            os.mkdir("pending", mode=0o700, dir_fd=state_fd)
        except FileExistsError as error:
            raise ValueError("A pending transaction must be recovered first") from error
        transaction = os.open("pending", DIRECTORY_FLAGS, dir_fd=state_fd)
        try:
            try:
                entries = _stage(transaction, root_fd, actions, checked["_results"])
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
                validated = [entry["path"] for entry in entries]
                validate_written(root_fd, validated)
            except Exception as error:
                touched = [entry for entry in entries if entry.get("published") or entry.get("taken")]
                conflicts = _rollback(state_fd, transaction, root_fd, touched)["conflicts"]
                if conflicts:
                    raise ValueError("Apply stopped; rollback left conflicts: "
                                     + "; ".join(conflicts)) from error
                raise
            modified = [entry for entry in entries if entry["kind"] == "modify"]
            warnings = [message for message in supplied["inventory"]["limitations"]
                        if message == GIT_TREE_WARNING]
            backup = uuid4().hex if modified else None
            terminal = _commit(state_fd)
            # Past the commit point nothing may fail without reporting where the originals are.
            # Originals move only after the commit, so recovery never undoes part of a finished apply.
            try:
                os.fsync(state_fd)
                if modified:
                    _keep_backups(state_fd, transaction, modified, backup, warnings)
                _clear(state_fd, transaction, terminal)
            except OSError:
                warnings.append(f"Apply finished but cleanup failed; check {terminal}/"
                                + (f" and backups/{backup}/" if modified else "")
                                + " in the state directory")
            return {"created": [entry["path"] for entry in entries if entry["kind"] == "create"],
                    "modified": [entry["path"] for entry in modified], "backup": backup,
                    "validated": validated, "checklist": list(CHECKLIST), "warnings": warnings}
        finally:
            os.close(transaction)


apply_creations = apply_changes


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
            result = apply_changes(args.root, args.state_dir, supplied, args.approval)
    except ValueError as error:
        parser.error(str(error))
    except OSError:
        parser.error("Filesystem operation failed; check the target and recovery state")
    print(json.dumps(result, sort_keys=True, indent=2))
    return 1 if result.get("conflicts") else 0


if __name__ == "__main__":
    raise SystemExit(main())
