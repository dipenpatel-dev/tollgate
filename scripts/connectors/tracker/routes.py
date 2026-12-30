# Module:      routes.py
# Description: The routes file: which tracker owns each ticket prefix, with status and issue type names per route.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       load, save, resolve and merge routes; the file sits in the state folder; nothing is sent anywhere
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Collection, Mapping, Sequence

from connectors.tracker.ticket_files import CONTROL_CHARACTERS
from core.paths import get_path

WORK_TYPES = ("feature", "fix", "research")
LOCAL_TRACKER = "local"
STATE_PATH_KEY = "state"
CONFIG_SUBFOLDER = "config"
ROUTES_FILE_NAME = "tracker-routes.json"
MIN_NUMBER_WIDTH = 1
MAX_NUMBER_WIDTH = 6
PREFIX_PATTERN = re.compile(r"[A-Z]+")
FILE_KEYS = ("routes",)
ROUTE_KEYS = ("tracker", "statuses", "issue_types", "number_width")


class RouteError(RuntimeError):
    """Raised when the routes file or a route command is not valid. The message never holds file content."""


@dataclass(frozen=True)
class Route:
    prefix: str
    tracker: str
    statuses: Mapping[str, str]
    issue_types: Mapping[str, str]
    number_width: int


def routes_path(env: Mapping[str, str] | None = None) -> Path:
    return get_path(STATE_PATH_KEY, env) / CONFIG_SUBFOLDER / ROUTES_FILE_NAME


def _text_map(value: object, label: str, name: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise RouteError(f"{name}: {label} must be a map of text to text")
    for key, item in value.items():
        if not isinstance(key, str) or not isinstance(item, str):
            raise RouteError(f"{name}: {label} must be a map of text to text")
    return dict(value)


def _text_problem(pairs: Mapping[str, str]) -> bool:
    """True when a name or a value is empty or holds a control or direction character."""
    return any(
        not key.strip() or not item.strip() or CONTROL_CHARACTERS.search(key) or CONTROL_CHARACTERS.search(item)
        for key, item in pairs.items()
    )


def check_route(route: Route, known: Collection[str], name: str) -> None:
    """The checks a route must pass to be saved or loaded. The same function runs before a save and on a load."""
    if not PREFIX_PATTERN.fullmatch(route.prefix):
        raise RouteError(f"{name}: a prefix is not capital letters")
    if route.tracker not in known:
        raise RouteError(f"{name}: route {route.prefix} names a tracker that is not registered")
    if any(key not in WORK_TYPES for key in route.issue_types):
        raise RouteError(f"{name}: route {route.prefix} has an issue type key outside the work types")
    if _text_problem(route.statuses) or _text_problem(route.issue_types):
        raise RouteError(f"{name}: route {route.prefix} has an empty name or value, or a control character")
    width = route.number_width
    if isinstance(width, bool) or not MIN_NUMBER_WIDTH <= width <= MAX_NUMBER_WIDTH:
        raise RouteError(f"{name}: route {route.prefix} number_width is not 1 to 6")


def _read_route(prefix: str, raw: object, known: Collection[str], name: str) -> Route:
    if not PREFIX_PATTERN.fullmatch(prefix):
        raise RouteError(f"{name}: a prefix is not capital letters")
    if not isinstance(raw, dict):
        raise RouteError(f"{name}: route {prefix} is not an object")
    extra = [key for key in raw if key not in ROUTE_KEYS]
    if extra:
        raise RouteError(f"{name}: route {prefix} has an unknown key")
    tracker = raw.get("tracker")
    if not isinstance(tracker, str) or tracker not in known:
        raise RouteError(f"{name}: route {prefix} names a tracker that is not registered")
    statuses = _text_map(raw.get("statuses", {}), "statuses", name)
    issue_types = _text_map(raw.get("issue_types", {}), "issue_types", name)
    width = raw.get("number_width", MIN_NUMBER_WIDTH)
    if isinstance(width, bool) or not isinstance(width, int):
        raise RouteError(f"{name}: route {prefix} number_width is not 1 to 6")
    route = Route(prefix, tracker, statuses, issue_types, width)
    check_route(route, known, name)
    return route


def load_routes(path: Path, known: Collection[str]) -> dict[str, Route]:
    """A missing file gives no routes. Anything wrong in the file raises RouteError."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except (OSError, UnicodeDecodeError):
        raise RouteError(f"{path.name}: cannot be read") from None
    try:
        data = json.loads(text)
    except ValueError:
        raise RouteError(f"{path.name}: is not valid JSON") from None
    if not isinstance(data, dict) or any(key not in FILE_KEYS for key in data):
        raise RouteError(f"{path.name}: has an unknown key")
    table = data.get("routes", {})
    if not isinstance(table, dict):
        raise RouteError(f"{path.name}: routes is not an object")
    return {prefix: _read_route(prefix, raw, known, path.name) for prefix, raw in table.items()}


def save_routes(path: Path, routes: Mapping[str, Route]) -> None:
    """Write the whole file: a temp file in the same folder, then os.replace."""
    table = {
        prefix: {
            "tracker": route.tracker,
            "statuses": dict(route.statuses),
            "issue_types": dict(route.issue_types),
            "number_width": route.number_width,
        }
        for prefix, route in sorted(routes.items())
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"routes": table}, indent=2, sort_keys=True) + "\n")
        os.replace(temp_name, path)
    except BaseException:
        Path(temp_name).unlink(missing_ok=True)
        raise


def resolve(routes: Mapping[str, Route], prefix: str) -> Route:
    """A listed prefix gives its route. Any other prefix is local, the safe side."""
    key = prefix.upper()
    found = routes.get(key)
    return found if found is not None else Route(key, LOCAL_TRACKER, {}, {}, MIN_NUMBER_WIDTH)


def parse_pairs(items: Sequence[str], label: str, fold: Callable[[str], str]) -> dict[str, str]:
    """Read A=B items. The key goes through fold; the value is kept as typed."""
    pairs: dict[str, str] = {}
    for item in items:
        key, separator, value = item.partition("=")
        if not separator or not key.strip() or not value.strip():
            raise RouteError(f"{label} needs the form NAME=VALUE")
        pairs[fold(key.strip())] = value.strip()
    return pairs


def merge_route(
    existing: Route | None,
    prefix: str,
    tracker: str,
    statuses: Mapping[str, str],
    issue_types: Mapping[str, str],
    number_width: int | None,
) -> Route:
    """The tracker is replaced. New pairs win and the other existing pairs stay."""
    old_statuses = existing.statuses if existing else {}
    old_types = existing.issue_types if existing else {}
    if number_width is None:
        number_width = existing.number_width if existing else MIN_NUMBER_WIDTH
    return Route(prefix, tracker, {**old_statuses, **statuses}, {**old_types, **issue_types}, number_width)
