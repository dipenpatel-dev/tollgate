# Module:      jira_sync.py
# Description: Sync one vault ticket to its Jira issue: description, status and new session text, each guarded by the ledger and the scan.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       writes only through the client and only with --live; the ledger is saved only when live; output holds keys, counts and labels
# Version:     1.0
# ChangeLog:
#   - First version, ported from the live Jira sync tool: no label check, the summary is the title, statuses come from the route first.

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from connectors.tracker.adapters import RunContext
from connectors.tracker.args import build_sync_parser
from connectors.tracker.jira_fields import (
    build_dev_extras,
    build_spec_extras,
    comment_key,
    cut_to_limit,
    description_for,
    extract_markdown_section,
    load_defaults,
    summary_for,
    wiki,
)
from connectors.tracker.outbound_scan import UNAVAILABLE, scan_outbound
from connectors.tracker.sync_ledger import SyncLedger, ledger_path, load_ledger, save_ledger
from connectors.tracker.ticket_files import (
    TicketState,
    VaultTicketError,
    find_folder,
    normalize_status_word,
    read_optional,
    read_state,
    read_vault_text,
    safe_text,
    session_log_files,
)

EXIT_OK = 0
EXIT_STOPPED = 2
JOIN = "\n\n"
WORD_SHOWN = 40
SHRINK_RATIO = 0.9


@dataclass
class _Sync:
    ctx: RunContext
    client: Any
    key: str
    folder: Path
    state: TicketState
    issue: dict
    ledger: SyncLedger
    ledger_file: Path
    sha: str
    defaults: dict
    live: bool
    extras: str | None


@dataclass
class _Result:
    description: str = "same"
    status: str = "same"
    comment: str = "none"
    cut: str = "no"
    first_sync: str = "no"
    unknown_word: bool = False


def _stop_line(hit: str, where: str) -> str:
    """The stop line for a scan result. Labels only."""
    return f"stopped | {hit}; nothing sent" if hit == UNAVAILABLE else f"stopped | {hit} in {where}; nothing sent"


def _save(sync: _Sync) -> None:
    if sync.live:
        save_ledger(sync.ledger_file, sync.ledger)


def _board_status(sync: _Sync, word: str) -> str | None:
    return sync.ctx.route.statuses.get(word) or sync.defaults["statuses"].get(word)


def _sync_description(sync: _Sync, result: _Result) -> str | None:
    """A stop line, or None."""
    if sync.ledger.description_sha == sync.sha:
        return None
    fields: dict[str, Any] = {
        "summary": summary_for(sync.state.title),
        "description": description_for(sync.state, sync.key, sync.sha, sync.defaults["description_max_chars"]),
    }
    priority = sync.defaults["priorities"].get(str(sync.state.front.get("priority") or "").upper())
    if priority:
        fields["priority"] = {"name": priority}
    hit = scan_outbound(fields["summary"] + "\n" + fields["description"])
    if hit is not None:
        return _stop_line(hit, "summary or description")
    sync.client.update_issue(sync.key, fields)
    sync.ledger.description_sha = sync.sha
    _save(sync)
    result.description = "updated" if sync.live else "would-update"
    return None


def _status_text(sync: _Sync, old: str, word: str, board: str) -> str:
    text = f"Status: {old} to {word} (board: {board}) (generated)"
    if word in sync.defaults["blocked_words"]:
        text += f"\n\nCurrent state:\n\n{extract_markdown_section(sync.state.body_text, 'Current state')}"
    return text


def _same_status(sync: _Sync, board: str) -> bool:
    """True when Jira already shows the board status, so no move is needed."""
    return str(sync.issue["status"]).lower() == board.lower()


def _move_with_comment(sync: _Sync, word: str, board: str, result: _Result) -> str | None:
    """A later status change: scan, move, then post one comment unless its key was already used."""
    ledger = sync.ledger
    body = wiki(_status_text(sync, str(ledger.status_word), word, board))
    hit = scan_outbound(body)
    if hit is not None:
        return _stop_line(hit, "status comment")
    if not _same_status(sync, board):
        sync.client.move(sync.key, board)
    key = comment_key(f"status|{ledger.status_word}|{word}|{sync.sha}")
    if key not in ledger.posted_keys:
        sync.client.post_comment(sync.key, body)
        ledger.posted_keys.append(key)
        result.comment = "posted" if sync.live else "would-post"
    return None


def _sync_status(sync: _Sync, result: _Result) -> str | None:
    word = normalize_status_word(sync.state.status_word)
    ledger = sync.ledger
    if word == ledger.status_word:
        return None
    board = _board_status(sync, word)
    if board is None:
        result.status = f"unknown:{safe_text(word, WORD_SHOWN)}"
        result.unknown_word = True
        return None
    moved = not _same_status(sync, board)
    if ledger.status_word is None:
        if moved:
            sync.client.move(sync.key, board)
    else:
        stop = _move_with_comment(sync, word, board, result)
        if stop is not None:
            return stop
    ledger.status_word = word
    _save(sync)
    result.status = ("moved" if sync.live else "would-move") if moved else "same"
    return None


