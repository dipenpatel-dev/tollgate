# Module:      plane_adapter.py
# Description: The plane tracker: forwards create, sync and drift to the Plane connector with translated arguments.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       argument translation and output filtering only; Plane keeps its own ledger and settings
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import re
from typing import Callable

from connectors.plane import cli as plane_cli
from connectors.tracker.adapters import Adapter, RunContext, key_prefix, prefix_matches, register_adapter
from connectors.tracker.args import (
    EMPTY_TITLE_REASON,
    build_create_parser,
    build_drift_parser,
    build_sync_parser,
    title_is_empty,
)

ADAPTER_NAME = "plane"
LIVE_FLAG = "--live"
YES_FLAG = "--yes"
SKIP_PREFIX = "skip | prefix"
PREFIX_IN_SKIP = re.compile(r"^skip \| prefix (\S+)")
DRY_RUN_LINE = "dry-run | plane has no preview; add --live to send"
EXIT_OK = 0
EXIT_STOPPED = 2


def _forward(ctx: RunContext, verb: str, args: list[str]) -> int:
    stopped: list[bool] = []

    def capture(line: str) -> None:
        if line.startswith(SKIP_PREFIX):
            found = PREFIX_IN_SKIP.match(line)
            name = found.group(1) if found else ctx.route.prefix
            ctx.out(f"stopped | prefix {name} is routed to plane but has no project in the Plane settings file")
            stopped.append(True)
        else:
            ctx.out(line)

    code = plane_cli.main([verb, *args], env=ctx.env, out=capture, tickets_root=ctx.tickets_root)
    return EXIT_STOPPED if stopped else code


def _upper_prefix(args: list[str]) -> list[str]:
    """Plane compares the prefix with case, so the value after --prefix goes in upper case."""
    result = list(args)
    for index, token in enumerate(result):
        if token == "--prefix" and index + 1 < len(result):
            result[index + 1] = result[index + 1].upper()
        elif token.startswith("--prefix="):
            result[index] = "--prefix=" + token.split("=", 1)[1].upper()
    return result


def _prefixes(verb: str, argv: list[str]) -> list[str]:
    """Parse the arguments the way every adapter does and return the prefixes they name."""
    if verb == "create":
        return [build_create_parser("tracker create").parse_args(argv).prefix]
    if verb == "sync":
        return [key_prefix(build_sync_parser("tracker sync").parse_args(argv).ticket_id)]
    return [key_prefix(key) for key in build_drift_parser("tracker drift").parse_args(argv).ticket_ids]


def _empty_title(argv: list[str]) -> bool:
    return title_is_empty(build_create_parser("tracker create").parse_args(argv).title)


def _write_verb(verb: str) -> Callable[[RunContext], int]:
    def run(ctx: RunContext) -> int:
        if not prefix_matches(ctx, _prefixes(verb, list(ctx.argv))):
            return EXIT_STOPPED
        if verb == "create" and _empty_title(list(ctx.argv)):
            ctx.out(f"stopped | {EMPTY_TITLE_REASON}")
            return EXIT_STOPPED
        live = LIVE_FLAG in ctx.argv
        args = [item for item in ctx.argv if item != LIVE_FLAG]
        if not live:
            ctx.out(DRY_RUN_LINE)
            return EXIT_OK
        if verb == "create":
            args = _upper_prefix(args) + [YES_FLAG]
        return _forward(ctx, verb, args)
    return run


def plane_drift(ctx: RunContext) -> int:
    if not prefix_matches(ctx, _prefixes("drift", list(ctx.argv))):
        return EXIT_STOPPED
    return _forward(ctx, "drift", list(ctx.argv))


register_adapter(Adapter(ADAPTER_NAME, {
    "create": _write_verb("create"),
    "sync": _write_verb("sync"),
    "drift": plane_drift,
}))
