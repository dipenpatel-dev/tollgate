# Module:      args.py
# Description: Argument parsers shared by every tracker adapter for create, sync and drift.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       argparse builders only
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import argparse

from connectors.tracker.routes import WORK_TYPES
from connectors.tracker.ticket_files import CONTROL_CHARACTERS

EXTRAS_CHOICES = ("spec", "dev")
EMPTY_TITLE_REASON = "title is empty"


def title_is_empty(title: str) -> bool:
    """True for a title with no visible character."""
    return not CONTROL_CHARACTERS.sub("", title).strip()


def build_create_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog, allow_abbrev=False)
    parser.add_argument("--prefix", required=True)
    parser.add_argument("--title", required=True)
    parser.add_argument("--priority", required=True)
    parser.add_argument("--scope", required=True)
    parser.add_argument("--repo", required=True)
    parser.add_argument("--type", required=True, choices=WORK_TYPES, dest="work_type")
    parser.add_argument("--live", action="store_true", help="send to the tracker")
    return parser


def build_sync_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog, allow_abbrev=False)
    parser.add_argument("ticket_id")
    parser.add_argument("--extras", choices=EXTRAS_CHOICES, default=None)
    parser.add_argument("--from-start", action="store_true", dest="from_start")
    parser.add_argument("--live", action="store_true", help="send to the tracker")
    return parser


def build_drift_parser(prog: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog=prog, allow_abbrev=False)
    parser.add_argument("ticket_ids", nargs="+")
    return parser
