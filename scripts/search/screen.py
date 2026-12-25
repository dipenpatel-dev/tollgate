"""
module_name: screen.py
description: Patient-data screen for search output. Withholds any passage with a finding, and every passage when the screen cannot load.
author: Dipen Patel (dipenpatel-dev)
date: 2026-12-25
version: 1.0.0
change_log:
  1.0.0: TG-7. Initial version. Shared by ground.py, query_index.py and reference_query.py. Uses scan_levels
         from hooks/phi_patterns.py, so a finding at any level (deny, ask or warn) withholds the passage.
         Fails closed: when phi_patterns cannot be imported, or a scan raises, the excerpt is withheld.
"""
from __future__ import annotations

import pathlib
import sys
from typing import Callable

WITHHELD_TEXT: str = "[excerpt withheld: PHI pattern detected in vault file, review and clean it]"
UNAVAILABLE_TEXT: str = "[excerpt withheld: patient-data screen could not load]"
HOOKS_DIR: pathlib.Path = pathlib.Path(__file__).resolve().parents[2] / "hooks"

Scan = Callable[[list[str]], list]


def load_scan_levels() -> Scan | None:
    """Return phi_patterns.scan_levels, or None when it cannot be imported."""
    hooks = str(HOOKS_DIR)
    if hooks not in sys.path:
        # Append, never insert, so `config` still resolves to the search folder's config.py.
        sys.path.append(hooks)
    try:
        from phi_patterns import scan_levels
    except Exception:
        return None
    return scan_levels


def _withhold(passage: dict, text: str) -> dict:
    passage["excerpt"] = text
    passage["heading"] = ""
    return passage


def screen_passages(passages: list[dict], scan: Scan | None = None) -> list[dict]:
    """Return copies of the passages with flagged excerpts withheld. Never mutates the input, never raises."""
    if scan is None:
        scan = load_scan_levels()
    screened = []
    for passage in passages:
        copy = dict(passage)
        if scan is None:
            screened.append(_withhold(copy, UNAVAILABLE_TEXT))
            continue
        try:
            findings = scan([passage.get("excerpt") or "", passage.get("heading") or ""])
        except Exception:
            screened.append(_withhold(copy, UNAVAILABLE_TEXT))
            continue
        screened.append(_withhold(copy, WITHHELD_TEXT) if findings else copy)
    return screened
