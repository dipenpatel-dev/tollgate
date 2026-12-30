# Module:      adapters.py
# Description: The tracker registry: a name maps to an adapter that holds one function per verb.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       register and look up adapters; importing a built in module registers its adapter
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import importlib
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Mapping

from connectors.tracker.routes import Route, RouteError

BUILTIN_MODULES = (
    "connectors.tracker.local_adapter",
    "connectors.tracker.plane_adapter",
    "connectors.tracker.jira_adapter",
)


@dataclass(frozen=True)
class RunContext:
    argv: tuple[str, ...]
    route: Route
    env: Mapping[str, str]
    out: Callable[[str], None]
    tickets_root: Path
    state_root: Path


@dataclass(frozen=True)
class Adapter:
    name: str
    verbs: Mapping[str, Callable[[RunContext], int]]


_ADAPTERS: dict[str, Adapter] = {}


def register_adapter(adapter: Adapter) -> None:
    """A second registration of a name replaces the first."""
    _ADAPTERS[adapter.name] = adapter


def get_adapter(name: str) -> Adapter:
    found = _ADAPTERS.get(name)
    if found is None:
        raise RouteError(f"tracker {name} is not registered")
    return found


def adapter_names() -> list[str]:
    return sorted(_ADAPTERS)


def load_builtin() -> None:
    for module in BUILTIN_MODULES:
        importlib.import_module(module)


MISMATCH_LINE = "stopped | prefix does not match the route"


def prefix_matches(ctx: RunContext, prefixes: list[str]) -> bool:
    """True when every parsed prefix is the one the dispatcher routed on. Otherwise say so and write nothing."""
    if all(prefix.upper() == ctx.route.prefix for prefix in prefixes):
        return True
    ctx.out(MISMATCH_LINE)
    return False


def key_prefix(key: str) -> str:
    return key.split("-", 1)[0]
