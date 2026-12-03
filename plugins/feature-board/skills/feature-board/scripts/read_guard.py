#!/usr/bin/env python3
"""Read guard for the feature board's agent sessions.

Every executor calls it before a tool runs: Claude Code and Codex as a PreToolUse command hook, OpenCode through the
board's plugin. It reads the hook payload on stdin ({"tool_name", "tool_input", "session_id", "cwd"}), and blocks a
call with exit code 2 and the reason on stderr when it would:

- read a file the role may not read (`deny_read` patterns, such as `*.png` or `*/feature_list.json`);
- read more than `max_lines` lines of a file at once, with the read tool or with cat, nl, head, tail or sed in a shell;
- read again lines it already read in this session from a file that has not changed since.

Its settings come from the FEATURE_BOARD_GUARD environment variable, a JSON object with `max_lines`, `deny_read`,
`state`, the folder where it remembers each session's reads, and `log`, a JSON Lines file where it records every
call it checks and what it decided. Anything it cannot parse is allowed: it is a guard on
reading habits, not a sandbox.
"""
import fnmatch
import hashlib
import json
import os
import re
import shlex
import sys
from pathlib import Path

READ_TOOLS = {"read", "view", "view_image"}
SHELL_TOOLS = {"bash", "shell", "local_shell", "exec_command"}
WHOLE_FILE = {"cat", "nl", "less", "more", "bat"}
SEPARATORS = {"&&", "||", ";", "|", "&", "\n"}
REDIRECTS = {">", ">>", "<<", "<<<", "2>", "&>", "<", "1>", "2>>"}


def settings():
    try:
        value = json.loads(os.environ.get("FEATURE_BOARD_GUARD") or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def binary(path):
    """Images and other binary files: the line limit does not apply to them."""
    try:
        with open(path, "rb") as handle:
            return b"\0" in handle.read(8192)
    except OSError:
        return False


def line_count(path):
    with open(path, "rb") as handle:
        return sum(1 for _ in handle)


def denied(path, patterns):
    """The first pattern that matches the path or its name, or None."""
    name = path.as_posix()
    return next((pattern for pattern in patterns
                 if fnmatch.fnmatch(name, pattern) or fnmatch.fnmatch(path.name, pattern)), None)


class Session:
    """The ranges of each file this session already read, with the file's modification time then."""

    def __init__(self, folder, session):
        self.path = Path(folder) / f"{hashlib.sha256(str(session).encode()).hexdigest()[:24]}.json" if folder else None
        try:
            self.reads = json.loads(self.path.read_text(encoding="utf-8")) if self.path and self.path.is_file() else {}
        except (OSError, ValueError):
            self.reads = {}

    def covered(self, path, start, end):
        stamp = path.stat().st_mtime_ns
        return next(((first, last) for first, last, when in self.reads.get(str(path), [])
                     if when == stamp and first <= start and end <= last), None)

    def record(self, path, start, end):
        if not self.path:
            return
        stamp = path.stat().st_mtime_ns
        kept = [item for item in self.reads.get(str(path), []) if item[2] == stamp]
        self.reads[str(path)] = kept + [[start, end, stamp]]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.reads), encoding="utf-8")
        except OSError:
            pass


