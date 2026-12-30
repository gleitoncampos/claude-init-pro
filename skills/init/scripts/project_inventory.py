"""Inspect file and Git index metadata without loading the target's Git config."""

from dataclasses import asdict
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time

from filesystem import ScanLimits, _sensitive_name, scan_filesystem

MAX_INDEX_BYTES = 2 * 1024 * 1024
MAX_IGNORE_BYTES = 128 * 1024
IGNORE_BUDGET = 2 * 1024 * 1024
DIRECTORY_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
INDEX_STAT = re.compile(
    rb"  ctime: \d+:\d+\n  mtime: (\d+):(\d+)\n  dev: \d+\tino: \d+\n"
    rb"  uid: \d+\tgid: \d+\n  size: (\d+)\tflags: [0-9a-f]+\n"
)


def _read_regular(parent_fd, name, limit):
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    except FileNotFoundError:
        return None
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ValueError("Metadata file is unsupported or exceeds its size limit")
        value = stream.read(limit + 1)
        if len(value) > limit:
            raise ValueError("Metadata file exceeds its size limit")
        return value


class GitMetadata:
    def __init__(self, temporary):
        self.directory = temporary / "repository"
        self.shadow = temporary / "tree"
        self.shadow.mkdir()
        self.git = shutil.which("git")
        self.environment = {
            "PATH": os.defpath,
            "HOME": str(temporary),
            "LC_ALL": "C",
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_OPTIONAL_LOCKS": "0",
            "GIT_NO_LAZY_FETCH": "1",
        }
        self.index = {}
        self.prefixes = set()
        self.ignore_budget = IGNORE_BUDGET
        self.has_rules = False
        self.state = "not_repository"
        self.changed = False
        self.read_failed = False
        self.deadline = time.monotonic() + 10

    def run(self, args, *, data=None, allowed=(0,)):
        timeout = self.deadline - time.monotonic()
        if not self.git or timeout <= 0:
            raise ValueError("Git unavailable or metadata time budget exhausted")
        result = subprocess.run(
            [self.git, *args], cwd=self.shadow, env=self.environment, input=data,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=min(timeout, 2),
            check=False,
        )
        if result.returncode not in allowed:
            raise ValueError("Git could not read isolated metadata")
        return result.stdout

    def query(self, args, **kwargs):
        return self.run([
            f"--git-dir={self.directory}", f"--work-tree={self.shadow}",
            "-c", "core.bare=false", "-c", "core.fsmonitor=false",
            "-c", f"core.excludesFile={os.devnull}", *args,
        ], **kwargs)

    def copy_ignore(self, fd, name, path):
        contents = _read_regular(fd, name, min(MAX_IGNORE_BYTES, self.ignore_budget))
        if contents is not None:
            self.ignore_budget -= len(contents)
            path.write_bytes(contents)
            self.has_rules |= bool(contents)

    def read_index(self, root_fd):
        try:
            self.run(["init", "--bare", "--template=", str(self.directory)])
            (self.directory / "info").mkdir(exist_ok=True)
            try:
                git_fd = os.open(".git", DIRECTORY_FLAGS, dir_fd=root_fd)
            except FileNotFoundError:
                return
            except OSError:
                self.state = "unsupported"
                return
            self.state = "unknown"
            try:
                try:
                    info_fd = os.open("info", DIRECTORY_FLAGS, dir_fd=git_fd)
                except FileNotFoundError:
                    pass
                else:
                    try:
                        self.copy_ignore(info_fd, "exclude", self.directory / "info/exclude")
                    finally:
                        os.close(info_fd)
                index = _read_regular(git_fd, "index", MAX_INDEX_BYTES)
            finally:
                os.close(git_fd)
            if index is None:
                return
            (self.directory / "index").write_bytes(index)
            parsed = {}
            output = self.query(["ls-files", "--debug", "-z"])
            offset = 0
            while offset < len(output):
                end = output.index(b"\0", offset)
                path = os.fsdecode(output[offset:end])
                cached = INDEX_STAT.match(output, end + 1)
                if not cached or any(part in ("", ".", "..") for part in path.split("/")):
                    raise ValueError("Unsupported Git index entry")
                seconds, nanoseconds, size = map(int, cached.groups())
                parsed[path] = (seconds * 10**9 + nanoseconds, size)
                offset = cached.end()
            self.index = parsed
            for path in parsed:
                self.prefixes.update(str(parent) for parent in Path(path).parents if str(parent) != ".")
        except (OSError, ValueError, subprocess.TimeoutExpired):
            self.read_failed = True
            self.state = "unsupported"

    def ignored_entries(self, fd, parent, names):
        ignored = set()
        try:
            destination = self.shadow / parent
            destination.mkdir(parents=True, exist_ok=True)
            if ".gitignore" in names:
                self.copy_ignore(fd, ".gitignore", destination / ".gitignore")
            if self.has_rules and names:
                candidates = []
                for name in names:
                    path = f"{parent}/{name}" if parent else name
                    try:
                        entry = os.stat(name, dir_fd=fd, follow_symlinks=False)
                    except OSError:
                        continue
                    candidates.append(path + ("/" if stat.S_ISDIR(entry.st_mode) else ""))
                ignored = self.match_ignored(candidates)
            return ignored
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None

    def match_ignored(self, candidates):
        if not candidates or not self.has_rules:
            return set()
        data = b"\0".join(os.fsencode(path) for path in candidates) + b"\0"
        fields = self.query([
            "check-ignore", "--no-index", "--stdin", "-z", "-v", "--non-matching",
        ], data=data, allowed=(0, 1)).split(b"\0")
        if fields.pop() != b"" or len(fields) != 4 * len(candidates):
            raise ValueError("Incomplete Git ignore result")
        return {
            os.fsdecode(path).removesuffix("/")
            for pattern, path in zip(fields[2::4], fields[3::4])
            if pattern and not pattern.startswith(b"!")
        }

    def include(self, path, info, ignored):
        if path in self.index:
            timestamp, size = self.index[path]
            if timestamp and stat.S_ISREG(info.st_mode):
                self.changed |= timestamp != info.st_mtime_ns or size != info.st_size
            return True
        if path in ignored and path not in self.prefixes:
            return False
        if path not in self.prefixes and stat.S_ISREG(info.st_mode) and path not in ignored:
            self.changed = True
        return True


