#!/usr/bin/env python3
# Module:      state_close.py
# Description: Writes the terminal status of a ticket into its state file: front matter status,
#              front matter terminal_status and the body Status line, in one atomic write.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       One ticket state file. Idempotent: a ticket that already has a terminal_status is left alone.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-05)
"""Usage:
    state_close.py KEY --terminal WORD --date YYYY-MM-DD

Exit codes: 0 written or already set, 1 refused (invalid word or date, bad status lines, bad front
matter), 2 not set up, no state file or bad arguments. Output is one plain line, never file text.
"""
from __future__ import annotations

import argparse
import contextlib
import datetime
import os
import re
import sys
from pathlib import Path
from typing import Iterator

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "state"))
sys.path.insert(0, str(HERE.parents[1] / "hooks"))

import gate_rules  # noqa: E402
from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit  # noqa: E402
from core.paths import NotSetUp, get_path, ticket_folder  # noqa: E402
from state_file_io import LOCK_SUFFIX, locked_state, write_state_atomic  # noqa: E402
from status_words import TERMINAL_WORDS  # noqa: E402

STATUS_KEY = "status"
TERMINAL_KEY = "terminal_status"
BODY_PREFIX = gate_rules.STATUS_PREFIX
NO_VALUES = ("", "null", "~")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
KEY_PATTERN = re.compile(r"^[A-Za-z]+-\d+$")
FENCE = "---"
MSG_NO_STATE = "no state file"
MSG_INVALID_WORD = "invalid terminal word"
MSG_INVALID_DATE = "invalid date"
MSG_BAD_STATUS = "bad status lines"
MSG_BAD_FRONT = "bad front matter"


class CloseError(Exception):
    """A refusal with its exit code. The text is a fixed label, never file text."""

    def __init__(self, message: str, code: int = EXIT_FAIL) -> None:
        super().__init__(message)
        self.message = message
        self.code = code


@contextlib.contextmanager
def locked_clean(path: Path) -> Iterator[None]:
    """locked_state, then remove the sibling lock file it created. A lock file that existed before
    the call is left alone, and a failed removal never fails the caller."""
    lock = Path(str(path) + LOCK_SUFFIX)
    existed = os.path.lexists(lock)
    try:
        with locked_state(str(path)):
            yield
    finally:
        if not existed and not lock.is_symlink():
            try:
                lock.unlink()
            except OSError:
                pass


def state_path(key: str, tickets_root: Path | None = None) -> Path | None:
    """The state file of a ticket, or None when the ticket folder or the file is missing."""
    folder = ticket_folder(key, tickets_root)
    if folder is None:
        return None
    path = folder / f"{key}-state.md"
    return path if path.is_file() else None


def _front_end(lines: list[str]) -> int | None:
    """Index of the closing fence line of the front matter, or None when there is no front matter."""
    if not lines or lines[0].strip() != FENCE:
        return None
    for index in range(1, len(lines)):
        if lines[index].strip() == FENCE:
            return index
    return None


def _key_value(line: str, key: str) -> str | None:
    match = re.match(r"^%s\s*:\s*(.*)$" % re.escape(key), line.rstrip("\r\n"))
    if match is None:
        return None
    return match.group(1).split("#")[0].strip().strip("\"'")


def front_value(text: str, key: str) -> str | None:
    """The value of a top level front matter key, None when absent. Null forms give an empty string."""
    lines = text.splitlines(keepends=True)
    end = _front_end(lines)
    if end is None:
        return None
    for line in lines[1:end]:
        value = _key_value(line, key)
        if value is not None:
            return "" if value.lower() in NO_VALUES else value
    return None


def _ending(line: str) -> str:
    return "\r\n" if line.endswith("\r\n") else "\n"


def _set_front(lines: list[str], end: int, key: str, value: str) -> int:
    """Replace the first line of key inside the front matter, or insert one before the closing fence.
    Returns the new index of the closing fence."""
    for index in range(1, end):
        if _key_value(lines[index], key) is not None:
            lines[index] = f"{key}: {value}{_ending(lines[index])}"
            return end
    lines.insert(end, f"{key}: {value}{_ending(lines[end])}")
    return end + 1


