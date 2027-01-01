#!/usr/bin/env python3
# Module:      final_state.py
# Description: The Final state section of a ticket state file: check that it exists, stamp the commit
#              it was written against, and run the chart check at most twice per close.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Reads and appends to <ticket folder>/KEY-state.md under the state file lock. Never
#              touches the front matter. The counter lives in <state>/close/sessions.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-11)
"""Usage:
    final_state.py KEY check
    final_state.py KEY stamp [--date YYYY-MM-DD]
    final_state.py KEY verify

check   prints `final state: present` (exit 0) or `final state: missing` (exit 1).
stamp   adds `Written against commit <sha> of <repo> on <date>.` once, at the end of the section.
verify  runs chart_check on the state file. Clean: exit 0. Findings on the first run: exit 1 and the
        findings, so the command fixes the charts and calls verify one last time. Findings left on
        the second run are written under the section as `Open chart findings: ...`, exit 0.
        Cannot finish (exit 2 of the checker, or no checker): `chart check unavailable`, exit 0.
        A third call does not run the checker again.

Exit codes: 0 done, 1 missing section or findings to fix, 2 bad arguments, not set up or no state file.
The environment variable TOLLGATE_CHART_CHECK names another checker program (used by tests).
"""
from __future__ import annotations

import contextlib
import datetime
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterator

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "hooks"))

from _common import (  # noqa: E402
    EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit, state_dir, valid_session_id, write_atomic,
)
from core.paths import NotSetUp, get_path, ticket_folder  # noqa: E402
from state_file_io import LOCK_SUFFIX, locked_state  # noqa: E402

HEADING = "## Final state"
STAMP_PREFIX = "Written against commit"
OPEN_PREFIX = "Open chart findings:"
CHART_ROLE = "diagram-analyst"
MAX_CHECK_RUNS = 2
CHECK_TIMEOUT_SECONDS = 60
GIT_TIMEOUT_SECONDS = 10
RC_CLEAN, RC_FINDINGS, RC_CANNOT = 0, 1, 2
UNKNOWN = "unknown"
KEY_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9]*-[0-9]+$")
FENCE_PATTERN = re.compile(r"^ {0,3}(`{3,}|~{3,})")
H2_PATTERN = re.compile(r"^## ")
DATE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
CHECK_ENV = "TOLLGATE_CHART_CHECK"
CHECKER = Path(__file__).resolve().parents[1] / "chart" / "chart_check"
Runner = Callable[[list], "subprocess.CompletedProcess"]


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


def _heading_range(text: str) -> tuple[int, int] | None:
    """Line index of the Final state heading and of the end of its section (exclusive), or None."""
    lines = text.split("\n")
    in_fence = False
    start = None
    for index, line in enumerate(lines):
        if FENCE_PATTERN.match(line):
            in_fence = not in_fence
        elif in_fence:
            continue
        elif start is None and line.rstrip() == HEADING:
            start = index
        elif start is not None and H2_PATTERN.match(line):
            return start, index
    return (start, len(lines)) if start is not None else None


def has_final_state(text: str) -> bool:
    """True when the text holds a `## Final state` heading outside a code fence."""
    return _heading_range(text) is not None


def _append_to_section(text: str, line: str) -> str:
    """Add one line at the end of the Final state section. The text is unchanged without a section."""
    found = _heading_range(text)
    if found is None:
        return text
    lines = text.split("\n")
    end = found[1]
    while end > found[0] + 1 and not lines[end - 1].strip():
        end -= 1
    lines[end:end] = ["", line]
    return "\n".join(lines)


def stamp(text: str, sha: str, repo: str, date: str) -> str:
    """Add `Written against commit <sha> of <repo> on <date>.` once. A second call changes nothing."""
    if STAMP_PREFIX in text:
        return text
    return _append_to_section(text, f"{STAMP_PREFIX} {sha} of {repo} on {date}.")


def add_open_findings(text: str, labels: str) -> str:
    """Add one `Open chart findings:` line to the section once."""
    if OPEN_PREFIX in text:
        return text
    return _append_to_section(text, f"{OPEN_PREFIX} {labels}")


