#!/usr/bin/env python3
# Module:      health_baseline.py
# Description: Dead link baseline for a session. Records the count at session start and compares at close.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Reads the vault through vault_health (standard library only, no search model). Writes only
#              the dead_links fields of the session record.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-04)
"""Usage:
    health_baseline.py record [--session ID]
    health_baseline.py check [--session ID]

The session id comes from TG_SESSION_ID unless --session is given.
Output: `baseline recorded N`, `ok dead links 5 to 5`, `fail dead links rose from 5 to 7`,
`fail no baseline`. Exit codes: 0 done or pass, 1 fail, 2 bad arguments or not set up.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit, valid_session_id  # noqa: E402
from core.paths import NotSetUp  # noqa: E402
import session_record  # noqa: E402

SESSION_ENV_VARIABLE = "TG_SESSION_ID"
SEARCH_DIR = Path(__file__).resolve().parents[1] / "search"
NO_BASELINE = "no baseline"


def count_dead_links() -> int | None:
    """The number of dead link targets in the vault, or None when the vault cannot be scanned."""
    try:
        sys.path.insert(0, str(SEARCH_DIR))
        import vault_health
        vault_health._setup()
        if not vault_health.VAULT.is_dir():
            return None
        return int(vault_health.check_dead_links()["total_missing"])
    except Exception:
        return None


def record(session_id: str) -> int:
    """Count the dead links now and store the count in the session record. Returns an exit code."""
    count = count_dead_links()
    if count is None:
        return EXIT_FAIL
    if session_record.read(session_id) is None:
        session_record.write_new(session_id, os.getcwd())
    return EXIT_OK if session_record.set_dead_links(session_id, count) else EXIT_FAIL


def check(session_id: str, cwd: str | None = None) -> tuple[bool, str]:
    """Compare the current dead link count with the session baseline. Returns (passed, reason)."""
    stored = session_record.read(session_id)
    if stored is None or not isinstance(stored.get("dead_links"), int) or isinstance(stored.get("dead_links"), bool):
        return False, NO_BASELINE
    here = os.path.realpath(cwd if cwd is not None else os.getcwd())
    if os.path.realpath(str(stored.get("cwd", ""))) != here:
        return False, NO_BASELINE + ": session folder differs"
    baseline = stored["dead_links"]
    current = count_dead_links()
    if current is None:
        return False, "dead link count failed"
    if current > baseline:
        return False, "dead links rose from %d to %d" % (baseline, current)
    return True, "dead links %d to %d" % (baseline, current)


def _session_id(args: list[str]) -> tuple[str | None, bool]:
    """The id from --session or the environment, and whether the arguments were well formed."""
    if args == []:
        return os.environ.get(SESSION_ENV_VARIABLE, ""), True
    if len(args) == 2 and args[0] == "--session":
        return args[1], True
    return None, False


def main(argv: list[str]) -> int:
    if not argv or argv[0] not in ("record", "check"):
        emit("usage: health_baseline.py record|check [--session ID]")
        return EXIT_USAGE
    session_id, well_formed = _session_id(argv[1:])
    if not well_formed:
        emit("usage: health_baseline.py record|check [--session ID]")
        return EXIT_USAGE
    try:
        if argv[0] == "check":
            passed, reason = check(session_id) if valid_session_id(session_id) else (False, NO_BASELINE)
            emit(("ok " if passed else "fail ") + reason)
            return EXIT_OK if passed else EXIT_FAIL
        if not valid_session_id(session_id):
            emit("bad session id")
            return EXIT_USAGE
        code = record(session_id)
        emit("baseline recorded" if code == EXIT_OK else "baseline failed")
        return code
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
