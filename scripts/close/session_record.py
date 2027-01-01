#!/usr/bin/env python3
# Module:      session_record.py
# Description: One small JSON record per session id (start time and folder), first write wins.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Read and create session records under <state>/close/sessions. Never overwrites.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-03)
#   QA round 1: a failing CLAUDE_ENV_FILE write no longer raises out of record_start
#   B-04: record_start, set_dead_links, prune_old, and the baseline keys in a new record
"""Usage:
    session_record.py read SESSION_ID
    session_record.py write-new SESSION_ID CWD

Exit codes: 0 done, 1 not found or already exists, 2 bad arguments or not set up.
Output is labels only: `session found`, `session none`, `session created`, `session exists`.
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit, state_dir, valid_session_id, write_atomic  # noqa: E402
from core.paths import NotSetUp  # noqa: E402

SESSIONS_DIR_NAME = "sessions"
ENV_FILE_VARIABLE = "CLAUDE_ENV_FILE"
RETENTION_DAYS = 30
SECONDS_PER_DAY = 86400
RECORD_FILE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}\.json$")


def _record_path(session_id: str) -> Path:
    return state_dir() / SESSIONS_DIR_NAME / (session_id + ".json")


def read(session_id: str) -> dict | None:
    """The stored record, or None when the id is not valid, the file is missing or it is not a JSON object."""
    if not valid_session_id(session_id):
        return None
    try:
        data = json.loads(_record_path(session_id).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def write_new(session_id: str, cwd: str) -> bool:
    """Create the record when none exists. True when this call created it, False when one was there.

    The record is written to a temp file and linked into place, so the first writer wins and a
    reader never sees half a file. Raises ValueError for a bad id.
    """
    if not valid_session_id(session_id):
        raise ValueError("bad session id")
    path = _record_path(session_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    now = time.time()
    body = json.dumps({
        "session_id": session_id,
        "cwd": str(cwd),
        "started": int(now),
        "start_epoch": int(now),
        "start_iso": datetime.fromtimestamp(now).astimezone().isoformat(timespec="seconds"),
        "dead_links": None,
        "dead_links_date": None,
    }, sort_keys=True)
    temp = path.with_name(path.name + ".tmp-%d" % os.getpid())
    temp.write_text(body + "\n", encoding="utf-8")
    try:
        os.link(str(temp), str(path))
    except FileExistsError:
        return False
    finally:
        temp.unlink()
    return True


def set_dead_links(session_id: str, count: int, keep_existing: bool = False) -> bool:
    """Store the dead link count and today's date in an existing record. False when nothing was stored.

    With keep_existing, a record that already holds a count is left alone (a resumed session keeps its baseline).
    """
    record = read(session_id)
    if record is None or (keep_existing and record.get("dead_links") is not None):
        return False
    record["dead_links"] = int(count)
    record["dead_links_date"] = datetime.now().astimezone().date().isoformat()
    write_atomic(_record_path(session_id), json.dumps(record, sort_keys=True) + "\n")
    return True


def record_start(payload: dict) -> str | None:
    """Handle a SessionStart payload: create the record and add the id to the env file.

    Returns the session id when the id was valid, else None (nothing written). A second call for the
    same id keeps the first record. The env line is appended once per call when CLAUDE_ENV_FILE is set.
    """
    if not isinstance(payload, dict):
        return None
    session_id = payload.get("session_id")
    if not valid_session_id(session_id):
        return None
    cwd = payload.get("cwd")
    write_new(session_id, cwd if isinstance(cwd, str) else "")
    env_file = os.environ.get(ENV_FILE_VARIABLE, "").strip()
    if env_file:
        try:
            with open(env_file, "a", encoding="utf-8") as handle:
                handle.write("export TG_SESSION_ID='%s'\n" % session_id)
        except OSError:
            pass  # the record exists; a failing env file must not skip the cost start or the link count
    return session_id


def prune_old(now: float | None = None) -> int:
    """Delete record files older than RETENTION_DAYS, only plain files named like a record. Returns the count."""
    folder = state_dir() / SESSIONS_DIR_NAME
    cutoff = (time.time() if now is None else now) - RETENTION_DAYS * SECONDS_PER_DAY
    removed = 0
    if not folder.is_dir():
        return removed
    for entry in folder.iterdir():
        if not RECORD_FILE_PATTERN.fullmatch(entry.name) or entry.is_symlink() or not entry.is_file():
            continue
        if entry.stat().st_mtime < cutoff:
            entry.unlink()
            removed += 1
    return removed


def main(argv: list[str]) -> int:
    try:
        if len(argv) == 2 and argv[0] == "read":
            record = read(argv[1])
            emit("session found" if record is not None else "session none")
            return EXIT_OK if record is not None else EXIT_FAIL
        if len(argv) == 3 and argv[0] == "write-new":
            created = write_new(argv[1], argv[2])
            emit("session created" if created else "session exists")
            return EXIT_OK if created else EXIT_FAIL
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except ValueError:
        emit("bad session id")
        return EXIT_USAGE
    emit("usage: session_record.py read ID | write-new ID CWD")
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
