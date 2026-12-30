# Module:      sync_ledger.py
# Description: The per ticket sync ledger: what was already sent to Jira, so nothing is sent twice.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       one JSON file per ticket under the state folder; written atomically with mode 0600
# Version:     1.0
# ChangeLog:
#   - First version, ported from the live Jira sync ledger.

from __future__ import annotations

import contextlib
import json
import os
import secrets
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

LEDGER_FILE = "sync_ledger.json"
KEYS = ("ticket_id", "issue_key", "description_sha", "status_word", "session_offsets", "posted_keys")
LEDGER_MODE = 0o600


class LedgerError(RuntimeError):
    """The ledger file is not valid or cannot be written."""


@dataclass
class SyncLedger:
    ticket_id: str
    issue_key: str
    description_sha: str | None
    status_word: str | None
    session_offsets: dict[str, int]
    posted_keys: list[str]


def ledger_path(state_root: Path, key: str) -> Path:
    return state_root / key / LEDGER_FILE


def _checked(data: Any, path: Path) -> SyncLedger:
    if not isinstance(data, dict) or any(name not in data for name in KEYS):
        raise LedgerError(f"{path.name} is not a complete ledger")
    ok = (
        isinstance(data["ticket_id"], str) and isinstance(data["issue_key"], str)
        and all(data[name] is None or isinstance(data[name], str) for name in ("description_sha", "status_word"))
        and isinstance(data["session_offsets"], dict)
        and all(isinstance(k, str) and isinstance(v, int) and not isinstance(v, bool)
                for k, v in data["session_offsets"].items())
        and isinstance(data["posted_keys"], list) and all(isinstance(k, str) for k in data["posted_keys"])
    )
    if not ok:
        raise LedgerError(f"{path.name} has a value of the wrong type")
    return SyncLedger(**{name: data[name] for name in KEYS})


def load_ledger(path: Path) -> SyncLedger | None:
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise LedgerError(f"{path.name} is not valid JSON") from None
    return _checked(data, path)


def save_ledger(path: Path, ledger: SyncLedger) -> None:
    temp = path.with_name(f"{path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, LEDGER_MODE)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(ledger), indent=2, sort_keys=True))
        os.replace(temp, path)
    except OSError:
        with contextlib.suppress(OSError):
            temp.unlink(missing_ok=True)
        raise LedgerError(f"{path.name} cannot be written") from None
