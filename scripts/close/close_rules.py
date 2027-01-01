#!/usr/bin/env python3
# Module:      close_rules.py
# Description: Stored close rules (auto or draft) per ticket prefix and for the vault push, plus the
#              worktrees and scratch root lines of the paths file.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Reads and writes <state>/config/close-rules.json. Nothing else reads that file by hand.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-03)
#   QA round 1: root set refuses the filesystem root, the home folder and the vault or a parent
#   QA round 2: folders are compared with samefile (case variants) and a folder inside the vault is refused
"""Usage:
    close_rules.py get PREFIX KEY            KEY is tracker_comment or tracker_status
    close_rules.py get-vault push
    close_rules.py set PREFIX KEY VALUE      VALUE is auto or draft
    close_rules.py set-vault push VALUE
    close_rules.py list
    close_rules.py root get worktrees|scratch
    close_rules.py root set worktrees|scratch PATH

Exit codes: 0 done, 1 refused (one label line), 2 bad arguments or not set up.
A missing rule prints `none`. A corrupt rules file prints `corrupt rules file` and is never overwritten.
"""
from __future__ import annotations

import json
import os
import pwd
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit, write_atomic  # noqa: E402
from core import paths  # noqa: E402

RULES_FILE_PARTS = ("config", "close-rules.json")
PREFIX_KEYS = ("tracker_comment", "tracker_status")
VAULT_KEYS = ("push",)
VALUES = ("auto", "draft")
NONE_WORD = "none"
PREFIX_PATTERN = re.compile(r"^[A-Z]+$")
TOP_KEYS = ("prefixes", "vault")


class RuleError(Exception):
    """A refused request. The message is the one label line to print."""


class CorruptRules(RuleError):
    """The rules file exists but is not a valid rules file."""


def rules_path() -> Path:
    return paths.get_path("state").joinpath(*RULES_FILE_PARTS)


def _check_group(group: object, allowed: tuple[str, ...]) -> None:
    if not isinstance(group, dict):
        raise CorruptRules("corrupt rules file")
    for key, value in group.items():
        if key not in allowed or value not in VALUES:
            raise CorruptRules("corrupt rules file")


def _validate(data: object) -> dict:
    if not isinstance(data, dict) or not frozenset(data) <= frozenset(TOP_KEYS):
        raise CorruptRules("corrupt rules file")
    prefixes = data.get("prefixes", {})
    if not isinstance(prefixes, dict):
        raise CorruptRules("corrupt rules file")
    for prefix, group in prefixes.items():
        if not isinstance(prefix, str) or not PREFIX_PATTERN.fullmatch(prefix):
            raise CorruptRules("corrupt rules file")
        _check_group(group, PREFIX_KEYS)
    _check_group(data.get("vault", {}), VAULT_KEYS)
    return {"prefixes": prefixes, "vault": data.get("vault", {})}


