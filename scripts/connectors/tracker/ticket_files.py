# Module:      ticket_files.py
# Description: Reads ticket state files and writes a new ticket folder in the vault. Standard library only.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       vault side of the tracker connector; write_new_ticket_folder is the only writer and is create-only
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import importlib
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from core.paths import iter_ticket_folders, ticket_folder

FRONTMATTER_FENCE = "---"
STATE_FILE_SUFFIX = "-state.md"
SESSION_FILE_INFIX = "-session-"
PLACEHOLDER_PATTERN = re.compile(r"\{([a-z_]+)\}")
STATUS_SPLIT_PATTERN = re.compile(r"\s+[\(\-]")
SAFE_WORD_PATTERN = re.compile(r"[A-Za-z0-9_\-]+")
TICKET_ID_PATTERN = re.compile(r"([A-Za-z]+)-([0-9]+)")
CONTROL_CHARACTERS = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b\u200e\u200f\u2028-\u202e\u2066-\u2069\ufeff]")
NONCHARACTERS = "\ufdd0-\ufdef" + "".join(chr(p * 0x10000 + 0xFFFE) + chr(p * 0x10000 + 0xFFFF) for p in range(17))
JOINERS = "\u200c\u200d"
ESCAPED_CHARACTERS = re.compile("[" + CONTROL_CHARACTERS.pattern[1:-1] + JOINERS + NONCHARACTERS + "]")
ROUTE_HIDDEN = re.compile("[" + CONTROL_CHARACTERS.pattern[1:-1] + JOINERS + "]")
PLAIN_NON_TEXT = re.compile(r"^(?:[-+]?\d+(?:\.\d+)?|true|false|null|~)$", re.IGNORECASE)
KEY_LINE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*):(?:\s+(.*))?$")
SAFE_TEXT_LIMIT = 80


class VaultTicketError(RuntimeError):
    """Raised when a ticket file or folder cannot be read or written."""


class VaultFolderExistsError(VaultTicketError):
    """Raised when the folder for a new ticket already exists."""


@dataclass(frozen=True)
class TicketState:
    ticket_id: str
    title: str
    status_word: str
    front: Mapping[str, str | None]
    body_text: str
    raw_text: str
    state_path: Path


def parse_ticket_id(text: str) -> tuple[str, int] | None:
    match = TICKET_ID_PATTERN.fullmatch(text)
    return None if match is None else (match.group(1), int(match.group(2)))


def safe_text(text: str, limit: int = SAFE_TEXT_LIMIT) -> str:
    """Remove control characters and cap the length, so the text is safe to print."""
    return CONTROL_CHARACTERS.sub("", text)[:limit]


def normalize_status_word(raw: str) -> str:
    head = STATUS_SPLIT_PATTERN.split(raw.strip(), maxsplit=1)[0]
    return head.upper().replace(" ", "_").replace("-", "_")


def format_key(prefix: str, number: int, width: int) -> str:
    return f"{prefix}-{number:0{width}d}"


def highest_local_number(prefix: str, tickets_root: Path) -> int:
    pattern = re.compile(rf"^{re.escape(prefix)}-([0-9]+)$", re.IGNORECASE | re.ASCII)
    highest = 0
    for child in iter_ticket_folders(tickets_root):
        match = pattern.match(child.name)
        if match:
            highest = max(highest, int(match.group(1)))
    return highest


def _children(tickets_root: Path) -> list[Path]:
    try:
        return sorted(child for child in tickets_root.iterdir() if child.is_dir() or child.is_symlink())
    except OSError:
        return []


def check_tickets_target(prefix: str, tickets_root: Path) -> None:
    """Refuse a tickets folder or a prefix folder that is a symbolic link. Reads only."""
    if tickets_root.is_symlink():
        raise VaultTicketError("the tickets folder is a symbolic link")
    for child in _children(tickets_root):
        if child.name.isalpha() and child.name.upper() == prefix and child.is_symlink():
            raise VaultTicketError(f"the {prefix} folder is a symbolic link")


