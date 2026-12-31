# Module:      jira_create.py
# Description: Create one Jira issue, then its vault folder. The key comes from Jira's reply.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       the only write call is client.create_issue, reached only with --live after a clean scan
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import argparse
import re
from datetime import date
from pathlib import Path
from typing import Any

from connectors.comms.jira_connector import JiraApiError
from connectors.tracker.adapters import RunContext, prefix_matches
from connectors.tracker.args import EMPTY_TITLE_REASON, build_create_parser, title_is_empty
from connectors.tracker.jira_fields import load_defaults, summary_for
from connectors.tracker.outbound_scan import UNAVAILABLE, scan_outbound
from connectors.tracker.sync_ledger import LedgerError, SyncLedger, ledger_path, save_ledger
from connectors.tracker.ticket_files import (
    VaultTicketError,
    check_tickets_target,
    new_ticket_folder,
    parse_state_text,
    render_initial_state,
    safe_text,
    write_new_ticket_folder,
)

TEMPLATE_PATH = Path(__file__).resolve().parent / "ticket_state_template.md"
STUB_DESCRIPTION = "Created from Tollgate. The vault summary arrives with the first sync."
TITLE_LIMIT = 255
PREFIX_ONLY = re.compile(r"[A-Z]+")
EXIT_OK = 0
EXIT_STOPPED = 2
EXIT_TRACKER = 3
KEY_SHOWN = 40
KEY_DIGITS = 9
UNSURE_ENDINGS = ("no answer", "unreadable reply")
CHECK_JIRA = "; check Jira for a new issue before running create again"
KEPT_NEXT = "; issue {key} kept; next: fix the cause, then sync {key} --live"
FILES_REASON = "the ticket files cannot be written"


def _render(args: argparse.Namespace, key: str, template: str, today: str) -> str:
    return render_initial_state(
        template, key=key, title=args.title, priority=args.priority, scope=args.scope,
        repo=args.repo, work_type=args.work_type, today=today,
    )


def _check_inputs(args: argparse.Namespace, template: str, today: str, tickets_root: Path) -> str | None:
    """A reason to stop, or None. The state text must render and read back with a placeholder key."""
    if title_is_empty(args.title):
        return EMPTY_TITLE_REASON
    if not PREFIX_ONLY.fullmatch(args.prefix.upper()) or len(args.title) > TITLE_LIMIT:
        return "prefix must be letters and the title at most 255 characters"
    check_key = f"{args.prefix.upper()}-0"
    try:
        parse_state_text(_render(args, check_key, template, today), check_key)
    except VaultTicketError as error:
        return str(error)
    try:
        check_tickets_target(args.prefix.upper(), tickets_root)
    except VaultTicketError as error:
        return f"{error}; nothing sent"
    return None


def _write_local(ctx: RunContext, args: argparse.Namespace, key: str, template: str, today: str) -> str | None:
    """Ledger first, then the folder. A reason to stop, or None."""
    try:
        path = ledger_path(ctx.state_root, key)
        if not path.exists():
            save_ledger(path, SyncLedger(key, key, None, None, {}, []))
        write_new_ticket_folder(new_ticket_folder(key, ctx.tickets_root), _render(args, key, template, today), key)
    except (VaultTicketError, LedgerError) as error:
        return str(error)
    except OSError:
        return FILES_REASON
    return None


def _create_live(ctx: RunContext, client: Any, args: argparse.Namespace, fields: dict[str, Any]) -> int:
    prefix = args.prefix.upper()
    try:
        key = client.create_issue(prefix, summary_for(args.title), fields["issue_type"], STUB_DESCRIPTION,
                                  fields["priority"])
    except JiraApiError as error:
        if not str(error).endswith(UNSURE_ENDINGS):
            raise
        ctx.out(f"stopped | {error}{CHECK_JIRA}")
        return EXIT_TRACKER
    if not re.fullmatch(rf"{prefix}-[0-9]{{1,{KEY_DIGITS}}}", key, re.ASCII):
        ctx.out(f"stopped | Jira returned an unexpected key; no folder written; issue {safe_text(key, KEY_SHOWN)} kept")
        return EXIT_STOPPED
    reason = _write_local(ctx, args, key, fields["template"], fields["today"])
    if reason is not None:
        ctx.out(f"stopped | {reason}" + KEPT_NEXT.format(key=key))
        return EXIT_STOPPED
    ctx.out(f"created | {key} | jira; next: sync {key} --live")
    return EXIT_OK


def run_create(ctx: RunContext, client: Any = None, template: str | None = None, today: str | None = None) -> int:
    from connectors.tracker.jira_adapter import jira_client

    args = build_create_parser("tracker create").parse_args(list(ctx.argv))
    prefix = args.prefix.upper()
    if not prefix_matches(ctx, [prefix]):
        return EXIT_STOPPED
    client = client or jira_client(ctx.env)
    text = template if template is not None else TEMPLATE_PATH.read_text(encoding="utf-8")
    day = today or date.today().isoformat()
    reason = _check_inputs(args, text, day, ctx.tickets_root)
    if reason is not None:
        ctx.out(f"stopped | {reason}")
        return EXIT_STOPPED
    hit = scan_outbound(args.title + "\n" + args.scope)
    if hit is not None:
        where = "" if hit == UNAVAILABLE else " in title or scope"
        ctx.out(f"stopped | {hit}{where}; nothing sent")
        return EXIT_STOPPED
    defaults = load_defaults()
    fields = {
        "issue_type": ctx.route.issue_types.get(args.work_type) or defaults["issue_types"][args.work_type],
        "priority": defaults["priorities"].get(args.priority.upper()),
        "template": text, "today": day,
    }
    client.live = args.live
    if not args.live:
        ctx.out(f"dry-run | would create one issue in {prefix}, then its folder")
        return EXIT_OK
    return _create_live(ctx, client, args, fields)
