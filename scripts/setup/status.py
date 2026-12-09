#!/usr/bin/env python3
"""
module_name: status.py
description: Read-only status of the optional parts: Jira, vault search and the nightly job. Prints state
             words only, never any other file content. No network. Used by /tg-setup and install.sh --add.
author: Dipen Patel (dipenpatel-dev)
date:
version: 1.1.0
ticket: TG-4
change_log:
  1.1.0: TG-5. With no state folder (TOLLGATE_STATE_DIR unset) and no --manifest, prints "not set up" and exits 1.
  1.0.0: Initial status script.
usage: python3 status.py [--config FILE] [--manifest FILE] [--only jira]
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import sys
from typing import Optional

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "search"))
import config  # noqa: E402
from core.paths import NotSetUp, claude_config_file, get_path, install_manifest_file  # noqa: E402

ADDED = "added"
NOT_ADDED = "not added"
SET_UP = "set up"
NOT_SET_UP = "not set up"
UNKNOWN = "unknown"
EXIT_NOT_SET_UP = 1
JIRA_SERVER = "atlassian"
NIGHTLY_JOB = "nightly-index"


def _read_object(path: pathlib.Path) -> Optional[dict]:
    """The JSON object in a file. None when the file is absent. ValueError or OSError when unusable."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("not a JSON object")
    return data


def jira_status(config_path: pathlib.Path) -> str:
    """Whether the top level (user) `mcpServers` names the Jira server. Says nothing about sign-in."""
    try:
        data = _read_object(config_path)
    except (OSError, ValueError, RecursionError):
        return UNKNOWN
    servers = {} if data is None else data.get("mcpServers", {})
    if not isinstance(servers, dict):
        return UNKNOWN
    return ADDED if JIRA_SERVER in servers else NOT_ADDED


def search_status(state_dir: Optional[pathlib.Path], collection_dir: Optional[pathlib.Path]) -> str:
    """Set up only when both the search venv and the vault collection folder exist."""
    if state_dir is None or collection_dir is None:
        return UNKNOWN
    try:
        found = (state_dir / "venv").is_dir() and collection_dir.is_dir()
    except OSError:
        return UNKNOWN
    return SET_UP if found else NOT_SET_UP


def nightly_status(manifest_path: pathlib.Path) -> str:
    """Whether the install manifest lists the nightly index job."""
    try:
        data = _read_object(manifest_path)
    except (OSError, ValueError, RecursionError):
        return UNKNOWN
    jobs = [] if data is None else data.get("cron", [])
    if not isinstance(jobs, list):
        return UNKNOWN
    return SET_UP if NIGHTLY_JOB in jobs else NOT_SET_UP


def _search_paths() -> tuple[Optional[pathlib.Path], Optional[pathlib.Path]]:
    try:
        return get_path("state"), config.collection_dir("vault")
    except (NotSetUp, KeyError, OSError, ValueError, RuntimeError):
        return None, None


def _jira_for(config_arg: Optional[str]) -> str:
    """With CLAUDE_CONFIG_DIR set, the default file may not be the one in use, so it is not read."""
    if config_arg is not None:
        return jira_status(pathlib.Path(config_arg))
    if os.environ.get("CLAUDE_CONFIG_DIR", "").strip():
        return UNKNOWN
    return jira_status(claude_config_file())


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="status.py", allow_abbrev=False)
    parser.add_argument("--config", help="Claude Code config file (default: the one in your home folder)")
    parser.add_argument("--manifest", help="install manifest (default: the installed one)")
    parser.add_argument("--only", choices=["jira"], help="print the Jira state word alone")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    """Print the states. Exit 0 for any state, 1 when Tollgate is not set up; argparse exits 2 for bad arguments."""
    args = _parser().parse_args(argv)
    if args.only == "jira":
        sys.stdout.write(_jira_for(args.config) + "\n")
        return 0
    try:
        manifest = pathlib.Path(args.manifest) if args.manifest is not None else install_manifest_file()
    except NotSetUp:
        sys.stdout.write(NOT_SET_UP + "\n")
        return EXIT_NOT_SET_UP
    sys.stdout.write("jira: %s\n" % _jira_for(args.config))
    sys.stdout.write("search: %s\n" % search_status(*_search_paths()))
    sys.stdout.write("nightly: %s\n" % nightly_status(manifest))
    return 0


if __name__ == "__main__":
    sys.exit(main())