def new_ticket_folder(key: str, tickets_root: Path) -> Path:
    """Where a new ticket folder goes: its prefix folder, else flat beside flat tickets, else a new prefix folder."""
    prefix = key.split("-", 1)[0].upper()
    flat = re.compile(rf"^{re.escape(prefix)}-[0-9]+$", re.IGNORECASE | re.ASCII)
    check_tickets_target(prefix, tickets_root)
    children = _children(tickets_root)
    for child in children:
        if child.name.isalpha() and child.name.upper() == prefix:
            if child.is_symlink():
                raise VaultTicketError(f"the {prefix} folder is a symbolic link")
            return child / key
    if any(flat.match(child.name) for child in children):
        return tickets_root / key
    return tickets_root / prefix / key


def find_folder(key: str, tickets_root: Path) -> Path | None:
    found = ticket_folder(key, tickets_root)
    if found is not None and found.is_symlink():
        raise VaultTicketError(f"folder for {key} is a symbolic link")
    return found


def is_plain_file(folder: Path, path: Path) -> bool:
    """True for a file that is not a symbolic link and whose real path sits inside the ticket folder."""
    if path.is_symlink():
        return False
    try:
        path.resolve().relative_to(folder.resolve())
    except (ValueError, OSError):
        return False
    return True


def read_vault_text(folder: Path, path: Path) -> str:
    """Read one ticket file as UTF-8. Any problem is a VaultTicketError that names the file, never its content."""
    if not is_plain_file(folder, path):
        raise VaultTicketError(f"{path.name} cannot be read")
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        raise VaultTicketError(f"{path.name} cannot be read") from None


def read_optional(folder: Path, name: str) -> str | None:
    """An optional ticket file, or None when it is missing or is a symbolic link (skipped, never read)."""
    path = folder / name
    if not path.is_file() or not is_plain_file(folder, path):
        return None
    return read_vault_text(folder, path)


def _scalar(raw: str) -> str | None:
    value = raw.strip()
    if value.startswith('"'):
        parsed = json.loads(value)
        return parsed if isinstance(parsed, str) else None
    if len(value) >= 2 and value[0] == "'" and value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return None if PLAIN_NON_TEXT.match(value) else value


def _read_front(front_text: str, name: str) -> dict[str, str | None]:
    """A small reader for flat key: value frontmatter. Nested lines are skipped."""
    front: dict[str, str | None] = {}
    for line in front_text.splitlines():
        if not line.strip() or line.startswith(("#", " ", "\t", "-")):
            continue
        match = KEY_LINE.match(line)
        if match is None:
            raise VaultTicketError(f"{name}: frontmatter is not valid")
        try:
            front[match.group(1)] = _scalar(match.group(2) or "")
        except ValueError:
            raise VaultTicketError(f"{name}: frontmatter is not valid") from None
    return front


def _split_frontmatter(text: str, name: str) -> tuple[str, str]:
    lines = text.splitlines(keepends=True)
    fences = [i for i, line in enumerate(lines) if line.rstrip("\r\n") == FRONTMATTER_FENCE]
    if len(fences) < 2:
        raise VaultTicketError(f"{name}: frontmatter is missing")
    return "".join(lines[fences[0] + 1:fences[1]]), "".join(lines[fences[1] + 1:])


def _gate_rules() -> object:
    """Load the gate rules module from the hooks folder, which the scan module locates."""
    sync_folder = str(Path(__file__).resolve().parents[2] / "sync")
    if sync_folder not in sys.path:
        sys.path.insert(0, sync_folder)
    try:
        scan = importlib.import_module("vault_write_scan")
        hooks = str(scan.hooks_dir())
        if hooks not in sys.path:
            sys.path.insert(0, hooks)
        return importlib.import_module("gate_rules")
    except ImportError:
        raise VaultTicketError("hooks not found; set TOLLGATE_HOME") from None


