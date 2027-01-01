#!/usr/bin/env python3
# Module:      retire.py
# Description: Thin wrapper so the close reaches scripts/state/retire_session_logs.py through the dispatcher.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Parses the options itself (no abbreviations), checks every --tree, passes the same values on and returns the exit code.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-14)
#   QA round 1: every --tree must resolve inside the vault, else exit 2
#   QA round 2: own parser with allow_abbrev=False; the guard checks the values passed on (R2-1)
"""Usage:
    retire.py --ticket KEY --terminal-status "WORD DATE" --close-date DATE --outcome-sentence TEXT --tree PATH [--tree PATH]

Exit code and output are those of scripts/state/retire_session_logs.py.
A --tree that does not resolve inside the vault prints `refused: tree is outside the vault` and exits 2.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import EXIT_USAGE, NOT_SET_UP, emit  # noqa: E402
from core import paths  # noqa: E402

OUTSIDE_VAULT = "refused: tree is outside the vault"
TARGET = Path(__file__).resolve().parents[1] / "state" / "retire_session_logs.py"


def build_parser() -> argparse.ArgumentParser:
    """The same options as retire_session_logs.py. No abbreviations, so the guard sees what the script will use."""
    parser = argparse.ArgumentParser(prog="retire", allow_abbrev=False)
    parser.add_argument("--ticket", required=True)
    parser.add_argument("--terminal-status", required=True, dest="terminal_status")
    parser.add_argument("--close-date", required=True, dest="close_date")
    parser.add_argument("--outcome-sentence", required=True, dest="outcome_sentence")
    parser.add_argument("--tree", action="append", default=[])
    return parser


def target_args(parsed: argparse.Namespace) -> list[str]:
    """The checked values rebuilt as full option names, which is exactly what the script receives."""
    args = ["--ticket", parsed.ticket, "--terminal-status", parsed.terminal_status,
            "--close-date", parsed.close_date, "--outcome-sentence", parsed.outcome_sentence]
    for tree in parsed.tree:
        args += ["--tree", tree]
    return args


def inside_vault(tree: str, vault: str) -> bool:
    """True when the resolved tree is a folder strictly inside the resolved vault."""
    real = os.path.realpath(tree)
    return real.startswith(vault.rstrip(os.sep) + os.sep)


def main() -> int:
    """Check every --tree is inside the vault, then run the retire script and pass its exit code through."""
    try:
        vault = os.path.realpath(str(paths.get_path("vault")))
    except paths.NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    parsed = build_parser().parse_args(sys.argv[1:])
    if not all(inside_vault(tree, vault) for tree in parsed.tree):
        emit(OUTSIDE_VAULT)
        return EXIT_USAGE
    return subprocess.run([sys.executable, str(TARGET), *target_args(parsed)]).returncode


if __name__ == "__main__":
    sys.exit(main())
