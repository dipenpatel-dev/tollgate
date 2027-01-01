#!/usr/bin/env python3
# Module:      session_log.py
# Description: Adds an entry to the session log and keeps the log to the newest 20 entries.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Reads and rewrites <landing>/session-log.md (temp file plus replace).
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-06)
"""Usage:
    session_log.py append --entry-file FILE
    session_log.py cap

An entry starts at a line `## YYYY-MM-DD` and runs to the next one. The newest entry is first.
`append` puts the entry at the top. An entry with the same header and the same body is skipped.
An entry with the same header and a new body replaces the old one in place (the draft rewrite).
Both then cut the log to MAX_ENTRIES, removing the oldest (the last ones).
Output labels: `log appended`, `log unchanged`, `log replaced`, `log capped`, `log bad entry`.
Exit codes: 0 done, 1 bad or unreadable entry, 2 bad arguments or not set up.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit, write_atomic  # noqa: E402
from core.paths import NotSetUp, get_path  # noqa: E402

MAX_ENTRIES = 20
LOG_NAME = "session-log.md"
ENTRY_START = re.compile(r"^## \d{4}-\d{2}-\d{2}")


def split_log(text: str) -> tuple[str, list[str]]:
    """(preamble, entries). Each entry keeps its own header line and ends with a newline."""
    preamble: list[str] = []
    entries: list[list[str]] = []
    for line in text.splitlines(keepends=True):
        if ENTRY_START.match(line):
            entries.append([line])
        elif entries:
            entries[-1].append(line)
        else:
            preamble.append(line)
    return "".join(preamble), [_normalise("".join(parts)) for parts in entries]


def _normalise(entry: str) -> str:
    return entry.rstrip("\n") + "\n"


def _join(preamble: str, entries: list[str]) -> str:
    gap = "\n"
    return preamble + gap.join(entries)


def _header(entry: str) -> str:
    return entry.splitlines()[0].strip()


def cap_entries(text: str, keep: int = MAX_ENTRIES) -> str:
    """The log text with only the newest `keep` entries (the first ones)."""
    preamble, entries = split_log(text)
    return _join(preamble, entries[:keep])


def add_entry(text: str, entry: str) -> tuple[str, str]:
    """(new log text, outcome label) for adding one entry at the top, then capping."""
    preamble, entries = split_log(text)
    new = _normalise(entry)
    label = "log appended"
    for index, old in enumerate(entries):
        if _header(old) != _header(new):
            continue
        if old == new:
            return cap_entries(text), "log unchanged"
        entries[index] = new
        label = "log replaced"
        break
    else:
        entries.insert(0, new)
    return _join(preamble, entries[:MAX_ENTRIES]), label


def _log_path() -> Path:
    return get_path("landing") / LOG_NAME


def _read_log(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _run_append(entry_file: str) -> int:
    try:
        entry = Path(entry_file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        emit("log bad entry")
        return EXIT_FAIL
    if not ENTRY_START.match(entry):
        emit("log bad entry")
        return EXIT_FAIL
    path = _log_path()
    old = _read_log(path)
    new, label = add_entry(old, entry)
    if new != old:
        write_atomic(path, new)
    emit(label)
    return EXIT_OK


def _run_cap() -> int:
    path = _log_path()
    old = _read_log(path)
    new = cap_entries(old)
    if new != old:
        write_atomic(path, new)
    emit("log capped")
    return EXIT_OK


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 3 and argv[0] == "append" and argv[1] == "--entry-file":
            return _run_append(argv[2])
        if argv == ["cap"]:
            return _run_cap()
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except OSError:
        emit("log write failed")
        return EXIT_FAIL
    emit("usage: session_log.py append --entry-file FILE | cap")
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
