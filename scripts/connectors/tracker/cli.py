# Module:      cli.py
# Description: Command line for the tracker connector: create, sync and drift go to the adapter that owns the prefix; route edits the routes file.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       verb dispatch, route commands, exit codes; one emit function writes every output line
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Callable, Mapping, Sequence

from connectors import registry
from connectors.comms.jira_connector import JiraApiError
from connectors.secret_store import SecretStoreError
from connectors.tracker.adapters import RunContext, adapter_names, get_adapter, load_builtin
from connectors.tracker.args import build_create_parser, build_drift_parser, build_sync_parser
from connectors.tracker.routes import (
    LOCAL_TRACKER,
    MAX_NUMBER_WIDTH,
    MIN_NUMBER_WIDTH,
    PREFIX_PATTERN,
    RouteError,
    Route,
    check_route,
    load_routes,
    merge_route,
    parse_pairs,
    resolve,
    routes_path,
    save_routes,
)
from connectors.tracker.sync_ledger import LedgerError
from connectors.tracker.ticket_files import VaultTicketError
from core.paths import NotSetUp, get_path

TICKET_VERBS = ("create", "sync", "drift")
VERBS = TICKET_VERBS + ("route",)
EXIT_OK = 0
EXIT_CONFIG = 1
EXIT_STOPPED = 2
EXIT_TRACKER = 3
TICKETS_PATH_KEY = "tickets"
STATE_PATH_KEY = "state"
STATE_SUBFOLDER = "tracker"
KEY_TOKEN = re.compile(r"^[A-Za-z]+-[0-9]+$")
PLANE_TRACKER = "plane"
HELP_FLAGS = ("-h", "--help")
PARSERS = {"create": build_create_parser, "sync": build_sync_parser, "drift": build_drift_parser}
SETUP_NOTE = "note | {name} needs its own setup: python3 $TOLLGATE_HOME/scripts/connectors/connect.py on {name}"


def emit(line: str) -> None:
    """Write one output line to standard output."""
    sys.stdout.write(line + "\n")


def find_prefix(verb: str, argv: list[str]) -> str | None:
    """The prefix a ticket verb is about, upper case, or None. Key tokens in argv are upper-cased in place."""
    found: str | None = None
    for index, token in enumerate(argv):
        if verb == "create":
            if token == "--prefix" and index + 1 < len(argv):
                found = argv[index + 1]
            elif token.startswith("--prefix="):
                found = token.split("=", 1)[1]
        elif KEY_TOKEN.fullmatch(token):
            argv[index] = token.upper()
            found = found or token.split("-", 1)[0]
    return found.upper() if found else None


def _main_parser() -> argparse.ArgumentParser:
    return argparse.ArgumentParser(
        prog="tracker", allow_abbrev=False, usage="tracker {create,sync,drift,route} ...",
        description="Create, sync and check tickets; route sets which tracker owns each prefix. "
                    "Run tracker VERB --help for the options of one verb.")


def _run_ticket_verb(
    verb: str, argv: list[str], env: Mapping[str, str] | None, out: Callable[[str], None],
    routes_file: Path | None, roots: tuple[Path | None, Path | None],
) -> int:
    if any(token in HELP_FLAGS for token in argv):
        PARSERS[verb](f"tracker {verb}").parse_args(["--help"])
    environment = env if env is not None else os.environ
    tickets_root = roots[0] if roots[0] is not None else get_path(TICKETS_PATH_KEY, env)
    state_root = roots[1] if roots[1] is not None else get_path(STATE_PATH_KEY, env) / STATE_SUBFOLDER
    routes = load_routes(routes_file or routes_path(env), adapter_names())
    if verb == "drift":
        if not argv:
            out("stopped | not a ticket id or missing --prefix")
        return max((_one_drift(key, routes, environment, out, tickets_root, state_root) for key in argv),
                   default=EXIT_STOPPED)
    prefix = find_prefix(verb, argv)
    if prefix is None:
        out("stopped | not a ticket id or missing --prefix")
        return EXIT_STOPPED
    route = resolve(routes, prefix)
    run = get_adapter(route.tracker).verbs.get(verb)
    if run is None:
        out(f"stopped | {route.tracker} does not support {verb}")
        return EXIT_STOPPED
    return run(RunContext(tuple(argv), route, environment, out, tickets_root, state_root))


def _one_drift(
    key: str, routes: Mapping[str, Route], env: Mapping[str, str],
    out: Callable[[str], None], tickets_root: Path, state_root: Path,
) -> int:
    """Each key goes to the adapter of its own prefix."""
    prefix = find_prefix("drift", [key])
    if prefix is None:
        out("stopped | not a ticket id or missing --prefix")
        return EXIT_STOPPED
    route = resolve(routes, prefix)
    own = get_adapter(route.tracker).verbs.get("drift")
    if own is None:
        out(f"stopped | {route.tracker} does not support drift")
        return EXIT_STOPPED
    return own(RunContext((key.upper(),), route, env, out, tickets_root, state_root))


