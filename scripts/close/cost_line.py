#!/usr/bin/env python3
# Module:      cost_line.py
# Description: Print this session's cost line, or `Cost: not tracked` when it cannot be shown for today.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Wraps scripts/core/session_cost.py. Picks the session by TG_SESSION_ID, never by newest file.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-09)
"""Usage:
    cost_line.py [--tasks TEXT]

Prints one line. Exit 0 always, except 2 for bad arguments.
"""
from __future__ import annotations

import glob
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import EXIT_OK, EXIT_USAGE, emit, valid_session_id  # noqa: E402

NOT_TRACKED = "Cost: not tracked"
SESSION_ENV = "TG_SESSION_ID"
CONFIG_ENV = "CLAUDE_CONFIG_DIR"
COST_SCRIPT = Path(__file__).resolve().parents[1] / "core" / "session_cost.py"
TIMEOUT_SECONDS = 30
DEFAULT_TASKS = "close"


def fresh_line(line: str, today: str) -> str:
    """The line itself when its first field is today's date, else `Cost: not tracked`."""
    first = line.split("|", 1)[0].strip()
    return line if first == today else NOT_TRACKED


def find_transcript(session_id: str) -> Path | None:
    """The one transcript for this session id under the Claude config folder, or None."""
    config = os.environ.get(CONFIG_ENV, "").strip()
    if not config or not valid_session_id(session_id):
        return None
    pattern = os.path.join(glob.escape(os.path.expanduser(config)), "projects", "*", session_id + ".jsonl")
    hits = sorted(glob.glob(pattern))
    return Path(hits[0]) if hits else None


def run_cost(transcript: Path, tasks: str) -> str:
    """The first output line of session_cost.py, or an empty string on any failure."""
    try:
        done = subprocess.run(
            [sys.executable, str(COST_SCRIPT), "--mode", "close", "--session-file", str(transcript),
             "--tasks", tasks],
            capture_output=True, text=True, timeout=TIMEOUT_SECONDS, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    if done.returncode != 0:
        return ""
    lines = [ln for ln in done.stdout.splitlines() if ln.strip()]
    return lines[0] if lines else ""


def build_line(tasks: str, today: str) -> str:
    transcript = find_transcript(os.environ.get(SESSION_ENV, ""))
    if transcript is None:
        return NOT_TRACKED
    line = run_cost(transcript, tasks)
    return fresh_line(line, today) if line else NOT_TRACKED


def main(argv: list[str]) -> int:
    tasks = DEFAULT_TASKS
    if argv:
        if len(argv) != 2 or argv[0] != "--tasks" or not argv[1].strip():
            emit("usage: cost_line.py [--tasks TEXT]")
            return EXIT_USAGE
        tasks = argv[1]
    emit(build_line(tasks, datetime.now().astimezone().strftime("%Y-%m-%d")))
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