class Guard:
    def __init__(self, config, session, cwd):
        self.limit = int(config.get("max_lines") or 0)
        self.patterns = [item for item in config.get("deny_read", []) if isinstance(item, str)]
        self.session = Session(config.get("state"), session)
        self.cwd = Path(cwd or os.getcwd())
        self.pending = []

    def file(self, name, cwd=None):
        path = Path(name).expanduser()
        path = path if path.is_absolute() else (cwd or self.cwd) / path
        return path.resolve() if path.is_file() else None

    def check(self, path, start=1, count=None):
        """The reason to block reading `count` lines of `path` from `start` (None: to the end), or None."""
        pattern = denied(path, self.patterns) if self.patterns else None
        if pattern:
            return (f"This role may not read {path.name} (`{pattern}`): it is not part of its job, or the workflow "
                    "CLI's context already gives the role what it needs from it.")
        if not self.limit or binary(path):
            return None
        try:
            lines = line_count(path)
        except OSError:
            return None
        start = max(1, start)
        end = lines if count is None else min(lines, start + count - 1)
        if end - start + 1 > self.limit:
            return (f"{path.name} has {lines} lines and this reads {end - start + 1} of them at once. Search it first "
                    f"(grep -n or rg) and read only the range you need, at most {self.limit} lines per read.")
        seen = self.session.covered(path, start, end)
        if seen:
            return (f"Lines {seen[0]}-{seen[1]} of {path.name} were already read in this session and the file has not "
                    "changed since: use what you read instead of reading it again.")
        self.pending.append((path, start, end))
        return None

    def read_tool(self, tool_input):
        name = tool_input.get("file_path") or tool_input.get("filePath") or tool_input.get("path")
        path = self.file(name) if isinstance(name, str) else None
        if not path:
            return None
        offset, limit = tool_input.get("offset"), tool_input.get("limit")
        start = int(offset) if isinstance(offset, (int, float)) and offset > 0 else 1
        return self.check(path, start, int(limit) if isinstance(limit, (int, float)) and limit > 0 else None)

    def shell(self, command, workdir=None):
        if isinstance(command, list):
            command = " ".join(command[2:]) if command[:2] in (["bash", "-lc"], ["bash", "-c"], ["sh", "-c"],
                                                                ["zsh", "-lc"]) else shlex.join(command)
        if not isinstance(command, str):
            return None
        try:
            lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|<>")
            lexer.whitespace_split = True
            tokens = list(lexer)
        except ValueError:
            return None
        cwd = self.file_dir(workdir) or self.cwd
        piped = False
        for words, separator in split(tokens):
            if not words:
                piped = separator == "|"
                continue
            if words[0] == "cd" and len(words) > 1:
                cwd = self.file_dir(words[1], cwd) or cwd
            # A command reading from a pipe prints what another produced, and one writing into a pipe is cut by the
            # next (`nl -ba f | sed -n 10,40p`): only a command that prints a file into the session is a read.
            reason = None if piped or separator == "|" else self.simple(words, cwd)
            if reason:
                return reason
            piped = separator == "|"
        return None

    def file_dir(self, name, cwd=None):
        if not isinstance(name, str):
            return None
        path = Path(name).expanduser()
        path = path if path.is_absolute() else (cwd or self.cwd) / path
        return path.resolve() if path.is_dir() else None

    def simple(self, words, cwd):
        """The reason to block one simple command that prints files, or None."""
        program, args = Path(words[0]).name, operands(words[1:])
        if program in WHOLE_FILE:
            files = [path for path in (self.file(arg, cwd) for arg in args if not arg.startswith("-")) if path]
            return next((reason for reason in (self.check(path) for path in files) if reason), None)
        if program in {"head", "tail"}:
            count, names = 10, []
            items = iter(args)
            for arg in items:
                if arg in {"-n", "--lines"}:
                    count = number(next(items, "10"))
                elif re.fullmatch(r"-n?\+?\d+", arg) or arg.startswith("--lines="):
                    count = number(arg.split("=")[-1].lstrip("-n"))
                elif not arg.startswith("-"):
                    names.append(arg)
            for path in filter(None, (self.file(name, cwd) for name in names)):
                lines = line_count(path)
                start = 1 if program == "head" else max(1, lines - count + 1)
                reason = self.check(path, start, count)
                if reason:
                    return reason
            return None
        if program == "sed" and "-n" in args:
            script = next((arg for arg in args if re.fullmatch(r"\d+(,\d+)?p", arg)), None)
            names = [arg for arg in args if not arg.startswith("-") and arg != script]
            if script:
                first, _, last = script[:-1].partition(",")
                start, end = int(first), int(last or first)
                for path in filter(None, (self.file(name, cwd) for name in names)):
                    reason = self.check(path, start, end - start + 1)
                    if reason:
                        return reason
        return None

    def decide(self, tool, tool_input):
        tool = (tool or "").lower()
        if not isinstance(tool_input, dict):
            return None
        if tool in READ_TOOLS:
            return self.read_tool(tool_input)
        if tool in SHELL_TOOLS:
            return self.shell(tool_input.get("command") or tool_input.get("cmd"), tool_input.get("workdir"))
        return None

    def commit(self):
        for path, start, end in self.pending:
            self.session.record(path, start, end)


def split(tokens):
    """Simple commands of a shell line, each with the separator that ends it."""
    words, skip = [], False
    for token in tokens:
        if token in SEPARATORS:
            yield words, token
            words, skip = [], False
        elif skip:
            skip = False
        elif token in REDIRECTS:
            skip = True
        else:
            words.append(token)
    yield words, None


def operands(args):
    return [arg for arg in args if arg]


def number(text):
    match = re.search(r"\d+", text or "")
    return int(match[0]) if match else 10


def record(config, payload, reason):
    if not config.get("log"):
        return
    entry = {"tool": payload.get("tool_name") or payload.get("tool"), "blocked": bool(reason), "reason": reason or ""}
    try:
        with open(config["log"], "a", encoding="utf-8") as handle:
            handle.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def main():
    try:
        payload = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return 0
    if not isinstance(payload, dict):
        return 0
    config = settings()
    guard = Guard(config, payload.get("session_id") or payload.get("sessionID") or "default", payload.get("cwd"))
    try:
        reason = guard.decide(payload.get("tool_name") or payload.get("tool"), payload.get("tool_input") or payload.get("args"))
    except (OSError, ValueError, TypeError):
        return 0
    record(config, payload, reason)
    if reason:
        print(reason, file=sys.stderr)
        return 2
    guard.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
