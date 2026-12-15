"""Unified git diff parser supporting git patches, renames, binaries, and plain diff -u."""

from __future__ import annotations

import re

from diff_risk_gate.models import DiffParseError, FileDiff, Hunk

_GIT_DIFF_HEADER_RE = re.compile(r"^diff --git (?P<a>.+?) (?P<b>.+)$")
_HUNK_HEADER_RE = re.compile(
    r"^@@ -(?P<old_start>\d+)(?:,(?P<old_count>\d+))? "
    r"\+(?P<new_start>\d+)(?:,(?P<new_count>\d+))? @@(?P<header>.*)$"
)
_BINARY_FILES_RE = re.compile(r"^Binary files (?P<a>.+) and (?P<b>.+) differ$")


def _unquote_git_path(raw: str) -> str:
    """Decode git's C-style quoted path escapes and strip leading a/ or b/ prefixes."""
    value = raw.strip()
    if "\t" in value:
        # Plain unified diffs may append timestamps after a tab.
        value = value.split("\t", 1)[0].strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        inner = value[1:-1]
        value = bytes(inner, "utf-8").decode("unicode_escape")
    if value in {"/dev/null", "dev/null"}:
        return "/dev/null"
    if value.startswith(("a/", "b/")):
        return value[2:]
    return value


def _split_git_diff_paths(line: str) -> tuple[str, str]:
    """Split a 'diff --git <old> <new>' header line, handling quoted paths with spaces."""
    rest = line[len("diff --git ") :]
    tokens: list[str] = []
    idx = 0
    length = len(rest)

    while idx < length and len(tokens) < 2:
        while idx < length and rest[idx] == " ":
            idx += 1
        if idx >= length:
            break
        if rest[idx] == '"':
            end = idx + 1
            while end < length:
                if rest[end] == "\\" and end + 1 < length:
                    end += 2
                    continue
                if rest[end] == '"':
                    end += 1
                    break
                end += 1
            tokens.append(rest[idx:end])
            idx = end
        else:
            # Handle unquoted paths; if there are spaces in unquoted paths, find " b/".
            if len(tokens) == 0:
                split_marker = rest.find(" b/", idx)
                if split_marker != -1:
                    tokens.append(rest[idx:split_marker])
                    idx = split_marker + 1
                    continue
            next_space = rest.find(" ", idx)
            if next_space == -1 or len(tokens) == 1:
                tokens.append(rest[idx:])
                idx = length
            else:
                tokens.append(rest[idx:next_space])
                idx = next_space + 1

    if len(tokens) != 2:
        match = _GIT_DIFF_HEADER_RE.match(line)
        if not match:
            raise DiffParseError(f"Malformed git diff header: {line!r}")
        return _unquote_git_path(match.group("a")), _unquote_git_path(match.group("b"))
    return _unquote_git_path(tokens[0]), _unquote_git_path(tokens[1])


