"""Bounded, metadata-only traversal of a target directory."""

from dataclasses import dataclass, field
from itertools import islice
import os
from pathlib import Path
import stat

EXCLUDED = {".git", ".venv", ".terraform", "__pycache__", "dist", "node_modules", "target", "vendor"}
SENSITIVE = {
    ".aws", ".claude.json", ".env", ".mcp.json", ".netrc", ".npmrc", ".pypirc", ".ssh",
    "claude.local.md", "credentials", "id_ed25519", "id_rsa", "settings.local.json",
}


@dataclass(frozen=True)
class ScanLimits:
    entries: int = 10_000
    depth: int = 12
    file_bytes: int = 512 * 1024

    def __post_init__(self):
        if not all(type(limit) is int and limit >= 0 for limit in (self.entries, self.depth, self.file_bytes)):
            raise ValueError("Scan limits must be nonnegative integers")


@dataclass(frozen=True)
class ScanNotice:
    path: str
    reason: str


@dataclass
class ScanResult:
    files: list[str] = field(default_factory=list)
    notices: list[ScanNotice] = field(default_factory=list)


def _sensitive_name(name: str) -> bool:
    normalized = name.lower()
    return (
        normalized in SENSITIVE
        or normalized.startswith((".env.", "terraform.tfstate"))
        or normalized.endswith((".pem", ".key", ".p12", ".pfx"))
    )


def scan_filesystem(root: Path, limits: ScanLimits = ScanLimits(), *, metadata=None) -> ScanResult:
    """Walk without opening regular files. Paths are relative to the opened root."""
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    result = ScanResult()
    remaining = limits.entries

    def notice(path: str, reason: str):
        result.notices.append(ScanNotice(path or ".", reason))

    def visit(directory_fd: int, parent: str, depth: int):
        nonlocal remaining
        try:
            with os.scandir(directory_fd) as entries:
                names = [entry.name for entry in islice(entries, remaining + 1)]
        except OSError:
            notice(parent, "unreadable")
            return
        if len(names) > remaining:
            remaining = 0
            notice(parent, "entry_limit")
            return
        remaining -= len(names)

        ignored = set()
        if metadata is not None:
            ignored = metadata.ignored_entries(directory_fd, parent, names)
            if ignored is None:
                notice(parent, "ignore_unavailable")
                return

        for name in sorted(names):
            path = f"{parent}/{name}" if parent else name
            if _sensitive_name(name):
                notice(path, "sensitive")
                continue
            if name.lower() in EXCLUDED:
                notice(path, "excluded")
                continue
            try:
                info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            except OSError:
                notice(path, "unreadable")
                continue
            if metadata is not None and not metadata.include(path, info, ignored):
                continue
            if stat.S_ISLNK(info.st_mode):
                notice(path, "symlink")
            elif stat.S_ISDIR(info.st_mode):
                if depth >= limits.depth:
                    notice(path, "depth_limit")
                    continue
                try:
                    child_fd = os.open(name, flags, dir_fd=directory_fd)
                except OSError:
                    notice(path, "unreadable")
                    continue
                try:
                    visit(child_fd, path, depth + 1)
                finally:
                    os.close(child_fd)
            elif not stat.S_ISREG(info.st_mode):
                notice(path, "unsupported_type")
            elif info.st_size > limits.file_bytes:
                notice(path, "file_size_limit")
            else:
                result.files.append(path)

    try:
        root_fd = os.open(root, flags)
    except OSError as error:
        raise ValueError("Cannot open target directory without following its final component") from error
    try:
        if metadata is not None:
            metadata.read_index(root_fd)
        visit(root_fd, "", 0)
    finally:
        os.close(root_fd)
    return result