def _outside_fence_flags(lines: list[str]) -> list[bool]:
    """For each line, True when it is not inside a fenced code block (same rules as the arch gate)."""
    flags: list[bool] = []
    open_fence = None
    for line in lines:
        text = line.rstrip("\r\n")
        if open_fence is None:
            open_fence = gate_rules._fence_open(text)
            flags.append(open_fence is None)
        else:
            flags.append(False)
            if gate_rules._fence_closes(text, open_fence[0], open_fence[1]):
                open_fence = None
    return flags


def _status_lines(lines: list[str]) -> list[int]:
    flags = _outside_fence_flags(lines)
    return [i for i, line in enumerate(lines) if flags[i] and line.startswith(BODY_PREFIX)]


def _first_heading(lines: list[str], start: int) -> int | None:
    flags = _outside_fence_flags(lines)
    for index in range(start, len(lines)):
        if flags[index] and lines[index].startswith("#"):
            return index
    return None


def _set_body(lines: list[str], end: int, word: str) -> None:
    found = _status_lines(lines)
    values = {lines[i][len(BODY_PREFIX):].strip() for i in found}
    if len(values) > 1:
        raise CloseError(MSG_BAD_STATUS)
    if found:
        for index in found:
            lines[index] = f"{BODY_PREFIX} {word}{_ending(lines[index])}"
        return
    heading = _first_heading(lines, end + 1)
    at = heading + 1 if heading is not None else end + 1
    lines.insert(at, f"{BODY_PREFIX} {word}{_ending(lines[0])}")


def clean_word(word: str) -> str:
    """The trimmed, upper cased word, or a CloseError when it is not a terminal word."""
    cleaned = str(word).strip().upper()
    if cleaned not in TERMINAL_WORDS:
        raise CloseError(MSG_INVALID_WORD)
    return cleaned


def clean_date(date: str) -> str:
    """The date text when it is YYYY-MM-DD and a real day, else a CloseError."""
    text = str(date).strip()
    try:
        if not DATE_PATTERN.match(text):
            raise ValueError(text)
        datetime.date.fromisoformat(text)
    except ValueError:
        raise CloseError(MSG_INVALID_DATE) from None
    return text


def new_text(text: str, word: str, date: str) -> str:
    """The state file text with all three places set. Raises CloseError on bad status lines or front matter."""
    lines = text.splitlines(keepends=True)
    end = _front_end(lines)
    if end is None:
        raise CloseError(MSG_BAD_FRONT)
    _set_body(lines, end, word)
    end = _front_end(lines)
    end = _set_front(lines, end, STATUS_KEY, word)
    _set_front(lines, end, TERMINAL_KEY, f"{word} {date}")
    return "".join(lines)


def apply(folder: Path, key: str, word: str, date: str) -> str:
    """Set the terminal status of ticket key in its folder. Returns the one output line.
    Idempotent: when terminal_status is already set nothing is written."""
    path = Path(folder) / f"{key}-state.md"
    if not path.is_file():
        raise CloseError(MSG_NO_STATE, EXIT_USAGE)
    with locked_clean(path):
        text = path.read_bytes().decode("utf-8")  # bytes: keep CRLF as it is
        current = front_value(text, TERMINAL_KEY)
        if current:
            return f"terminal already set: {current}"
        word, date = clean_word(word), clean_date(date)
        write_state_atomic(str(path), new_text(text, word, date))
    return f"terminal written: {word} {date}"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="state_close", allow_abbrev=False, description="Write a terminal ticket status.")
    parser.add_argument("key")
    parser.add_argument("--terminal", required=True)
    parser.add_argument("--date", required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK
    if not KEY_PATTERN.match(args.key):
        emit("bad ticket key")
        return EXIT_USAGE
    try:
        folder = ticket_folder(args.key, get_path("tickets"))
        if folder is None:
            raise CloseError(MSG_NO_STATE, EXIT_USAGE)
        emit(apply(folder, args.key, args.terminal, args.date))
        return EXIT_OK
    except CloseError as exc:
        emit(exc.message)
        return exc.code
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except Exception as exc:  # no Python exception reaches the user
        emit(f"error {type(exc).__name__}")
        return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main())