def inspect_project(root: Path, limits: ScanLimits = ScanLimits()) -> dict:
    with tempfile.TemporaryDirectory(prefix="init-pro-inventory-") as temporary:
        metadata = GitMetadata(Path(temporary))
        scan = scan_filesystem(root, limits, metadata=metadata)
    notable = {"entry_limit", "depth_limit", "file_size_limit", "unreadable", "ignore_unavailable"}
    incomplete = metadata.read_failed or metadata.state == "unsupported" or any(
        notice.reason in notable for notice in scan.notices
    )
    return {
        "schema_version": 1,
        "files": scan.files,
        "notices": [asdict(notice) for notice in scan.notices],
        "incomplete": incomplete,
        "git": {
            "state": "changes_detected" if metadata.state == "unknown" and metadata.changed else metadata.state,
            "tracked_sensitive": sorted(path for path in metadata.index if any(
                _sensitive_name(part) for part in path.split("/")
            )),
        },
    }


def _changed(root_fd, index, candidates):
    """Tracked candidates whose metadata differs from the index, or which are missing."""
    changed = set()
    for path in candidates:
        if path not in index:
            continue
        timestamp, size = index[path]
        try:
            info = os.stat(path, dir_fd=root_fd, follow_symlinks=False)
        except FileNotFoundError:
            changed.add(path)
            continue
        if not stat.S_ISREG(info.st_mode) or size != info.st_size or (timestamp and timestamp != info.st_mtime_ns):
            changed.add(path)
    return changed


def plan_ignore_status(root, candidates, *, proposed_root_rules=None):
    """Check the planner's fixed paths, including files which do not exist yet."""
    with tempfile.TemporaryDirectory(prefix="init-pro-ignore-") as temporary:
        metadata = GitMetadata(Path(temporary))
        try:
            root_fd = os.open(root, DIRECTORY_FLAGS)
            try:
                metadata.read_index(root_fd)
                if metadata.state == "unsupported":
                    return None
                if proposed_root_rules is None:
                    metadata.copy_ignore(root_fd, ".gitignore", metadata.shadow / ".gitignore")
                else:
                    if len(proposed_root_rules) > MAX_IGNORE_BYTES:
                        return None
                    (metadata.shadow / ".gitignore").write_bytes(proposed_root_rules)
                    metadata.ignore_budget -= len(proposed_root_rules)
                    metadata.has_rules |= bool(proposed_root_rules)
                try:
                    claude_fd = os.open(".claude", DIRECTORY_FLAGS, dir_fd=root_fd)
                except FileNotFoundError:
                    pass
                else:
                    try:
                        for parent in (".claude", ".claude/rules"):
                            (metadata.shadow / parent).mkdir(exist_ok=True)
                        metadata.copy_ignore(claude_fd, ".gitignore", metadata.shadow / ".claude/.gitignore")
                        try:
                            rules_fd = os.open("rules", DIRECTORY_FLAGS, dir_fd=claude_fd)
                        except FileNotFoundError:
                            pass
                        else:
                            try:
                                metadata.copy_ignore(rules_fd, ".gitignore", metadata.shadow / ".claude/rules/.gitignore")
                            finally:
                                os.close(rules_fd)
                    finally:
                        os.close(claude_fd)
                return metadata.match_ignored(candidates), set(metadata.index), _changed(root_fd, metadata.index, candidates)
            finally:
                os.close(root_fd)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            return None