def front_matter_value(text: str, name: str) -> str:
    """The value of `name: value` inside the leading front matter block, or an empty string."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return ""
    for line in lines[1:]:
        if line.strip() == "---":
            break
        key, sep, value = line.partition(":")
        if sep and key.strip() == name:
            return value.split(" #")[0].strip().strip("'\"")
    return ""


def _default_runner(argv: list) -> "subprocess.CompletedProcess":
    return subprocess.run(argv, capture_output=True, text=True, timeout=CHECK_TIMEOUT_SECONDS)


def run_chart_check(path: Path, role: str, key: str = "", runner: Runner | None = None) -> tuple[int, str]:
    """Run chart_check on one file. Returns (exit code, stdout). Any failure to run is exit 2."""
    program = os.environ.get(CHECK_ENV) or str(CHECKER)
    argv = [sys.executable, program, "--role", role]
    if key:
        argv += ["--ticket", key]
    argv += ["--require-chart", str(path)]
    try:
        done = (runner or _default_runner)(argv)
    except (OSError, subprocess.SubprocessError):
        return RC_CANNOT, ""
    return done.returncode, done.stdout or ""


def finding_labels(output: str) -> str:
    """The `chart N (line L): reason` lines of the checker output, joined by `; `. Never document text."""
    lines = [l.strip() for l in output.split("\n") if l.strip().startswith("chart ")]
    return "; ".join(lines) or "unspecified"


def _state_file(key: str) -> Path | None:
    folder = ticket_folder(key, get_path("tickets"))
    if folder is None:
        return None
    path = folder / f"{key}-state.md"
    return path if path.is_file() else None


def _counter_path(key: str) -> Path:
    session = os.environ.get("TG_SESSION_ID", "")
    name = session if valid_session_id(session) else key
    return state_dir() / "sessions" / f"{name}-charts.count"


def _read_count(path: Path) -> int:
    try:
        return max(0, int(path.read_text(encoding="utf-8").strip()))
    except (OSError, ValueError):
        return 0


def _short_sha(repo_dir: Path) -> str:
    try:
        done = subprocess.run(["git", "-C", str(repo_dir), "rev-parse", "--short", "HEAD"],
                              capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return UNKNOWN
    sha = done.stdout.strip()
    return sha if done.returncode == 0 and re.fullmatch(r"[0-9a-f]{4,40}", sha) else UNKNOWN


def _repo_sha(text: str) -> tuple[str, str]:
    """(sha, repo name) from the front matter `repo` under the repos folder. Unknown when it is not found."""
    repo = front_matter_value(text, "repo")
    if not repo or "/" in repo or repo.startswith("."):
        return UNKNOWN, repo or UNKNOWN
    try:
        folder = get_path("repos") / repo
    except NotSetUp:
        return UNKNOWN, repo
    return (_short_sha(folder) if folder.is_dir() else UNKNOWN), repo


def cmd_check(path: Path) -> int:
    present = has_final_state(path.read_text(encoding="utf-8"))
    emit("final state: present" if present else "final state: missing")
    return EXIT_OK if present else EXIT_FAIL


def cmd_stamp(path: Path, date: str) -> int:
    with locked_clean(path):
        text = path.read_text(encoding="utf-8")
        if not has_final_state(text):
            emit("final state: missing")
            return EXIT_FAIL
        sha, repo = _repo_sha(text)
        new = stamp(text, sha, repo, date)
        if new != text:
            write_atomic(path, new)
    emit("stamped" if new != text else "already stamped")
    return EXIT_OK


def _verify_missing(counter: Path, count: int) -> int:
    write_atomic(counter, str(count + 1) + "\n")
    if count == 0:
        emit("final state: missing, write it and run verify again")
        return EXIT_FAIL
    emit("no charts written")
    return EXIT_OK


def _verify_run(path: Path, key: str, counter: Path, count: int) -> int:
    code, output = run_chart_check(path, CHART_ROLE, key)
    write_atomic(counter, str(count + 1) + "\n")
    if code == RC_CLEAN:
        emit("charts: clean")
        return EXIT_OK
    if code != RC_FINDINGS:
        emit("chart check unavailable")
        return EXIT_OK
    if count + 1 < MAX_CHECK_RUNS:
        emit("charts: findings, fix them and run verify once more")
        emit(output.rstrip())
        return EXIT_FAIL
    with locked_clean(path):
        text = path.read_text(encoding="utf-8")
        write_atomic(path, add_open_findings(text, finding_labels(output)))
    emit("charts: findings left, recorded in the state file")
    return EXIT_OK


def cmd_verify(path: Path, key: str) -> int:
    counter = _counter_path(key)
    count = _read_count(counter)
    if count >= MAX_CHECK_RUNS:
        emit("chart check already ran twice")
        return EXIT_OK
    if not has_final_state(path.read_text(encoding="utf-8")):
        return _verify_missing(counter, count)
    return _verify_run(path, key, counter, count)


def _parse(argv: list[str]) -> tuple[str, str, str] | None:
    if len(argv) < 2 or not KEY_PATTERN.match(argv[0]) or argv[1] not in ("check", "stamp", "verify"):
        return None
    date = datetime.date.today().isoformat()
    rest = argv[2:]
    if rest and argv[1] == "stamp" and len(rest) == 2 and rest[0] == "--date" and DATE_PATTERN.match(rest[1]):
        date = rest[1]
    elif rest:
        return None
    return argv[0], argv[1], date


def main(argv: list[str]) -> int:
    parsed = _parse(argv)
    if parsed is None:
        emit("usage: final_state.py KEY check|stamp|verify")
        return EXIT_USAGE
    key, action, date = parsed
    try:
        path = _state_file(key)
        if path is None:
            emit("no state file")
            return EXIT_USAGE
        if action == "check":
            return cmd_check(path)
        return cmd_stamp(path, date) if action == "stamp" else cmd_verify(path, key)
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except (OSError, TimeoutError, UnicodeDecodeError):
        emit("final state: could not read or write the state file")
        return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
