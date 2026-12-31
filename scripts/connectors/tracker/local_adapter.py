# Module:      local_adapter.py
# Description: The local tracker: tickets live on disk only. Create makes a vault folder; sync and drift have nothing to do.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       create writes one new ticket folder; no network, no ledger
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path

from connectors.tracker.adapters import Adapter, RunContext, key_prefix, prefix_matches, register_adapter
from connectors.tracker.args import (
    EMPTY_TITLE_REASON,
    build_create_parser,
    build_drift_parser,
    build_sync_parser,
    title_is_empty,
)
from connectors.tracker.ticket_files import (
    VaultFolderExistsError,
    VaultTicketError,
    format_key,
    highest_local_number,
    new_ticket_folder,
    parse_state_text,
    render_initial_state,
    write_new_ticket_folder,
)

ADAPTER_NAME = "local"
TEMPLATE_PATH = Path(__file__).resolve().parent / "ticket_state_template.md"
TITLE_LIMIT = 255
EXIT_OK = 0
EXIT_STOPPED = 2
PREFIX_ONLY = re.compile(r"[A-Za-z]+")


def _render(args: argparse.Namespace, key: str) -> str:
    return render_initial_state(
        TEMPLATE_PATH.read_text(encoding="utf-8"), key=key, title=args.title,
        priority=args.priority, scope=args.scope, repo=args.repo,
        work_type=args.work_type, today=date.today().isoformat(),
    )


def local_create(ctx: RunContext) -> int:
    args = build_create_parser("tracker create").parse_args(list(ctx.argv))
    prefix = args.prefix.upper()
    if not prefix_matches(ctx, [prefix]):
        return EXIT_STOPPED
    if title_is_empty(args.title):
        ctx.out(f"stopped | {EMPTY_TITLE_REASON}")
        return EXIT_STOPPED
    if not PREFIX_ONLY.fullmatch(prefix) or len(args.title) > TITLE_LIMIT:
        ctx.out("stopped | prefix must be letters and the title at most 255 characters")
        return EXIT_STOPPED
    try:
        parse_state_text(_render(args, f"{prefix}-0"), f"{prefix}-0")
    except VaultTicketError as error:
        ctx.out(f"stopped | {error}")
        return EXIT_STOPPED
    number = highest_local_number(prefix, ctx.tickets_root) + 1
    key = format_key(prefix, number, ctx.route.number_width)
    try:
        write_new_ticket_folder(new_ticket_folder(key, ctx.tickets_root), _render(args, key), key)
    except VaultFolderExistsError:
        ctx.out(f"stopped | folder for {key} exists")
        return EXIT_STOPPED
    except VaultTicketError as error:
        ctx.out(f"stopped | {error}")
        return EXIT_STOPPED
    ctx.out(f"created | {key} | {ADAPTER_NAME}")
    return EXIT_OK


def local_sync(ctx: RunContext) -> int:
    args = build_sync_parser("tracker sync").parse_args(list(ctx.argv))
    if not prefix_matches(ctx, [key_prefix(args.ticket_id)]):
        return EXIT_STOPPED
    ctx.out(f"local | {args.ticket_id.upper()} | nothing to sync")
    return EXIT_OK


def local_drift(ctx: RunContext) -> int:
    args = build_drift_parser("tracker drift").parse_args(list(ctx.argv))
    if not prefix_matches(ctx, [key_prefix(key) for key in args.ticket_ids]):
        return EXIT_STOPPED
    for key in args.ticket_ids:
        ctx.out(f"local | {key.upper()} | nothing to sync")
    return EXIT_OK


register_adapter(Adapter(ADAPTER_NAME, {"create": local_create, "sync": local_sync, "drift": local_drift}))
