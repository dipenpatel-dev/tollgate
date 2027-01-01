#!/usr/bin/env python3
# Module:      tracker_close.py
# Description: The tracker step of a ticket close. Syncs the closed ticket to its tracker only when both
#              stored prefix rules are auto. Every other case prints a copy and paste draft.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Reads the rules, the state file and the tracker routes. The only external write is
#              `tracker sync KEY --live`, run in process, under two auto rules and a clean scan.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-10)
"""Usage:
    tracker_close.py KEY [--outcome TEXT] [--old WORD]

Exit codes: 0 always for a valid KEY (every failure ends in the draft plus one report line),
2 for bad arguments. A secret or PHI hit in the draft withholds it (one label line, exit 0).
"""
from __future__ import annotations

import argparse
import importlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "state"))

from _common import EXIT_OK, EXIT_USAGE, emit  # noqa: E402
import close_rules  # noqa: E402

KEY_PATTERN = re.compile(r"^([A-Za-z]+)-[0-9]+$")
RULE_KEYS = ("tracker_comment", "tracker_status")
MODE_AUTO = "auto"
MODE_DRAFT = "draft"
RULE_NONE = "none"
LOCAL_TRACKER = "local"
CLI_MODULE = "connectors.tracker.cli"
STATE_SUFFIX = "-state.md"
FENCE = "---"
CURRENT_STATE_HEADING = "## current state"
CURRENT_STATE_LINES = 5
LINE_LIMIT = 200
SUMMARY_PREFIX = "synced |"
WORD_UNKNOWN = "unknown"
FRONT_STATUS = re.compile(r"^status:\s*[\"']?([A-Za-z_]+)", re.MULTILINE)
BODY_STATUS = re.compile(r"^Status:\s*([A-Za-z_]+)", re.MULTILINE)


def _rules(prefix: str) -> dict[str, str]:
    """The two stored rules. A corrupt or unreadable rules file counts as no rule."""
    try:
        return {key: close_rules.get(prefix, key) for key in RULE_KEYS}
    except Exception:
        return {key: RULE_NONE for key in RULE_KEYS}


def decide_mode(prefix: str) -> str:
    """auto only when both rules are auto. A mix, a draft rule or no rule gives draft."""
    rules = _rules(prefix)
    return MODE_AUTO if all(value == MODE_AUTO for value in rules.values()) else MODE_DRAFT


def _read_status_word(key: str) -> str:
    """The status word of the state file (front matter first, then the body line), or `unknown`."""
    try:
        from core import paths
        folder = paths.ticket_folder(key)
        text = (folder / (key + STATE_SUFFIX)).read_text(encoding="utf-8") if folder else ""
    except Exception:
        return WORD_UNKNOWN
    parts = text.split(FENCE)
    front = FRONT_STATUS.search(parts[1]) if len(parts) > 2 else None
    found = front or BODY_STATUS.search(text)
    return found.group(1).upper() if found else WORD_UNKNOWN


def _current_state_lines(key: str) -> list[str]:
    """The first lines under the Current state heading of the state file, or an empty list."""
    try:
        from core import paths
        folder = paths.ticket_folder(key)
        text = (folder / (key + STATE_SUFFIX)).read_text(encoding="utf-8") if folder else ""
    except Exception:
        return []
    lines, inside = [], False
    for line in text.splitlines():
        if line.strip().lower() == CURRENT_STATE_HEADING:
            inside = True
        elif inside and line.startswith("## "):
            break
        elif inside and line.strip():
            lines.append(line.strip()[:LINE_LIMIT])
    return lines[:CURRENT_STATE_LINES]


def _board_name(prefix: str, word: str) -> str | None:
    """The tracker status name for the word, or None when it cannot be found. Pure lookups only."""
    try:
        import status_words
        return status_words.word_to_board(prefix, word)
    except Exception:
        return None


def build_draft(key: str, word: str, board: str | None, outcome: str, old: str = "") -> str:
    """The copy and paste text: a status line, the outcome sentence and the first Current state lines."""
    before = old.strip() or "previous"
    head = "Status: %s to %s (board: %s)" % (before, word, board or "no mapping")
    lines = [head]
    if outcome.strip():
        lines.append(outcome.strip())
    lines.extend(_current_state_lines(key))
    return "\n".join(lines)


