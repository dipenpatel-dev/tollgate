#!/usr/bin/env python3
# Module:      trajectory_sweep.py
# Description: Picks a unique trajectory file name for this session, and lists other sessions'
#              finished trajectory files that are still uncommitted.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Reads the trajectories folder and vault git status. Writes nothing.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-06)
"""Usage:
    trajectory_sweep.py name --skill session|ticket [--key KEY] [--session ID] [--day YYYY-MM-DD]
    trajectory_sweep.py finished [--min-age SECONDS] [--session ID]

`name` prints the path <trajectories>/YYYY-MM-DD-<skill>-<id8>.md. id8 is the first eight characters
of the session id (`--session`, else the TG_SESSION_ID variable), else a random six hex digits.
It never lists existing files. --key is checked and not used in the name.
`finished` prints the vault relative path of each regular, non symlink file named YYYY-MM-DD-*.md in
the trajectories folder that git shows as changed, is not this session's file and was last modified
FINISHED_AFTER_SECONDS or more ago. With vault mode `none` it prints nothing.
Exit codes: 0 done, 1 never, 2 bad arguments or not set up.
"""
from __future__ import annotations

import datetime
import os
import re
import secrets
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit, valid_session_id  # noqa: E402
from core.paths import NotSetUp, get_path, vault_git_mode  # noqa: E402

FINISHED_AFTER_SECONDS = 3600  # another session's file this old counts as finished
SKILLS = ("session", "ticket")
ID_LENGTH = 8
RANDOM_BYTES = 3
SESSION_ENV = "TG_SESSION_ID"
KEY_PATTERN = re.compile(r"^[A-Za-z]+-[0-9]+$")
DAY_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}$")
FILE_PATTERN = re.compile(r"^\d{4}-\d{2}-\d{2}-.+\.md$")
GIT_TIMEOUT_SECONDS = 30
USAGE = ("usage: trajectory_sweep.py name --skill session|ticket [--key KEY] [--session ID] [--day D]"
         " | finished [--min-age SECONDS] [--session ID]")


def short_id(session_id: str | None) -> str:
    """First eight characters of a valid session id, else six random hex digits."""
    if session_id and valid_session_id(session_id):
        return session_id[:ID_LENGTH]
    return secrets.token_hex(RANDOM_BYTES)


def _options(argv: list[str], allowed: tuple[str, ...]) -> dict[str, str] | None:
    """Parse `--name value` pairs. None when anything else is given."""
    if len(argv) % 2:
        return None
    found: dict[str, str] = {}
    for flag, value in zip(argv[0::2], argv[1::2]):
        if flag not in allowed or flag in found:
            return None
        found[flag] = value
    return found


def _changed_paths(vault: Path, folder: Path) -> set[str]:
    """Vault relative paths git lists as changed or untracked under folder."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}  # a stray GIT_DIR must not redirect us
    done = subprocess.run(["git", "-C", str(vault), "--literal-pathspecs", "status", "--porcelain", "-z", "-uall",
                           "--", str(folder)],
                          capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS, env=env)
    if done.returncode != 0:
        return set()
    tokens = done.stdout.split("\0")
    paths: set[str] = set()
    skip = False
    for token in tokens:
        if skip:
            skip = False
            continue
        if len(token) > 3:
            paths.add(token[3:])
            skip = token[0] in "RC"
    return paths


def finished(folder: Path, vault: Path, min_age: int, session_id: str | None) -> list[str]:
    """Vault relative paths of other sessions' finished, still uncommitted trajectory files."""
    own = short_id(session_id) if session_id and valid_session_id(session_id) else None
    dirty = _changed_paths(vault, folder)
    now = time.time()
    result: list[str] = []
    for item in sorted(folder.iterdir()):
        if not FILE_PATTERN.match(item.name) or item.is_symlink() or not item.is_file():
            continue
        if own and item.stem.endswith("-" + own):
            continue
        relative = item.relative_to(vault).as_posix()
        if relative in dirty and now - item.stat().st_mtime >= min_age:
            result.append(relative)
    return result


def _run_name(argv: list[str]) -> int:
    opts = _options(argv, ("--skill", "--key", "--session", "--day"))
    if opts is None or opts.get("--skill") not in SKILLS:
        emit(USAGE)
        return EXIT_USAGE
    day = opts.get("--day", datetime.date.today().isoformat())
    key = opts.get("--key")
    if not DAY_PATTERN.fullmatch(day) or (key is not None and not KEY_PATTERN.fullmatch(key)):
        emit(USAGE)
        return EXIT_USAGE
    session_id = opts.get("--session", os.environ.get(SESSION_ENV))
    name = "%s-%s-%s.md" % (day, opts["--skill"], short_id(session_id))
    emit(str(get_path("trajectories") / name))
    return EXIT_OK


def _run_finished(argv: list[str]) -> int:
    opts = _options(argv, ("--min-age", "--session"))
    if opts is None or not opts.get("--min-age", "0").isdigit():
        emit(USAGE)
        return EXIT_USAGE
    min_age = int(opts.get("--min-age", FINISHED_AFTER_SECONDS))
    vault = get_path("vault")
    folder = get_path("trajectories")
    if vault_git_mode() == "none" or not folder.is_dir():
        return EXIT_OK
    session_id = opts.get("--session", os.environ.get(SESSION_ENV))
    for line in finished(folder, vault, min_age, session_id):
        emit(line)
    return EXIT_OK


def main(argv: list[str]) -> int:
    try:
        if argv and argv[0] == "name":
            return _run_name(argv[1:])
        if argv and argv[0] == "finished":
            return _run_finished(argv[1:])
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except (OSError, subprocess.SubprocessError):
        return EXIT_OK
    emit(USAGE)
    return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
