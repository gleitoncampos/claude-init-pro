"""Prepare narrow, read-only edits. Redact all prior file content from the plan."""

from contextlib import contextmanager
import json
import os
from pathlib import PurePosixPath
import re
import stat

from contract import modify_action
from node_detection import parse_package
from project_inventory import plan_ignore_status

MAX_EDIT_BYTES = 512 * 1024
BEGIN = "<!-- init-pro:begin discovery -->"
END = "<!-- init-pro:end -->"
FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
RAW_HTML = re.compile(r"^ {0,3}<(pre|script|style|textarea)(?:[\s>]|$)", re.IGNORECASE)
DIRECTORY_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_DIRECTORY
BASH_RULE = re.compile(r"Bash(?:\((.*)\))?", re.DOTALL)
# Commands that run their arguments as a command: a wildcard anywhere after them allows any command.
COMMAND_RUNNERS = {"bash", "sh", "zsh", "dash", "ksh", "fish", "pwsh", "powershell", "busybox", "env", "sudo",
                   "doas", "su", "xargs", "eval", "exec", "command", "builtin", "nohup", "nice", "ionice",
                   "stdbuf", "timeout", "time", "chroot", "setsid", "flock", "watch", "find"}
# Interpreters and tools that run code or reach the deny list from options alone: "python -c *",
# "npx *", "git -c *" (aliases and core.pager run commands), "rm -Rf *". A version suffix is ignored.
OPTION_RUNNERS = {"python", "pypy", "node", "nodejs", "deno", "bun", "php", "perl", "ruby", "lua", "luajit",
                  "Rscript", "osascript", "npx", "pnpx", "bunx", "uvx", "git", "rm"}
# Subcommands, anywhere before the wildcard, that run another command or a package fetched on demand.
SUBCOMMAND_RUNNERS = {"npm": {"exec", "x"}, "pnpm": {"exec", "dlx"}, "yarn": {"exec", "dlx"}, "bun": {"x"},
                      "uv": {"run", "tool"}, "poetry": {"run"}, "pipx": {"run"}, "pdm": {"run"},
                      "hatch": {"run"}, "docker": {"run", "exec"}, "podman": {"run", "exec"},
                      "kubectl": {"exec"}}
# Words that only group subcommands, as in "docker compose run".
SUBCOMMAND_GROUPS = {"compose"}
CONTAINER_RUNNERS = {"docker", "podman", "kubectl"}
# Git options taking a separate value; dropped with the other global options so "git -C . push" reads
# as "git push".
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path"}
ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*=")
BROAD_PERMISSIONS = ("Existing settings grant broad permissions (bypassPermissions, unrestricted Bash "
                     "or an allow rule the proposal would ask or deny); review them locally.")


class BroadPermissions(ValueError):
    pass


def _bash_pattern(rule):
    match = BASH_RULE.fullmatch(rule.strip())
    if not match:
        return None
    pattern = (match.group(1) or "").strip()
    pattern = pattern[:-2] + " *" if pattern.endswith(":*") else pattern
    words = pattern.split()
    if words[:1] != ["git"]:
        return pattern
    rest = words[1:]
    # A wildcard ends the options: "git -c *" keeps its "*".
    while len(rest) > 1 and rest[0].startswith("-") and "*" not in rest[0]:
        if rest[0] in GIT_VALUE_OPTIONS:
            if "*" in rest[1]:
                break
            rest = rest[1:]
        rest = rest[1:]
    return " ".join(["git", *rest])


def _runs_anything(pattern):
    """True when the wildcard can stand for a whole command line (see docs/CONTRACT.md)."""
    if not pattern.strip("*: "):
        return True
    if "*" not in pattern:
        return False
    head = pattern.split("*", 1)[0]
    return _command_open(head.split(), glued=not head[-1:].isspace())


