#!/usr/bin/env python3
"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: record the session start, the cost start line and the dead link baseline, silently
Ticket: TG-21 (B-04)
ChangeLog:
  - Created.

Trigger: SessionStart (startup, resume, clear)
Action: write one record per session id, add TG_SESSION_ID to CLAUDE_ENV_FILE, add the cost start stub,
        and start the dead link count in a detached child
On result: nothing. Stdout and stderr go to /dev/null from the first statement, no JSON is ever printed,
           and the process always exits 0 through os._exit so a failure never fails the session.
If filter: none
Options: --foreground counts the dead links in this process (tests). --count ID is the detached child.
"""
import os

_NULL_FD = os.open(os.devnull, os.O_RDWR)
os.dup2(_NULL_FD, 1)
os.dup2(_NULL_FD, 2)

import json  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
from pathlib import Path  # noqa: E402

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
CLOSE_DIR = SCRIPTS_DIR / "close"


def count_for(session_id: str) -> None:
    """Count the dead links and store the number in the session record."""
    import health_baseline
    import session_record
    count = health_baseline.count_dead_links()
    if count is not None:
        session_record.set_dead_links(session_id, count, keep_existing=True)


def start_child(session_id: str) -> None:
    """Run the dead link count in a child that outlives this process."""
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "--count", session_id],
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True, close_fds=True)


def add_cost_start(session_id: str) -> None:
    """Add the open cost ledger stub for this session."""
    from core import session_cost
    session_cost.run_start(session_id)


def attempt(step, *args) -> None:
    """Run one step. A failure of any kind (including a sys.exit inside a library) skips only that step."""
    try:
        step(*args)
    except BaseException:
        pass


def main(argv: list) -> None:
    sys.path.insert(0, str(SCRIPTS_DIR))
    sys.path.insert(0, str(CLOSE_DIR))
    import session_record
    if argv[:1] == ["--count"]:
        if len(argv) == 2 and session_record.valid_session_id(argv[1]):
            count_for(argv[1])
        return
    payload = json.loads(sys.stdin.read())
    session_id = session_record.record_start(payload)
    if session_id is None:
        return
    cwd = payload.get("cwd")
    if isinstance(cwd, str) and os.path.isdir(cwd):
        os.chdir(cwd)
    attempt(add_cost_start, session_id)
    attempt(count_for if "--foreground" in argv else start_child, session_id)
    attempt(session_record.prune_old)


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except BaseException:
        pass
    os._exit(0)