def _local_scan(text: str) -> str | None:
    """Secret and PHI check that needs no tracker package. A label on a hit, None when clean,
    `scan-unavailable` when the shared scanner cannot run. Never returns matched text."""
    try:
        import close_scan
        import vault_write_scan
        labels: list[str] = []
        for line in text.splitlines():
            labels.extend(close_scan._line_labels(line, vault_write_scan))
    except Exception:
        return "scan-unavailable"
    return "local scan: " + ", ".join(dict.fromkeys(labels)) if labels else None


def _print_draft(key: str, text: str) -> None:
    """Scan the text, then print it. The tracker scan is used when it imports, else the local scan.
    A hit, or no scan at all, prints only the label."""
    try:
        from connectors.tracker.outbound_scan import scan_outbound
        label = scan_outbound(text)
    except Exception:
        label = _local_scan(text)
    if label is not None:
        emit("draft withheld: %s" % label)
        return
    emit("draft for %s (copy and paste):" % key)
    for line in text.splitlines():
        emit("  " + line)


def _store_hints(prefix: str) -> None:
    for key, value in _rules(prefix).items():
        if value == RULE_NONE:
            emit("no rule stored: tg-close-tool close_rules set %s %s auto" % (prefix, key))


def _is_local(prefix: str) -> bool:
    """True when the prefix has no route or a local route. Raises when the tracker package fails."""
    from connectors.tracker import routes
    from connectors.tracker.adapters import adapter_names, load_builtin
    load_builtin()
    route = routes.resolve(routes.load_routes(routes.routes_path(), adapter_names()), prefix)
    return route.tracker == LOCAL_TRACKER


def _sync_live(key: str) -> tuple[int, list[str]]:
    """Run `tracker sync KEY --live` in process, importing the tracker here. Returns exit code and lines."""
    cli = importlib.import_module(CLI_MODULE)
    lines: list[str] = []
    code = cli.main(["sync", key, "--live"], out=lines.append)
    return code, lines


def _summary(lines: list[str]) -> str:
    for line in lines:
        if line.startswith(SUMMARY_PREFIX):
            return line
    return lines[-1] if lines else "no output"


def _try_post(key: str, prefix: str, draft_text: str) -> tuple[bool, str]:
    """(posted, text). text is the one report line on success or the reason for the draft."""
    try:
        if _is_local(prefix):
            return False, "local route"
        from connectors.tracker.outbound_scan import scan_outbound
        label = scan_outbound(draft_text)
        if label is not None:
            return False, "scan hit %s" % label
        code, lines = _sync_live(key)
    except ImportError:
        return False, "tracker not available"
    except Exception as exc:
        return False, "tracker error %s" % type(exc).__name__
    if code != 0:
        return False, "sync exit %d" % code
    return True, "tracker: posted | %s | %s" % (key, _summary(lines))


def run(key: str, outcome: str, old: str) -> int:
    prefix = KEY_PATTERN.match(key).group(1).upper()  # type: ignore[union-attr]
    word = _read_status_word(key)
    text = build_draft(key, word, _board_name(prefix, word), outcome, old)
    if decide_mode(prefix) != MODE_AUTO:
        _store_hints(prefix)
        _print_draft(key, text)
        emit("tracker: draft instead (rules not both auto, set both to auto to sync)")
        return EXIT_OK
    posted, report = _try_post(key, prefix, text)
    if posted:
        emit(report)
        return EXIT_OK
    _print_draft(key, text)
    emit("tracker: draft instead (%s)" % report)
    return EXIT_OK


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="tracker_close", allow_abbrev=False)
    parser.add_argument("key")
    parser.add_argument("--outcome", default="")
    parser.add_argument("--old", default="")
    try:
        args = parser.parse_args(argv)
    except SystemExit:
        return EXIT_USAGE
    if not KEY_PATTERN.match(args.key):
        emit("bad ticket key")
        return EXIT_USAGE
    try:
        return run(args.key.upper(), args.outcome, args.old)
    except Exception as exc:
        emit("tracker: draft instead (%s)" % type(exc).__name__)
        return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