def _command_open(words, glued):
    """True when the words before the wildcard leave the command to it."""
    while words and ASSIGNMENT.match(words[0]):
        words = words[1:]
    if not words or (len(words) == 1 and glued):
        # The wildcard is the program or part of its name, as in "FOO=1 *" or "py*".
        return True
    program, rest = PurePosixPath(words[0]).name, words[1:]
    if program in COMMAND_RUNNERS:
        return True
    if program in SUBCOMMAND_RUNNERS:
        runner = next((index for index, word in enumerate(rest) if word in SUBCOMMAND_RUNNERS[program]), None)
        if runner is None:
            # The subcommand itself is open: "npm:*", "npm --prefix . *", "docker compose *".
            return any(not left or (glued and len(left) == 1)
                       for left in _skip_options(rest, SUBCOMMAND_GROUPS))
        for after in _skip_options(rest[runner + 1:], ()):
            # docker and kubectl run in a container or pod named first: "docker exec app *".
            commands = _skip_options(after[1:], ()) if program in CONTAINER_RUNNERS else [after]
            if any(_command_open(command, glued) for command in commands):
                return True
        return False
    # Only options between an interpreter and the wildcard: "python3.12 *", "bash -c*", "git -c *".
    return (re.sub(r"[\d.]+$", "", program) in OPTION_RUNNERS
            and all(word.startswith("-") for word in rest))


def _skip_options(words, groups):
    """Every remainder after leading options and group words, reading an option without "=" with and without a value."""
    if not words or not (words[0].startswith("-") or words[0] in groups):
        return [words]
    takes_value = words[0].startswith("-") and "=" not in words[0] and words[0] != "--" and words[1:2]
    return _skip_options(words[1:], groups) + (_skip_options(words[2:], groups) if takes_value else [])


def _broad_allow(rule, proposed):
    """True when a Bash allow rule is unrestricted or covers a rule the proposal asks or denies."""
    pattern = _bash_pattern(rule)
    if pattern is None:
        return False
    if _runs_anything(pattern):
        return True
    covers = re.compile(".*".join(map(re.escape, pattern.split("*"))), re.DOTALL)
    return any(covers.fullmatch(target) for target in map(_bash_pattern, proposed) if target is not None)


@contextmanager
def _directory_at(root, parts):
    if any(part in ("", "/", ".", "..") for part in parts):
        raise ValueError("Expected a relative directory path")
    directory = os.open(root, DIRECTORY_FLAGS)
    try:
        for part in parts:
            child = os.open(part, DIRECTORY_FLAGS, dir_fd=directory)
            os.close(directory)
            directory = child
        yield directory
    finally:
        os.close(directory)


def is_empty_directory(root, relative):
    with _directory_at(root, PurePosixPath(relative).parts) as directory:
        with os.scandir(directory) as entries:
            return next(entries, None) is None


def read_editable(root, relative):
    """Read a bounded regular file through a chain of directory descriptors."""
    parts = PurePosixPath(relative).parts
    if not parts or parts[-1] in ("", "/", ".", ".."):
        raise ValueError("Expected a relative file path")
    with _directory_at(root, parts[:-1]) as directory:
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        with os.fdopen(fd, "rb") as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_EDIT_BYTES:
                raise ValueError("Existing file is not regular or exceeds the read limit")
            data = handle.read(MAX_EDIT_BYTES + 1)
            if len(data) > MAX_EDIT_BYTES:
                raise ValueError("Existing file exceeds the read limit")
            return data


def _marked_range(lines):
    markers = []
    fence = None
    raw_html = None
    for index, line in enumerate(lines):
        text = line.rstrip("\r\n")
        match = FENCE.fullmatch(text)
        html = RAW_HTML.match(text) if fence is None and raw_html is None else None
        if html:
            raw_html = f"</{html[1].lower()}>"
        if match and raw_html is None:
            delimiter, info = match.groups()
            if fence is None:
                fence = delimiter
            elif delimiter[0] == fence[0] and len(delimiter) >= len(fence) and not info.strip():
                fence = None
        if text.lstrip().startswith("<!-- init-pro:"):
            if fence is not None or raw_html is not None:
                raise ValueError("Discovery markers inside a code fence or raw HTML block are ambiguous")
            markers.append((index, text))
        if raw_html is not None and raw_html in text.lower():
            raw_html = None
    if [text for _, text in markers] != [BEGIN, END]:
        raise ValueError("Expected exactly one discovery section")
    return markers[0][0], markers[1][0]