def _extras(sync: _Sync) -> tuple[str, str | None]:
    """The extras text and its key. A missing file adds a note, and the key then covers the note."""
    if sync.extras is None:
        return "", None
    names = [f"{sync.key}-spec.md", f"{sync.key}-design.md"]
    if sync.extras == "dev":
        names = [f"{sync.key}-edge-case-validation.md"]
    texts = [read_optional(sync.folder, name) for name in names]
    notes = [f"(extras: {name} not found)" for name, text in zip(names, texts) if text is None]
    present = [text or "" for text in texts]
    built = ""
    if texts[0] is not None:
        built = build_dev_extras(present[0]) if sync.extras == "dev" else build_spec_extras(*present)
    text = JOIN.join(part for part in [built, *notes] if part)
    if notes:
        return text, comment_key("note|" + text)
    return text, comment_key(f"extras|{sync.extras}|{comment_key(''.join(present))}")


def _new_session_text(folder: Path, key: str, offsets: dict[str, int]) -> tuple[str, dict[str, int]]:
    parts: list[str] = []
    new_offsets: dict[str, int] = {}
    for path in session_log_files(folder, key):
        text = read_vault_text(folder, path)
        new_offsets[path.name] = len(text)
        fresh = text[offsets.get(path.name, 0):]
        if fresh.strip():
            parts.append(f"### {path.name}\n{fresh}")
    return JOIN.join(parts), new_offsets


def _fit_body(sync: _Sync, session: str, extras: str) -> str:
    limit = sync.defaults["comment_max_chars"]
    pointer = f"(cut; full text in the {sync.key} files in the vault)"
    extras_part = cut_to_limit(extras, limit // 2 if session else limit, pointer)
    session_part = session
    if session:
        room = limit - len(extras_part) - len(JOIN) if extras_part else limit
        session_part = cut_to_limit(session, room, pointer)
    body = JOIN.join(part for part in (session_part, extras_part) if part)
    while len(wiki(body)) > limit and len(body) > len(pointer):
        body = cut_to_limit(body, int(len(body) * SHRINK_RATIO), pointer)
    return body


def _sync_comment(sync: _Sync, result: _Result) -> str | None:
    ledger = sync.ledger
    session, new_offsets = _new_session_text(sync.folder, sync.key, ledger.session_offsets)
    extras, extras_key = _extras(sync)
    if extras_key in ledger.posted_keys:
        extras, extras_key = "", None
    session_key = comment_key(session) if session else None
    if session_key in ledger.posted_keys:
        session, session_key = "", None
    if not session and not extras:
        ledger.session_offsets = new_offsets
        _save(sync)
        return None
    body = _fit_body(sync, session, extras)
    if body != JOIN.join(part for part in (session, extras) if part):
        result.cut = "yes"
    converted = wiki(body)
    hit = scan_outbound(converted)
    if hit is not None:
        return _stop_line(hit, "comment text")
    sync.client.post_comment(sync.key, converted)
    ledger.posted_keys.extend(k for k in (session_key, extras_key) if k)
    ledger.session_offsets = new_offsets
    _save(sync)
    result.comment = "posted" if sync.live else "would-post"
    return None


def _first_ledger(folder: Path, key: str, from_start: bool) -> SyncLedger:
    offsets: dict[str, int] = {}
    if not from_start:
        offsets = {p.name: len(read_vault_text(folder, p)) for p in session_log_files(folder, key)}
    return SyncLedger(key, key, None, None, offsets, [])


def _summary_line(sync: _Sync, result: _Result) -> str:
    head = "synced" if sync.live else "dry-run"
    return (f"{head} | {sync.key} | description={result.description} status={result.status} "
            f"comment={result.comment} cut={result.cut} first_sync={result.first_sync}")


def _run_steps(sync: _Sync, result: _Result) -> str | None:
    for step in (_sync_description, _sync_status, _sync_comment):
        stop = step(sync, result)
        if stop is not None:
            return stop
    return None


def run_sync(ctx: RunContext, client: Any = None) -> int:
    args = build_sync_parser("tracker sync").parse_args(list(ctx.argv))
    key = args.ticket_id
    if not re.fullmatch(rf"{re.escape(ctx.route.prefix)}-[0-9]+", key, re.ASCII):
        ctx.out("stopped | not a ticket id for this route")
        return EXIT_STOPPED
    try:
        return _run_checked(ctx, client, args, key)
    except VaultTicketError as error:
        ctx.out(f"stopped | {error}")
        return EXIT_STOPPED


def _run_checked(ctx: RunContext, client: Any, args: Any, key: str) -> int:
    from connectors.tracker.jira_adapter import jira_client

    folder = find_folder(key, ctx.tickets_root)
    if folder is None:
        raise VaultTicketError(f"no vault folder for {key}")
    state = read_state(folder, key)
    client = client or jira_client(ctx.env)
    client.live = args.live
    file = ledger_path(ctx.state_root, key)
    if args.from_start and file.exists():
        ctx.out("stopped | --from-start is valid only when the ticket has no ledger")
        return EXIT_STOPPED
    issue = client.get_issue(key)
    if issue is None:
        ctx.out(f"stopped | no Jira issue {key}")
        return EXIT_STOPPED
    ledger = load_ledger(file)
    fresh = ledger is None or (ledger.description_sha is None and ledger.status_word is None)
    result = _Result(first_sync="yes" if fresh else "no")
    ledger = ledger or _first_ledger(folder, key, args.from_start)
    sync = _Sync(ctx, client, key, folder, state, issue, ledger, file, comment_key(state.raw_text),
                 load_defaults(), args.live, args.extras)
    stop = _run_steps(sync, result)
    if stop is not None:
        ctx.out(stop)
        return EXIT_STOPPED
    ctx.out(_summary_line(sync, result))
    for line in client.planned:
        ctx.out(f"  would | {line}")
    return EXIT_STOPPED if result.unknown_word else EXIT_OK
