#!/usr/bin/env python3
# Module:      close_evidence.py
# Description: Decides whether a close is a ticket close or only a session close, from evidence.
#              Unclear evidence never produces a terminal word.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Read only. Reads the state file, runs gh and git read commands, prints one line.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-05)
"""Usage:
    close_evidence.py [KEY] [--word ticket] [--cwd DIR]

Output is one line:
    ticket KEY terminal=WORD source=state|board
    ticket KEY terminal=SHIPPED source=pr pr=NUMBER
    ticket KEY terminal=unreadable choices=A,B
    session reason=TEXT

Exit codes: 0 answer printed, 2 not set up or bad arguments.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "state"))

from _common import EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit  # noqa: E402
from core.paths import NotSetUp, get_path  # noqa: E402
from state_close import KEY_PATTERN, front_value, state_path  # noqa: E402
import status_words  # noqa: E402

SHIPPED_WORD = "SHIPPED"
PROTECTED_ENV = "TOLLGATE_PROTECTED_BRANCHES"  # same variable as hooks/guard_worktree_remove.sh
PROTECTED_DEFAULT = "main master"
LOOKUP_TIMEOUT_SECONDS = 20
PR_LIMIT = "100"
BRANCH_KEY = re.compile(r"^([A-Z]+-[0-9]+)/")
TICKET_WORD = "ticket"
REASON_NONE = "no merged pull request, no terminal status, no ticket word"
REASON_NO_TICKET = "no ticket in this session"
LOOKUP_FAILED = "lookup=failed"
UNREADABLE = "unreadable"


@dataclass(frozen=True)
class Evidence:
    """kind ticket: key and either word (with source) or word 'unreadable' with choices.
    kind session: reason."""
    kind: str
    key: str = ""
    word: str = ""
    source: str = ""
    choices: tuple[str, ...] = ()
    reason: str = ""
    pr: int = 0

    def line(self) -> str:
        if self.kind == "session":
            return f"session reason={self.reason}"
        if self.word == UNREADABLE:
            return f"ticket {self.key} terminal={UNREADABLE} choices={','.join(self.choices)}"
        extra = f" pr={self.pr}" if self.pr else ""
        return f"ticket {self.key} terminal={self.word} source={self.source}{extra}"


def infer_key(cwd: Path) -> str | None:
    """The ticket key from the branch name KEY/..., or None. Never raises."""
    try:
        done = subprocess.run(["git", "branch", "--show-current"], cwd=str(cwd), capture_output=True,
                              text=True, timeout=LOOKUP_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError):
        return None
    match = BRANCH_KEY.match(done.stdout.strip()) if done.returncode == 0 else None
    return match.group(1) if match else None


def protected_branches() -> tuple[str, ...]:
    """The protected branch names: TOLLGATE_PROTECTED_BRANCHES (blank or comma separated), default main master."""
    raw = os.environ.get(PROTECTED_ENV) or PROTECTED_DEFAULT
    return tuple(raw.replace(",", " ").split())


def _is_merged_pr(item: object, key: str, bases: tuple[str, ...]) -> int:
    """The pull request number when item is a pull request from a KEY/ branch into a protected base, else 0."""
    if not isinstance(item, dict):
        raise ValueError("not a pull request")
    number = item.get("number")
    if (str(item.get("headRefName", "")).startswith(key + "/") and item.get("baseRefName") in bases
            and isinstance(number, int) and not isinstance(number, bool)):
        return number
    return 0


def merged_pr_found(key: str, cwd: Path) -> int | None:
    """The number of a merged pull request from a branch starting KEY/ into a protected branch, 0 when
    there is none, None when the lookup failed (no gh, timeout, non zero exit, output that is not a list
    of pull requests). Never raises."""
    command = ["gh", "pr", "list", "--state", "merged", "--json", "headRefName,baseRefName,mergedAt,number",
               "--limit", PR_LIMIT]
    try:
        done = subprocess.run(command, cwd=str(cwd), capture_output=True, text=True,
                              timeout=LOOKUP_TIMEOUT_SECONDS)
        if done.returncode != 0:
            return None
        items = json.loads(done.stdout)
        if not isinstance(items, list):
            return None
        bases = protected_branches()
        return max((_is_merged_pr(item, key, bases) for item in items), default=0)
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _board_word(key: str, text: str, tickets_root: Path | None) -> str | None:
    raw = front_value(text, "status")
    if not raw:
        return None
    try:
        result = status_words.board_to_word(key.split("-", 1)[0], raw, tickets_root)
    except Exception:  # an unreadable board map is unclear evidence, not a crash
        return None
    return result.word if result.kind == status_words.KIND_TERMINAL else None


def _choices(prefix: str, tickets_root: Path | None) -> tuple[str, ...]:
    try:
        return tuple(status_words.choices(prefix, tickets_root))
    except Exception:
        return tuple(status_words.TERMINAL_WORDS)


def _state_text(key: str, tickets_root: Path | None) -> str:
    try:
        path = state_path(key, tickets_root)
        return path.read_text(encoding="utf-8") if path is not None else ""
    except (OSError, UnicodeDecodeError, NotSetUp):
        return ""


def _recorded_word(value: str | None) -> str | None:
    """The terminal word of a recorded `WORD DATE` value, a legacy word replaced by its current word.
    A word that is not a terminal word is no evidence."""
    if not value or not value.split():
        return None
    word = status_words.canonical(value.split()[0].upper())
    return word if word in status_words.TERMINAL_WORDS else None


def decide(key: str | None, cwd: Path, tickets_root: Path | None = None, word: str | None = None) -> Evidence:
    """The evidence order, first match wins: state terminal_status, merged pull request, board status,
    the word `ticket`, else a session close."""
    cwd = Path(cwd)
    key = key or infer_key(cwd)
    if not key:
        return Evidence("session", reason=REASON_NO_TICKET)
    text = _state_text(key, tickets_root)
    recorded = _recorded_word(front_value(text, "terminal_status"))
    if recorded:
        return Evidence("ticket", key=key, word=recorded, source="state")
    found = merged_pr_found(key, cwd)
    if found:
        return Evidence("ticket", key=key, word=SHIPPED_WORD, source="pr", pr=found)
    board = _board_word(key, text, tickets_root)
    if board:
        return Evidence("ticket", key=key, word=board, source="board")
    if word == TICKET_WORD:
        return Evidence("ticket", key=key, word=UNREADABLE,
                        choices=_choices(key.split("-", 1)[0], tickets_root))
    reason = REASON_NONE + (f" {LOOKUP_FAILED}" if found is None else "")
    return Evidence("session", reason=reason)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="close_evidence", allow_abbrev=False, description="Decide ticket close or session close.")
    parser.add_argument("key", nargs="?", default=None)
    parser.add_argument("--word", choices=[TICKET_WORD], default=None)
    parser.add_argument("--cwd", type=Path, default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return EXIT_USAGE if exc.code else EXIT_OK
    if args.key is not None and not KEY_PATTERN.match(args.key):
        emit("bad ticket key")
        return EXIT_USAGE
    try:
        tickets_root = get_path("tickets")
        emit(decide(args.key, args.cwd or Path.cwd(), tickets_root, args.word).line())
        return EXIT_OK
    except NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except Exception as exc:  # no Python exception reaches the user
        emit(f"error {type(exc).__name__}")
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
