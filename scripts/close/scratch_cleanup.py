#!/usr/bin/env python3
# Module:      scratch_cleanup.py
# Description: Delete scratch folders that this session built, for a ticket that is finished, and that the state file does not cite.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Lists every child of the scratch root. Deletes only with --apply and only when all three conditions hold.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-09)
#   QA round 1: survive a removed cwd, keep a folder holding a file older than the session start
"""Usage:
    scratch_cleanup.py KEY [--apply]

One line per folder: `DELETE name` or `KEEP name (reason)`. Without --apply nothing is deleted.
Exit codes: 0 done, 2 bad arguments or the scratch root is not set up.

A folder is deleted only when (a) it was built this session, (b) the ticket is terminal and
(c) the state file cites neither its full path nor its name. "Built this session" means its birth time is after the
session start and no file inside is older than the start. An unknown session start keeps all.
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit, valid_session_id  # noqa: E402
from core.paths import NotSetUp, scratch_root, ticket_folder  # noqa: E402
import session_record  # noqa: E402

WALK_CAP = 5000
SESSION_ENV = "TG_SESSION_ID"
START_KEYS = ("start_epoch", "started")
TERMINAL_KEY = "terminal_status"
EMPTY_VALUES = {"", "~", "null", "none"}
KEEP_UNKNOWN = "session start unknown"
KEEP_NOT_TERMINAL = "ticket not terminal"
KEEP_OLD = "built before this session"
KEEP_CITED = "cited by the state file"
KEEP_SYMLINK = "symlink"
KEEP_NOT_DIR = "not a folder"
KEEP_OUTSIDE = "outside the scratch root"
KEEP_TOO_BIG = "too many entries to check"
KEEP_ERROR = "error"


@dataclass(frozen=True)
class Decision:
    action: str  # "DELETE" or "KEEP"
    reason: str


def decide(folder: Path, start_epoch: float | None, terminal: bool, cited_text: str) -> Decision:
    """Apply the three conditions. The cheap checks run first, so the folder is read only when needed."""
    if start_epoch is None:
        return Decision("KEEP", KEEP_UNKNOWN)
    if not terminal:
        return Decision("KEEP", KEEP_NOT_TERMINAL)
    birth = folder_birth(folder)
    if birth is None:
        return Decision("KEEP", KEEP_TOO_BIG)
    if birth < start_epoch:
        return Decision("KEEP", KEEP_OLD)
    oldest = oldest_file_mtime(folder)
    if oldest is None:
        return Decision("KEEP", KEEP_TOO_BIG)
    if oldest < start_epoch:
        return Decision("KEEP", KEEP_OLD)
    if str(folder) in cited_text or folder.name in cited_text:
        return Decision("KEEP", KEEP_CITED)
    return Decision("DELETE", "")


def folder_birth(folder: Path, use_birthtime: bool = True) -> float | None:
    """Birth time when the platform has it, else the oldest mtime of the folder and its files.

    Returns None when the folder holds more than WALK_CAP entries (the caller keeps it).
    """
    info = os.lstat(str(folder))
    if use_birthtime and hasattr(info, "st_birthtime"):
        return float(info.st_birthtime)
    oldest = info.st_mtime
    seen = 0
    for base, dirs, files in os.walk(str(folder)):
        for name in dirs + files:
            seen += 1
            if seen > WALK_CAP:
                return None
            try:
                oldest = min(oldest, os.lstat(os.path.join(base, name)).st_mtime)
            except OSError:
                continue
    return oldest


def oldest_file_mtime(folder: Path) -> float | None:
    """Oldest mtime of any file inside the folder (infinity when it holds no file).

    The portable guard: a folder that holds a file older than the session start was not
    built this session, whatever its birth time says. None when it holds too many entries.
    """
    oldest = float("inf")
    seen = 0
    for base, dirs, files in os.walk(str(folder)):
        for name in dirs + files:
            seen += 1
            if seen > WALK_CAP:
                return None
        for name in files:
            try:
                oldest = min(oldest, os.lstat(os.path.join(base, name)).st_mtime)
            except OSError:
                continue
    return oldest


def session_start() -> float | None:
    """Start time of this session from its record, or None when it cannot be known."""
    session_id = os.environ.get(SESSION_ENV, "")
    if not valid_session_id(session_id):
        return None
    record = session_record.read(session_id)
    if record is None:
        return None
    if not _cwd_matches(record.get("cwd")):
        return None
    for key in START_KEYS:
        value = record.get(key)
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            return float(value)
    return None


def _cwd_matches(recorded: object) -> bool:
    """A record from another folder belongs to another session. Same folder or a parent of the cwd passes."""
    if not isinstance(recorded, str) or not recorded:
        return True
    try:
        here = os.path.realpath(os.getcwd())
    except OSError:
        return False  # the cwd was removed: the session start cannot be matched, keep everything
    there = os.path.realpath(recorded)
    return here == there or here.startswith(there.rstrip(os.sep) + os.sep)


def read_state(key: str) -> tuple[bool, str]:
    """(terminal, full text) of the ticket's state file. A missing file is not terminal, empty text."""
    folder = ticket_folder(key)
    if folder is None:
        return False, ""
    path = folder / (folder.name + "-state.md")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False, ""
    return _terminal_in(text), text


def _terminal_in(text: str) -> bool:
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return False
    for line in lines[1:]:
        if line.strip() == "---":
            return False
        match = re.match(r"^" + TERMINAL_KEY + r"\s*:\s*(.*)$", line)
        if match:
            value = match.group(1).strip().strip("'\"").strip()
            return value.lower() not in EMPTY_VALUES
    return False


def evaluate(child: Path, root: Path, start: float | None, terminal: bool, text: str) -> Decision:
    """Structure checks first (symlink, non folder, escape), then decide(). Any exception becomes KEEP (error)."""
    try:
        if child.is_symlink():
            return Decision("KEEP", KEEP_SYMLINK)
        if not child.is_dir():
            return Decision("KEEP", KEEP_NOT_DIR)
        real = Path(os.path.realpath(str(child)))
        if real.parent != root or real.name != child.name:
            return Decision("KEEP", KEEP_OUTSIDE)
        return decide(child, start, terminal, text)
    except Exception:
        return Decision("KEEP", KEEP_ERROR)


def remove(child: Path, root: Path) -> Decision:
    """Delete one real folder inside the root. Re-checks the symlink and root rules right before."""
    try:
        real = Path(os.path.realpath(str(child)))
        if child.is_symlink() or not child.is_dir() or real.parent != root:
            return Decision("KEEP", KEEP_OUTSIDE)
        shutil.rmtree(str(real))
    except Exception:
        return Decision("KEEP", KEEP_ERROR)
    return Decision("DELETE", "")


def run(key: str, apply: bool) -> int:
    root = Path(os.path.realpath(str(scratch_root())))
    start = session_start()
    terminal, text = read_state(key)
    try:
        names = sorted(os.listdir(str(root)))
    except OSError:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    for name in names:
        child = root / name
        decision = evaluate(child, root, start, terminal, text)
        if decision.action == "DELETE" and apply:
            decision = remove(child, root)
        emit(("DELETE " if decision.action == "DELETE" else "KEEP ") + name
             + ("" if decision.action == "DELETE" else " (" + decision.reason + ")"))
    return EXIT_OK


def main(argv: list[str]) -> int:
    args = [a for a in argv if a != "--apply"]
    if len(args) != 1 or len(argv) - len(args) > 1:
        emit("usage: scratch_cleanup.py KEY [--apply]")
        return EXIT_USAGE
    try:
        return run(args[0], "--apply" in argv)
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
