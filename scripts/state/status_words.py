#!/usr/bin/env python3
# Module:      status_words.py
# Description: The one place that names the terminal ticket words and translates a board status to an
#              internal word and an internal word to a tracker status name. Read only.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Terminal words, board mapping lookup, tracker route lookup, small CLI
# Version:     1.0
# ChangeLog:
#   Initial version
"""Usage:
    status_words.py to-word PREFIX "Board Status" [--tickets-dir DIR]
    status_words.py to-board PREFIX WORD [--routes-file FILE]
    status_words.py choices PREFIX [--tickets-dir DIR] [--routes-file FILE]

Exit codes: 0 answer printed, 1 no answer (the reason is printed), 2 not set up or bad arguments.
Output holds words only, never file text.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.paths import NotSetUp, get_path  # noqa: E402

# The three words a close may write. Nothing writes a legacy word.
TERMINAL_WORDS: tuple[str, ...] = ("SHIPPED", "CLOSED", "ABANDONED")
# Read only synonyms of older state files, mapped to the word that replaces them.
LEGACY_TERMINAL: dict[str, str] = {"SUPERSEDED": "CLOSED", "CANCELLED": "ABANDONED"}
ACCEPTED_TERMINAL: frozenset[str] = frozenset(TERMINAL_WORDS) | frozenset(LEGACY_TERMINAL)

KIND_TERMINAL = "terminal"
KIND_ACTIVE = "active"
KIND_UNMAPPED = "unmapped"
REASON_ACTIVE = "active"
REASON_UNMAPPED = "unmapped"
REASON_NO_MAPPING = "no-mapping"
REASON_BAD_MAPPING = "bad-mapping"
UNMAPPED_MARKERS = frozenset({"UNRESOLVED", "INVALID"})
NOT_SET_UP = "not set up"
EXIT_OK, EXIT_NONE, EXIT_SETUP = 0, 1, 2


@dataclass(frozen=True)
class Resolution:
    """kind terminal: word is the canonical terminal word. kind active: word is the internal word.
    kind unmapped: word is the reason (unmapped, no-mapping or bad-mapping)."""
    kind: Literal["terminal", "active", "unmapped"]
    word: str


def emit(line: str) -> None:
    print(line)


def canonical(word: str) -> str:
    """A legacy terminal word gives its replacement; any other word is returned as it came."""
    return LEGACY_TERMINAL.get(word, word)


def _tickets_root(tickets_root: Path | None) -> Path:
    root = Path(tickets_root) if tickets_root is not None else get_path("tickets")
    if not root.is_dir():
        raise NotSetUp(NOT_SET_UP)
    return root


def _standalone(root: Path) -> frozenset[str]:
    import vault_query
    config, _errors = vault_query.load_vault_config(root)
    local_prefix = str(config.get("local_prefix", "") or "")
    return frozenset({vault_query.DEFAULT_STANDALONE} | ({local_prefix} if local_prefix else set()))


def _mapping_for(prefix: str, mappings: dict[str, dict]) -> dict | None:
    for mapping in mappings.values():
        if prefix in mapping.get("prefix_patterns", []):
            return mapping
    return None


def _has_bad_mapping_file(root: Path) -> bool:
    import vault_query
    folder = root / vault_query.BOARD_MAPPINGS_DIRNAME
    if not folder.is_dir():
        return False
    for path in sorted(folder.glob("*.yaml")):
        try:
            vault_query.parse_yaml_config(path)
        except (ValueError, OSError, UnicodeDecodeError):
            return True
    return False


def _classify(word: str) -> Resolution:
    upper = word.strip().upper()
    if not upper or upper in UNMAPPED_MARKERS:
        return Resolution(KIND_UNMAPPED, REASON_UNMAPPED)
    if upper in ACCEPTED_TERMINAL:
        return Resolution(KIND_TERMINAL, canonical(upper))
    return Resolution(KIND_ACTIVE, upper)


def board_to_word(prefix: str, raw: str, tickets_root: Path | None = None) -> Resolution:
    """Turn a board status into an internal word. It never guesses: a status the board map does not
    know is unmapped."""
    import vault_query
    root = _tickets_root(tickets_root)
    if not str(raw or "").strip():
        return Resolution(KIND_UNMAPPED, REASON_UNMAPPED)
    standalone = _standalone(root)
    mappings = vault_query.load_board_mappings(root / vault_query.BOARD_MAPPINGS_DIRNAME)
    if prefix not in standalone and _mapping_for(prefix, mappings) is None:
        reason = REASON_BAD_MAPPING if _has_bad_mapping_file(root) else REASON_NO_MAPPING
        return Resolution(KIND_UNMAPPED, reason)
    resolved, _errors = vault_query.resolve_prefix_and_status(
        f"{prefix}-0", str(raw), standalone, mappings
    )
    return _classify(resolved)


def _route_statuses(prefix: str, routes_file: Path | None) -> dict[str, str]:
    from connectors.tracker import routes
    from connectors.tracker.adapters import adapter_names, load_builtin
    load_builtin()
    path = routes_file if routes_file is not None else routes.routes_path()
    return dict(routes.resolve(routes.load_routes(path, adapter_names()), prefix).statuses)


def word_to_board(prefix: str, word: str, routes_file: Path | None = None) -> str | None:
    """The tracker status name for an internal word: the route's own name first, then the defaults.
    These are the same two lookups, in the same order, as the tracker sync."""
    from connectors.tracker.jira_fields import load_defaults
    return _route_statuses(prefix, routes_file).get(word) or load_defaults()["statuses"].get(word)


def _board_terminal_names(prefix: str, root: Path) -> list[str]:
    import vault_query
    mappings = vault_query.load_board_mappings(root / vault_query.BOARD_MAPPINGS_DIRNAME)
    mapping = _mapping_for(prefix, mappings)
    status_map = (mapping or {}).get("status_map", {})
    if not isinstance(status_map, dict):
        return []
    return [name for name, value in status_map.items() if str(value).strip().upper() in ACCEPTED_TERMINAL]


def choices(prefix: str, tickets_root: Path | None = None, routes_file: Path | None = None) -> list[str]:
    """The terminal statuses to offer when the close must ask: the board's own, else the route's names
    for the three words, else the three words."""
    root = _tickets_root(tickets_root)
    own = _board_terminal_names(prefix, root)
    if own:
        return own
    statuses = _route_statuses(prefix, routes_file)
    named = [statuses[word] for word in TERMINAL_WORDS if word in statuses]
    return list(dict.fromkeys(named)) or list(TERMINAL_WORDS)


def _cmd_to_word(args: argparse.Namespace) -> int:
    result = board_to_word(args.prefix, args.status, args.tickets_dir)
    if result.kind == KIND_TERMINAL:
        emit(f"word={result.word}")
        return EXIT_OK
    reason = REASON_ACTIVE if result.kind == KIND_ACTIVE else result.word
    emit(f"none reason={reason}")
    return EXIT_NONE


def _cmd_to_board(args: argparse.Namespace) -> int:
    name = word_to_board(args.prefix, args.word, args.routes_file)
    if name is None:
        emit("none")
        return EXIT_NONE
    emit(f"board={name}")
    return EXIT_OK


def _cmd_choices(args: argparse.Namespace) -> int:
    for name in choices(args.prefix, args.tickets_dir, args.routes_file):
        emit(name)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="status_words", description="Terminal status words and maps.")
    sub = parser.add_subparsers(dest="command", required=True)
    to_word = sub.add_parser("to-word")
    to_word.add_argument("prefix")
    to_word.add_argument("status")
    to_word.add_argument("--tickets-dir", type=Path, default=None)
    to_word.set_defaults(run=_cmd_to_word)
    to_board = sub.add_parser("to-board")
    to_board.add_argument("prefix")
    to_board.add_argument("word")
    to_board.add_argument("--routes-file", type=Path, default=None)
    to_board.set_defaults(run=_cmd_to_board)
    pick = sub.add_parser("choices")
    pick.add_argument("prefix")
    pick.add_argument("--tickets-dir", type=Path, default=None)
    pick.add_argument("--routes-file", type=Path, default=None)
    pick.set_defaults(run=_cmd_choices)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return EXIT_SETUP if exc.code else EXIT_OK
    try:
        return args.run(args)
    except NotSetUp:
        print(NOT_SET_UP, file=sys.stderr)
        return EXIT_SETUP
    except Exception as exc:  # a bad routes file must not leak its text
        print(f"error {type(exc).__name__}", file=sys.stderr)
        return EXIT_SETUP


if __name__ == "__main__":
    sys.exit(main())