def merge_discovery(original, generated):
    lines = original.decode("utf-8").splitlines(keepends=True)
    start, stop = _marked_range(lines)
    incoming = generated.splitlines(keepends=True)
    first, last = _marked_range(incoming)
    replacement = "".join(incoming[first:last + 1])
    if lines[start].endswith("\r\n"):
        replacement = replacement.replace("\n", "\r\n")
    elif lines[start].endswith("\r"):
        replacement = replacement.replace("\n", "\r")
    if not lines[stop].endswith(("\r", "\n")):
        replacement = replacement.rstrip("\r\n")
    merged = "".join(lines[:start]) + replacement + "".join(lines[stop + 1:])
    if len(merged.splitlines()) > 200:
        raise ValueError("The merged file exceeds the 200-line limit")
    return merged.encode("utf-8"), replacement


def _exact_number(convert):
    def parse(text):
        value = convert(text)
        if json.dumps(value) != text:
            raise ValueError("A number would change when the settings are rewritten")
        return value
    return parse


def merge_settings(original, generated):
    target = parse_package(original.decode("utf-8"))
    json.loads(original, parse_float=_exact_number(float), parse_int=_exact_number(int))
    if not isinstance(target, dict) or not isinstance(target.get("permissions"), dict):
        raise ValueError("Existing settings have no valid permissions object")
    permissions = target["permissions"]
    for key in ("allow", "ask", "deny"):
        rules = permissions.get(key, [])
        if not isinstance(rules, list) or any(not isinstance(rule, str) for rule in rules):
            raise ValueError("Existing permissions must contain string lists")
    policy = json.loads(generated)["permissions"]
    if permissions.get("defaultMode") == "bypassPermissions" or any(
            _broad_allow(rule, policy["ask"] + policy["deny"]) for rule in permissions.get("allow", [])):
        raise BroadPermissions(BROAD_PERMISSIONS)
    additions = {}
    for key in ("ask", "deny"):
        current = permissions.get(key, [])
        added = [rule for rule in policy[key] if rule not in current]
        if added:
            permissions[key] = current + added
            additions[key] = added
    # Validate strict JSON even when there is no change to propose.
    result = json.dumps(target, ensure_ascii=True, indent=2, allow_nan=False) + "\n"
    return (result.encode("utf-8") if additions else original), json.dumps(additions, indent=2)


def plan_merge(root, path, strategy, generated, results=None):
    try:
        original = read_editable(root, path)
        transform = {"managed_discovery": merge_discovery, "add_policy_rules": merge_settings}[strategy]
        result, preview = transform(original, generated)
    except BroadPermissions:
        return {"action": "review", "path": path, "reason": BROAD_PERMISSIONS}
    except (OSError, ValueError, RecursionError):
        return {"action": "review", "path": path,
                "reason": "The existing file could not be safely merged. Review it locally."}
    if result == original:
        return {"action": "skip", "path": path, "reason": "The existing file already matches the proposal."}
    if results is not None:
        results[path] = result
    return modify_action(path, strategy, original, result, preview)


LOCAL_IGNORE_RULES = ("CLAUDE.local.md", ".claude/settings.local.json", ".claude/.init-backup/")


def plan_ignore_edit(root, ignored, results=None):
    path = ".gitignore"
    additions = ["/" + rule for rule in LOCAL_IGNORE_RULES if rule.rstrip("/") not in ignored]
    if not additions:
        return {"action": "skip", "path": path, "reason": "Local artifacts are already ignored."}
    try:
        original = read_editable(root, path)
        original.decode("utf-8")
        if b"\0" in original:
            raise ValueError("Non-text ignore file")
    except (OSError, ValueError):
        return {"action": "review", "path": path, "reason": "Existing ignore rules require manual review."}
    newline = b"\r\n" if b"\r\n" in original else b"\n"
    preview = "\n".join(additions) + "\n"
    separator = newline if original and not original.endswith(b"\n") else b""
    result = original + separator + preview.encode().replace(b"\n", newline)
    checked = plan_ignore_status(root, LOCAL_IGNORE_RULES, proposed_root_rules=result)
    if checked is None or any(rule.rstrip("/") not in checked[0] for rule in LOCAL_IGNORE_RULES):
        return {"action": "review", "path": path,
                "reason": "The proposed root rules cannot be verified; check nested exceptions."}
    if results is not None:
        results[path] = result
    return modify_action(path, "append_local_ignores", original, result, preview)
