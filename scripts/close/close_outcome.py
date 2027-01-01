#!/usr/bin/env python3
# Module:      close_outcome.py
# Description: The four outcome checks run after a ticket close. One pass or fail line per check.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Read only. Reads the ticket folder, the specs session tree and the session record.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-12)
"""Usage:
    close_outcome.py KEY

Checks: 1 status and terminal_status set and agreeing, 2 shipped record exists, 3 no live session
logs remain, 4 dead links did not rise since the session start (session id from TG_SESSION_ID).
Output: `pass 1 status set`, `fail 2 shipped record missing`. No file text is printed.
Exit codes: 0 all pass, 1 any fail, 2 ticket folder missing, bad arguments or not set up.
"""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "state"))
sys.path.insert(0, str(HERE.parents[1] / "hooks"))

import gate_rules  # noqa: E402
import health_baseline  # noqa: E402
import state_close  # noqa: E402
from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit  # noqa: E402
from core.paths import NotSetUp, get_path, ticket_folder  # noqa: E402
from status_words import ACCEPTED_TERMINAL  # noqa: E402

SHIPPED_DIR_NAME = "shipped"
SHIPPED_HEADING = "## What shipped"
SESSION_GLOB = "*-session-*.md"
SPECS_DIR_NAME = "specs"
SESSION_ENV_VARIABLE = "TG_SESSION_ID"
PASS, FAIL = "pass", "fail"


@dataclass(frozen=True)
class Result:
    """One check: ok, its short name and the fixed text printed after the number."""
    ok: bool
    label: str
    reason: str


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def check_status(folder: Path, key: str) -> Result:
    """Front matter status and terminal_status set, agreeing, and the body Status line the same word."""
    label = "status"
    text = _read(Path(folder) / f"{key}-state.md")
    if text is None:
        return Result(False, label, "state file unreadable")
    status = state_close.front_value(text, state_close.STATUS_KEY)
    terminal = state_close.front_value(text, state_close.TERMINAL_KEY)
    if not status or not terminal:
        return Result(False, label, "status not set")
    words = terminal.split()
    if status not in ACCEPTED_TERMINAL or words[0] != status:
        return Result(False, label, "status and terminal_status disagree")
    body = gate_rules.read_status(text)
    if not body.ok or body.value != status:
        return Result(False, label, "body Status line disagrees")
    return Result(True, label, "status set")


def check_shipped(folder: Path, key: str) -> Result:
    """A non empty shipped record with a What shipped heading exists in the ticket folder."""
    label = "shipped record"
    text = _read(Path(folder) / SHIPPED_DIR_NAME / f"{key}-shipped.md")
    if text is None or not text.strip():
        return Result(False, label, "shipped record missing")
    if SHIPPED_HEADING not in text.splitlines():
        return Result(False, label, "shipped record has no What shipped heading")
    return Result(True, label, "shipped record found")


def _live_logs(tree: Path) -> int:
    if not tree.is_dir():
        return 0
    return sum(1 for path in tree.glob(SESSION_GLOB) if path.is_file())


def check_logs(folder: Path, key: str, knowledge: Path) -> Result:
    """No session log is left directly in the ticket folder or in the specs tree of the ticket."""
    label = "session logs"
    count = _live_logs(Path(folder)) + _live_logs(Path(knowledge) / SPECS_DIR_NAME / key)
    if count:
        return Result(False, label, "live session logs remain: %d" % count)
    return Result(True, label, "no live session logs")


def check_links(session_id: str) -> Result:
    """Dead links did not rise since the baseline recorded at session start."""
    label = "dead links"
    if not session_id:
        return Result(False, label, health_baseline.NO_BASELINE)
    passed, reason = health_baseline.check(session_id)
    return Result(passed, label, reason)


def _run(check: Callable[[], Result], label: str) -> Result:
    try:
        return check()
    except NotSetUp:
        raise
    except Exception as error:
        return Result(False, label, type(error).__name__)


def run_checks(folder: Path, key: str, knowledge: Path, session_id: str) -> list[Result]:
    """The four results in order. An exception inside one check becomes its fail result."""
    return [
        _run(lambda: check_status(folder, key), "status"),
        _run(lambda: check_shipped(folder, key), "shipped record"),
        _run(lambda: check_logs(folder, key, knowledge), "session logs"),
        _run(lambda: check_links(session_id), "dead links"),
    ]


def main(argv: list[str]) -> int:
    if len(argv) != 1 or not state_close.KEY_PATTERN.match(argv[0]):
        emit("usage: close_outcome.py KEY")
        return EXIT_USAGE
    key = argv[0]
    try:
        folder = ticket_folder(key)
        if folder is None:
            emit("ticket folder not found")
            return EXIT_USAGE
        results = run_checks(folder, key, get_path("knowledge"), os.environ.get(SESSION_ENV_VARIABLE, ""))
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    for number, result in enumerate(results, start=1):
        emit("%s %d %s" % (PASS if result.ok else FAIL, number, result.reason))
    return EXIT_OK if all(result.ok for result in results) else EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
