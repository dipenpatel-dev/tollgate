#!/usr/bin/env python3
# Module:      capture_turns.py
# Description: Writes the session's turns to the daily conversation file, dropping any PHI turn whole.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Reads a turns JSON list on stdin. Appends to <conversations>/YYYY-MM-DD.jsonl and
#              updates <state>/close/capture-counter.json. Prints counts only, never turn text.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-06)
"""Usage:
    capture_turns.py [--day YYYY-MM-DD] < turns.json

Stdin is a JSON list of objects with `role` and `text`. A turn with PHI (phi_guard.scrub) or with
no text is dropped whole and counted. A turn already in the day file (same role and text hash) is
skipped. Output: `kept=N dropped=M`, `wrote <vault relative file>` when N is above 0 (so the close can scan
and commit it), plus `duplicate=K` when K is above 0.
Exit codes: 0 done (also with the folder missing or empty input), 1 bad turns json, 2 not set up.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cache"))

from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit, state_dir, write_atomic  # noqa: E402
from core.paths import NotSetUp, get_path  # noqa: E402

COUNTER_NAME = "capture-counter.json"
DAY_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
MISSING_FOLDER_LINE = "capture folder missing, nothing written"


class Counts(NamedTuple):
    kept: int
    dropped: int
    duplicate: int


def _turn_hash(role: object, text: object) -> str:
    return hashlib.sha256(("%s\n%s" % (role, text)).encode("utf-8")).hexdigest()


def _existing_hashes(day_file: Path) -> set[str]:
    """Hashes of the turns already in the day file. A line that is not a turn is ignored."""
    seen: set[str] = set()
    if not day_file.is_file():
        return seen
    for line in day_file.read_text(encoding="utf-8").splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        if isinstance(record, dict):
            seen.add(_turn_hash(record.get("role"), record.get("text")))
    return seen


def _usable(turn: object) -> bool:
    return isinstance(turn, dict) and isinstance(turn.get("text"), str) and bool(turn["text"].strip())


def capture(turns: list[dict], folder: Path, day: str) -> Counts:
    """Append the clean new turns to folder/day.jsonl. The folder must exist."""
    import phi_guard

    usable = [turn for turn in turns if _usable(turn)]
    clean, _ = phi_guard.scrub(usable, "close")
    dropped = len(turns) - len(clean)
    day_file = folder / (day + ".jsonl")
    seen = _existing_hashes(day_file)
    fresh: list[dict] = []
    for turn in clean:
        key = _turn_hash(turn.get("role"), turn.get("text"))
        if key not in seen:
            seen.add(key)
            fresh.append(turn)
    if fresh:
        with open(day_file, "a", encoding="utf-8") as handle:
            handle.write("".join(json.dumps(turn, ensure_ascii=False) + "\n" for turn in fresh))
    return Counts(len(fresh), dropped, len(clean) - len(fresh))


def _update_counter(counts: Counts) -> None:
    path = state_dir() / COUNTER_NAME
    total = {"kept": 0, "dropped": 0}
    try:
        stored = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(stored, dict):
            for name in total:
                value = stored.get(name)
                total[name] = value if isinstance(value, int) else 0
    except (OSError, ValueError):
        pass
    total["kept"] += counts.kept
    total["dropped"] += counts.dropped
    write_atomic(path, json.dumps(total) + "\n")


def _parse_day(argv: list[str]) -> str | None:
    if not argv:
        return datetime.date.today().isoformat()
    if len(argv) == 2 and argv[0] == "--day" and DAY_PATTERN.fullmatch(argv[1]):
        return argv[1]
    return None


def main(argv: list[str]) -> int:
    day = _parse_day(argv)
    if day is None:
        emit("usage: capture_turns.py [--day YYYY-MM-DD]")
        return EXIT_USAGE
    try:
        folder = get_path("conversations")
        if not folder.is_dir():
            emit(MISSING_FOLDER_LINE)
            return EXIT_OK
        raw = sys.stdin.read()
        if not raw.strip():
            emit("kept=0 dropped=0")
            return EXIT_OK
        try:
            turns = json.loads(raw)
        except ValueError:
            emit("bad turns json")
            return EXIT_FAIL
        if not isinstance(turns, list):
            emit("kept=0 dropped=0")
            return EXIT_OK
        counts = capture(turns, folder, day)
        _update_counter(counts)
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except OSError:
        emit("capture failed")
        return EXIT_FAIL
    emit("kept=%d dropped=%d" % (counts.kept, counts.dropped))
    if counts.kept:
        emit("wrote %s" % (folder / (day + ".jsonl")).relative_to(get_path("vault")).as_posix())
    if counts.duplicate:
        emit("duplicate=%d" % counts.duplicate)
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