def _load() -> dict:
    """The validated rules. A missing file is an empty rule set. Raises CorruptRules."""
    path = rules_path()
    if not path.exists():
        return {"prefixes": {}, "vault": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise CorruptRules("corrupt rules file") from None
    return _validate(data)


def _clean_prefix(prefix: str) -> str:
    text = prefix.strip().upper() if isinstance(prefix, str) else ""
    if not PREFIX_PATTERN.fullmatch(text):
        raise RuleError("bad prefix")
    return text


def _clean_key(key: str, allowed: tuple[str, ...]) -> str:
    if key not in allowed:
        raise RuleError("unknown key")
    return key


def _clean_value(value: str) -> str:
    if value not in VALUES:
        raise RuleError("unknown value")
    return value


def get(prefix: str, key: str) -> str:
    """The stored value for a prefix and key, or `none`."""
    name = _clean_prefix(prefix)
    return _load()["prefixes"].get(name, {}).get(_clean_key(key, PREFIX_KEYS), NONE_WORD)


def get_vault(key: str) -> str:
    """The stored vault value, or `none`."""
    return _load()["vault"].get(_clean_key(key, VAULT_KEYS), NONE_WORD)


def _store(data: dict) -> None:
    write_atomic(rules_path(), json.dumps(data, indent=2, sort_keys=True) + "\n")


def set(prefix: str, key: str, value: str) -> None:  # noqa: A001 - the spec names this function set
    """Store a rule. The same value again writes nothing."""
    name, rule_key, rule_value = _clean_prefix(prefix), _clean_key(key, PREFIX_KEYS), _clean_value(value)
    data = _load()
    group = data["prefixes"].setdefault(name, {})
    if group.get(rule_key) == rule_value:
        return
    group[rule_key] = rule_value
    _store(data)


def set_vault(key: str, value: str) -> None:
    """Store a vault rule. The same value again writes nothing."""
    rule_key, rule_value = _clean_key(key, VAULT_KEYS), _clean_value(value)
    data = _load()
    if data["vault"].get(rule_key) == rule_value:
        return
    data["vault"][rule_key] = rule_value
    _store(data)


def list_rules() -> dict:
    """All stored rules as {"prefixes": {...}, "vault": {...}}."""
    return _load()


def _print_list() -> None:
    data = list_rules()
    lines = ["%s %s %s" % (p, k, v) for p, group in sorted(data["prefixes"].items()) for k, v in sorted(group.items())]
    lines += ["vault %s %s" % (k, v) for k, v in sorted(data["vault"].items())]
    for line in lines or [NONE_WORD]:
        emit(line)


def _same(first: str, second: str) -> bool:
    """True when both paths are the same folder. samefile sees through case variants on a case
    insensitive filesystem; a path that does not exist falls back to a text comparison."""
    try:
        return os.path.samefile(first, second)
    except OSError:
        return first == second


def _chain(path: str) -> list[str]:
    """The path and every parent of it, up to the filesystem root."""
    found = [path]
    while os.path.dirname(found[-1]) != found[-1]:
        found.append(os.path.dirname(found[-1]))
    return found


def _check_root_target(value: str) -> None:
    """Refuse a root that is the filesystem root, the home folder, the vault, a parent of the vault
    or a folder inside the vault."""
    real = os.path.realpath(value.strip())
    if real == os.path.dirname(real):
        raise RuleError("refused: filesystem root")
    homes = {pwd.getpwuid(os.getuid()).pw_dir, os.environ.get("HOME", "")}
    if any(_same(real, os.path.realpath(h)) for h in homes if h):
        raise RuleError("refused: home folder")
    vault = os.path.realpath(str(paths.get_path("vault")))
    if any(_same(real, parent) for parent in _chain(vault)):
        raise RuleError("refused: the vault or a parent of the vault")
    if any(_same(vault, parent) for parent in _chain(real)):
        raise RuleError("refused: a folder inside the vault")


def _root(argv: list[str]) -> None:
    if len(argv) == 2 and argv[0] == "get" and argv[1] in paths.FILE_ONLY_NAMES:
        value = paths.file_value(argv[1])
        emit(str(value) if value is not None else NONE_WORD)
    elif len(argv) == 3 and argv[0] == "set":
        if argv[1] in paths.FILE_ONLY_NAMES:
            _check_root_target(argv[2])
        paths.set_file_line(argv[1], argv[2])
        emit("root %s set" % argv[1])
    else:
        raise ValueError("bad root arguments")


def _run(argv: list[str]) -> None:
    command, rest = argv[0], argv[1:]
    if command == "get" and len(rest) == 2:
        emit(get(*rest))
    elif command == "get-vault" and len(rest) == 1:
        emit(get_vault(rest[0]))
    elif command == "set" and len(rest) == 3:
        set(*rest)
        emit("rule set")
    elif command == "set-vault" and len(rest) == 2:
        set_vault(*rest)
        emit("rule set")
    elif command == "list" and not rest:
        _print_list()
    elif command == "root":
        _root(rest)
    else:
        raise ValueError("bad arguments")


def main(argv: list[str]) -> int:
    if not argv:
        emit("usage: close_rules.py get|get-vault|set|set-vault|list|root ...")
        return EXIT_USAGE
    try:
        _run(argv)
    except paths.NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except RuleError as exc:
        emit(str(exc))
        return EXIT_FAIL
    except ValueError as exc:
        emit(str(exc) if str(exc).startswith("not ") else "bad arguments")
        return EXIT_FAIL if str(exc).startswith("not ") else EXIT_USAGE
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
