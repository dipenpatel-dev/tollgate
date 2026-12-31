# Module:      jira_drift.py
# Description: Read only check that each vault ticket still matches its Jira issue: name, description and status.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       reads through client.get_issue only; one line per difference; keys, hashes and cleaned status names, never ticket text
# Version:     1.0
# ChangeLog:
#   - First version, ported from the live Jira drift check: no label check, the name is the title.

from __future__ import annotations

import re
from typing import Any

from connectors.tracker.adapters import RunContext
from connectors.tracker.args import build_drift_parser
from connectors.tracker.jira_fields import STATE_SHA_PATTERN, comment_key, load_defaults, summary_for
from connectors.tracker.ticket_files import (
    TicketState,
    VaultTicketError,
    find_folder,
    normalize_status_word,
    read_state,
    safe_text,
)

EXIT_OK = 0
EXIT_DIFFERENT = 2
NAME_SHOWN = 60


def _read(ctx: RunContext, key: str) -> TicketState:
    folder = find_folder(key, ctx.tickets_root)
    if folder is None:
        raise VaultTicketError(f"no vault folder for {key}")
    return read_state(folder, key)


def _board_status(ctx: RunContext, word: str) -> str | None:
    return ctx.route.statuses.get(word) or load_defaults()["statuses"].get(word)


def _differences(ctx: RunContext, key: str, state: TicketState, issue: dict) -> list[str]:
    lines: list[str] = []
    if issue["summary"] != summary_for(state.title):
        lines.append(f"wrong_name | {key}")
    description = issue["description"]
    found = STATE_SHA_PATTERN.findall(description if isinstance(description, str) else "")
    jira_sha = found[-1] if found else "none"
    file_sha = comment_key(state.raw_text)
    if jira_sha != file_sha:
        lines.append(f"wrong_description | {key} | jira {jira_sha} file {file_sha}")
    board = _board_status(ctx, normalize_status_word(state.status_word))
    if board is not None and board.lower() != str(issue["status"]).lower():
        lines.append(f"wrong_status | {key} | jira {safe_text(issue['status'], NAME_SHOWN)} "
                     f"vault {safe_text(board, NAME_SHOWN)}")
    return lines


def _drift_one(ctx: RunContext, client: Any, key: str) -> int:
    """Lines printed for one key. The key shape is checked before any call."""
    if not re.fullmatch(rf"{re.escape(ctx.route.prefix)}-[0-9]+", key, re.ASCII):
        ctx.out("stopped | not a ticket id for this route")
        return 1
    try:
        state = _read(ctx, key)
    except VaultTicketError as error:
        ctx.out(f"stopped | {error}")
        return 1
    issue = client.get_issue(key)
    if issue is None:
        ctx.out(f"missing_issue | {key}")
        return 1
    lines = _differences(ctx, key, state, issue)
    for line in lines:
        ctx.out(line)
    return len(lines)


def run_drift(ctx: RunContext, client: Any = None) -> int:
    """Print one line per difference. Returns 0 when there are none, else 2. Never writes."""
    from connectors.tracker.jira_adapter import jira_client

    args = build_drift_parser("tracker drift").parse_args(list(ctx.argv))
    client = client or jira_client(ctx.env)
    client.live = False
    total = sum(_drift_one(ctx, client, key) for key in args.ticket_ids)
    return EXIT_DIFFERENT if total else EXIT_OK