def _status_of(front: Mapping[str, str | None], body_text: str, name: str) -> str:
    status = front.get("status")
    if isinstance(status, str) and status:
        return status
    result = _gate_rules().read_status(body_text)  # type: ignore[attr-defined]
    if result.ok:
        return str(result.value)
    raise VaultTicketError(f"{name}: key status is missing or not text")


def parse_state_text(text: str, name: str) -> TicketState:
    front_text, body_text = _split_frontmatter(text, name)
    front = _read_front(front_text, name)
    title = front.get("title")
    if not isinstance(title, str):
        raise VaultTicketError(f"{name}: key title is missing or not text")
    ticket = front.get("ticket")
    return TicketState(
        ticket_id=ticket if isinstance(ticket, str) else "",
        title=title,
        status_word=_status_of(front, body_text, name),
        front=front,
        body_text=body_text,
        raw_text=text,
        state_path=Path(name),
    )


def read_state(folder: Path, key: str) -> TicketState:
    path = folder / f"{key}{STATE_FILE_SUFFIX}"
    try:
        text = read_vault_text(folder, path)
    except VaultTicketError:
        raise VaultTicketError(f"state file {path.name} cannot be read") from None
    state = parse_state_text(text, path.name)
    return TicketState(state.ticket_id, state.title, state.status_word, state.front,
                       state.body_text, state.raw_text, path)


def json_text(value: str) -> str:
    """A JSON string with real UTF-8 characters. Control, line separator and direction characters stay escaped."""
    try:
        value.encode("utf-8")
    except UnicodeEncodeError:
        raise VaultTicketError("text holds characters that cannot be stored") from None
    return ESCAPED_CHARACTERS.sub(_escape, json.dumps(value, ensure_ascii=False))


def _escape(match: re.Match[str]) -> str:
    """A JSON escape for one character; a character above U+FFFF becomes a surrogate pair."""
    code = ord(match.group())
    if code > 0xFFFF:
        code -= 0x10000
        return f"\\u{0xD800 + (code >> 10):04x}\\u{0xDC00 + (code & 0x3FF):04x}"
    return f"\\u{code:04x}"


def render_initial_state(
    template: str, *, key: str, title: str, priority: str, scope: str, repo: str, work_type: str, today: str,
) -> str:
    for label, value in (("priority", priority), ("work_type", work_type)):
        if not SAFE_WORD_PATTERN.fullmatch(value):
            raise VaultTicketError(f"{label} holds characters that cannot be stored")
    values: Mapping[str, str] = {
        "ticket_id": key, "title": json_text(title), "priority": priority,
        "scope": json_text(scope), "repo": json_text(repo), "work_type": work_type, "today": today,
    }

    def fill(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in values:
            raise VaultTicketError(f"template placeholder {name} has no value")
        return values[name]

    return PLACEHOLDER_PATTERN.sub(fill, template)


def write_new_ticket_folder(folder: Path, state_text: str, key: str) -> Path:
    """Create the folder and the state file. Create-only: an existing folder stops the write."""
    state_path = folder / f"{key}{STATE_FILE_SUFFIX}"
    made_parent = not folder.parent.exists()
    try:
        folder.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        raise VaultFolderExistsError(f"folder for {key} exists") from None
    except OSError:
        raise VaultTicketError(f"folder for {key} cannot be created") from None
    try:
        with state_path.open("x", encoding="utf-8") as handle:
            handle.write(state_text)
    except OSError:
        state_path.unlink(missing_ok=True)
        folder.rmdir()
        if made_parent and not any(folder.parent.iterdir()):
            folder.parent.rmdir()
        raise VaultTicketError(f"state file for {key} cannot be written") from None
    return state_path


def session_log_files(folder: Path, key: str) -> list[Path]:
    if not folder.is_dir():
        return []
    found = folder.glob(f"{key}{SESSION_FILE_INFIX}*.md")
    return sorted((path for path in found if is_plain_file(folder, path)), key=lambda path: path.name)
