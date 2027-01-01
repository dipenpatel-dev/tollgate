#!/usr/bin/env python3
# Module:      _common.py
# Description: Shared helpers for the close scripts: one output function, the close state folder,
#              the session id check and the atomic file write.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       No tool of its own. Imported by the other scripts in this folder.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-03)
"""Shared helpers. Standard library plus core.paths only."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.paths import get_path  # noqa: E402

SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
CLOSE_DIR_NAME = "close"
EXIT_OK, EXIT_FAIL, EXIT_USAGE = 0, 1, 2
NOT_SET_UP = "not set up"


def emit(line: str) -> None:
    """The one place the close scripts print a line."""
    print(line)


def state_dir() -> Path:
    """The close folder inside the state folder. Raises core.paths.NotSetUp when there is no state folder."""
    return get_path("state") / CLOSE_DIR_NAME


def valid_session_id(text: object) -> bool:
    """True for a string of 1 to 64 letters, digits, underscore or hyphen."""
    return isinstance(text, str) and SESSION_ID_PATTERN.fullmatch(text) is not None


def write_atomic(path: Path, text: str) -> None:
    """Write the whole file to a temp name in the same folder, then os.replace. Creates the folder."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp-%d" % os.getpid())
    try:
        temp.write_text(text, encoding="utf-8")
        os.replace(str(temp), str(path))
    finally:
        if temp.exists():
            temp.unlink()