def _route_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="tracker route", allow_abbrev=False)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("list", allow_abbrev=False)
    add = actions.add_parser("add", allow_abbrev=False)
    add.add_argument("prefix")
    add.add_argument("tracker")
    add.add_argument("--status", action="append", default=[])
    add.add_argument("--issue-type", action="append", default=[], dest="issue_type")
    add.add_argument("--number-width", type=int, default=None, dest="number_width")
    actions.add_parser("remove", allow_abbrev=False).add_argument("prefix")
    return parser


def _route_add(
    args: argparse.Namespace, routes: dict[str, Route], path: Path, env: Mapping[str, str] | None,
    out: Callable[[str], None],
) -> int:
    prefix = args.prefix.upper()
    if not PREFIX_PATTERN.fullmatch(prefix):
        raise RouteError("a prefix must be letters only")
    if args.number_width is not None and not MIN_NUMBER_WIDTH <= args.number_width <= MAX_NUMBER_WIDTH:
        raise RouteError("number width must be 1 to 6")
    statuses = parse_pairs(args.status, "--status", str.upper)
    issue_types = parse_pairs(args.issue_type, "--issue-type", str.lower)
    new = merge_route(routes.get(prefix), prefix, args.tracker, statuses, issue_types, args.number_width)
    get_adapter(new.tracker)
    check_route(new, adapter_names(), path.name)
    routes[prefix] = new
    _write_routes(path, routes)
    out(f"route | {prefix} | {new.tracker}")
    if new.tracker != LOCAL_TRACKER and not _is_on(new.tracker, env):
        out(SETUP_NOTE.format(name=new.tracker))
    if new.tracker == PLANE_TRACKER:
        out("note | add the prefix to the Plane settings file")
    return EXIT_OK


def _write_routes(path: Path, routes: dict[str, Route]) -> None:
    """Save the routes file. A folder or file that cannot be written is a config stop, not a traceback."""
    try:
        save_routes(path, routes)
    except OSError:
        raise RouteError(f"{path.name}: cannot be written") from None


def _is_on(name: str, env: Mapping[str, str] | None) -> bool:
    try:
        return registry.is_on(name, env)
    except NotSetUp:
        return False


def _run_route(
    argv: list[str], env: Mapping[str, str] | None, out: Callable[[str], None], routes_file: Path | None,
) -> int:
    args = _route_parser().parse_args(argv)
    path = routes_file or routes_path(env)
    routes = load_routes(path, adapter_names())
    if args.action == "add":
        return _route_add(args, routes, path, env, out)
    if args.action == "remove":
        prefix = args.prefix.upper()
        if routes.pop(prefix, None) is None:
            out(f"route | {prefix} | not listed")
        else:
            _write_routes(path, routes)
            out(f"route | {prefix} | removed")
        return EXIT_OK
    if not routes:
        out("no routes: every prefix is local")
    for prefix, route in sorted(routes.items()):
        out(f"{prefix} | {route.tracker} | statuses={len(route.statuses)} issue_types={len(route.issue_types)}")
    return EXIT_OK


def main(
    argv: Sequence[str],
    *,
    env: Mapping[str, str] | None = None,
    out: Callable[[str], None] = emit,
    routes_file: Path | None = None,
    tickets_root: Path | None = None,
    state_root: Path | None = None,
) -> int:
    """Run one command. The keyword arguments let tests point at temporary folders."""
    load_builtin()
    items = list(argv)
    if not items or (items[0] not in VERBS and items[0] not in HELP_FLAGS):
        out("stopped | verb must be one of create, sync, drift, route")
        return EXIT_STOPPED
    verb, rest = items[0], items[1:]
    try:
        if verb in HELP_FLAGS:
            _main_parser().parse_args(["--help"])
        if verb == "route":
            return _run_route(rest, env, out, routes_file)
        return _run_ticket_verb(verb, rest, env, out, routes_file, (tickets_root, state_root))
    except SystemExit as stop:
        return stop.code if isinstance(stop.code, int) else 0
    except (NotSetUp, SecretStoreError) as error:
        sys.stderr.write(str(error) + "\n")
        return EXIT_STOPPED
    except LedgerError as error:
        out(f"stopped | {error}")
        return EXIT_STOPPED
    except (RouteError, VaultTicketError) as error:
        out(f"stopped | {error}")
        return EXIT_CONFIG
    except JiraApiError as error:
        out(f"stopped | {error}")
        return EXIT_TRACKER