def parse_unified_diff(diff_text: str, *, strict: bool = False) -> list[FileDiff]:
    """Parse unified diff text into a list of FileDiff objects.

    Supports output from ``git diff``, ``git show``, and plain ``diff -u``.
    When ``strict=True``, raises ``DiffParseError`` on malformed hunk headers or
    non-empty text containing no valid diff headers.
    """
    if not diff_text or not diff_text.strip():
        return []

    lines = diff_text.splitlines()
    files: list[FileDiff] = []

    old_path: str | None = None
    new_path: str | None = None
    status = "modified"
    is_binary = False
    hunks: list[Hunk] = []

    in_file = False
    current_hunk_meta: tuple[int, int, int, int, str] | None = None
    added_lines: list[tuple[int, str]] = []
    removed_lines: list[tuple[int, str]] = []
    context_lines: list[str] = []
    old_lineno = 0
    new_lineno = 0

    def flush_hunk() -> None:
        nonlocal current_hunk_meta, added_lines, removed_lines, context_lines
        if current_hunk_meta is not None:
            o_start, o_count, n_start, n_count, header = current_hunk_meta
            hunks.append(
                Hunk(
                    old_start=o_start,
                    old_count=o_count,
                    new_start=n_start,
                    new_count=n_count,
                    header=header,
                    added_lines=tuple(added_lines),
                    removed_lines=tuple(removed_lines),
                    context_lines=tuple(context_lines),
                )
            )
            current_hunk_meta = None
            added_lines = []
            removed_lines = []
            context_lines = []

    def flush_file() -> None:
        nonlocal old_path, new_path, status, is_binary, hunks, in_file
        flush_hunk()
        if not in_file:
            return
        resolved_status = status
        if is_binary and resolved_status == "modified":
            resolved_status = "binary"
        elif old_path == "/dev/null" and new_path and new_path != "/dev/null":
            resolved_status = "added"
        elif new_path == "/dev/null" and old_path and old_path != "/dev/null":
            resolved_status = "deleted"
        files.append(
            FileDiff(
                old_path=None if old_path == "/dev/null" else old_path,
                new_path=None if new_path == "/dev/null" else new_path,
                status=resolved_status,
                is_binary=is_binary,
                hunks=tuple(hunks),
            )
        )
        old_path = None
        new_path = None
        status = "modified"
        is_binary = False
        hunks = []
        in_file = False

    idx = 0
    total = len(lines)
    while idx < total:
        line = lines[idx]

        if line.startswith("diff --git "):
            flush_file()
            in_file = True
            a_path, b_path = _split_git_diff_paths(line)
            old_path = a_path
            new_path = b_path
            idx += 1
            continue

        # Support plain `diff -u` blocks without a `diff --git` header.
        if (
            line.startswith("--- ")
            and current_hunk_meta is None
            and idx + 1 < total
            and lines[idx + 1].startswith("+++ ")
        ):
            if not in_file:
                in_file = True
            old_path = _unquote_git_path(line[4:])
            new_path = _unquote_git_path(lines[idx + 1][4:])
            idx += 2
            continue

        if in_file and current_hunk_meta is None:
            if line.startswith("new file mode "):
                status = "added"
                idx += 1
                continue
            if line.startswith("deleted file mode "):
                status = "deleted"
                idx += 1
                continue
            if line.startswith("rename from "):
                status = "renamed"
                old_path = _unquote_git_path(line[len("rename from ") :])
                idx += 1
                continue
            if line.startswith("rename to "):
                status = "renamed"
                new_path = _unquote_git_path(line[len("rename to ") :])
                idx += 1
                continue
            if line.startswith("GIT binary patch") or _BINARY_FILES_RE.match(line):
                is_binary = True
                idx += 1
                continue
            if line.startswith("--- "):
                old_path = _unquote_git_path(line[4:])
                idx += 1
                continue
            if line.startswith("+++ "):
                new_path = _unquote_git_path(line[4:])
                idx += 1
                continue

        if line.startswith("@@ "):
            if not in_file:
                if strict:
                    raise DiffParseError(f"Encountered hunk header before file header: {line!r}")
                idx += 1
                continue
            match = _HUNK_HEADER_RE.match(line)
            if not match:
                if strict:
                    raise DiffParseError(f"Malformed hunk header: {line!r}")
                idx += 1
                continue
            flush_hunk()
            o_start = int(match.group("old_start"))
            o_count = int(match.group("old_count") or "1")
            n_start = int(match.group("new_start"))
            n_count = int(match.group("new_count") or "1")
            header = match.group("header").strip()
            current_hunk_meta = (o_start, o_count, n_start, n_count, header)
            old_lineno = o_start
            new_lineno = n_start
            idx += 1
            continue

        if current_hunk_meta is not None:
            if line.startswith("+") and not line.startswith("+++ "):
                added_lines.append((new_lineno, line[1:]))
                new_lineno += 1
            elif line.startswith("-") and not line.startswith("--- "):
                removed_lines.append((old_lineno, line[1:]))
                old_lineno += 1
            elif line.startswith(" "):
                context_lines.append(line[1:])
                old_lineno += 1
                new_lineno += 1
            elif line.startswith("\\ No newline at end of file"):
                pass
            elif line == "":
                # Some patch tools emit blank lines without leading space for empty context lines.
                context_lines.append("")
                old_lineno += 1
                new_lineno += 1
            elif line.startswith("--- ") and idx + 1 < total and lines[idx + 1].startswith("+++ "):
                # Next file in plain unified diff without `diff --git`.
                flush_file()
                continue
            else:
                # Non-hunk metadata or trailing commit footer ends current hunk.
                flush_hunk()
            idx += 1
            continue

        idx += 1

    flush_file()

    if strict and not files:
        raise DiffParseError("Input did not contain any valid unified diff entries.")
    return files
