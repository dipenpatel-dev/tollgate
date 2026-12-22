"""Owner approval check for the gate: reads the root owned record and compares it with the file.

Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: helper module for hooks/pre-prompt-expansion-check-gates.py. Not a hook entry. Read only.
Ticket: TG-3

ChangeLog:
  - TG-3: First version. Folder chain check, pinned tickets folder, record read, hash compare.

The record is written by scripts/approvals/tollgate_approve.py, run with sudo by the owner. The gate trusts a
record only when every folder from the top down to it, and the record itself, is owned by the system account
and closed to other writers. Reasons contain the words "owner approval" and never a file's contents or a hash.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import stat
import sys
from dataclasses import dataclass
from typing import Any, Dict, Optional, Tuple

STORE_BASES = {"darwin": "/Library/Tollgate", "linux": "/var/lib/tollgate"}
APPROVALS_SUBDIR = "approvals"
CONFIG_NAME = "config"
CONFIG_KEY = "tickets_root="
STAGES = ("spec", "design")
RECORD_VERSION = 1
RECORD_KEYS = ("v", "ticket", "stage", "sha256", "granted_at", "granted_by_uid")
TRUSTED_UID = 0
MAX_RECORD_BYTES = 4096
MAX_ARTIFACT_BYTES = 1048576
UNSAFE_WRITE_BITS = 0o022
TICKET_ID_RE = r"[A-Z][A-Z0-9]*-[0-9]+"
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
CHUNK_BYTES = 65536
HASH_COMMANDS = {"darwin": "/usr/bin/shasum -a 256", "linux": "/usr/bin/sha256sum"}
NOT_SET_UP = "approvals are not set up on this machine, so there is no owner approval"


@dataclass(frozen=True)
class ApprovalResult:
    """Outcome of an approval check: ok flag plus a plain reason when it fails."""

    ok: bool
    reason: str = ""


def store_base(platform: Optional[str] = None) -> str:
    """Return the approvals base folder for this system, or an empty string when none is supported."""
    return STORE_BASES.get(platform or sys.platform, "")


def hash_command(platform: Optional[str] = None) -> str:
    """The command that prints a file's sha256 on this system."""
    return HASH_COMMANDS.get(platform or sys.platform, HASH_COMMANDS["linux"])


def chain_is_safe(path: str, trusted_uid: int = TRUSTED_UID, start: str = "/") -> Tuple[bool, str]:
    """Check every folder from start down to path: a real folder, system owned, closed to other writers."""
    real, top = os.path.realpath(path), os.path.realpath(start)
    if real != top and not real.startswith(top.rstrip("/") + "/"):
        return False, "{0} is outside {1}".format(real, top)
    folders = [top]
    for part in [p for p in real[len(top):].split("/") if p]:
        folders.append(os.path.join(folders[-1], part))
    for folder in folders:
        try:
            info = os.lstat(folder)
        except OSError:
            return False, "{0} cannot be read".format(folder)
        owned = info.st_uid in (TRUSTED_UID, trusted_uid)
        if not stat.S_ISDIR(info.st_mode) or not owned or info.st_mode & UNSAFE_WRITE_BITS:
            return False, "{0} is not owned by the system account or can be written by others".format(folder)
    return True, ""


def read_plain_file(path: str, max_bytes: int, trusted_uid: Optional[int] = None) -> Optional[bytes]:
    """Read one plain file through one open handle. Return None when it is not safe to read.

    Never follows a link, never blocks on a pipe. When trusted_uid is given the file must be owned by
    that user and closed to group and other writers.
    """
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            return None
        fd = os.open(path, READ_FLAGS)
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
            return None
        if trusted_uid is not None and (info.st_uid != trusted_uid or info.st_mode & UNSAFE_WRITE_BITS):
            return None
        data = b""
        while len(data) <= max_bytes:
            chunk = os.read(fd, CHUNK_BYTES)
            if not chunk:
                break
            data += chunk
    except OSError:
        return None
    finally:
        os.close(fd)
    return data if len(data) <= max_bytes else None


def sha256_of_file(path: str, max_bytes: int = MAX_ARTIFACT_BYTES) -> Optional[str]:
    """Return the hex sha256 of a plain file, or None when it is missing, a link, too large or unreadable."""
    data = read_plain_file(path, max_bytes)
    return None if data is None else hashlib.sha256(data).hexdigest()


def tickets_root_from_config(
    base: str, trusted_uid: int = TRUSTED_UID, chain_start: str = "/"
) -> Tuple[Optional[str], str]:
    """Return (tickets folder, "") from the root owned config, or (None, reason)."""
    safe, why = chain_is_safe(base, trusted_uid, chain_start)
    if not safe:
        return None, "owner approval cannot be checked: {0}".format(why)
    data = read_plain_file(os.path.join(base, CONFIG_NAME), MAX_RECORD_BYTES, trusted_uid)
    if data is None:
        return None, "owner approval cannot be checked: the pinned config is missing or not system owned; run setup again"
    lines = [ln for ln in data.decode("utf-8", "replace").splitlines() if ln.strip()]
    values = [ln[len(CONFIG_KEY):] for ln in lines if ln.startswith(CONFIG_KEY)]
    if len(lines) != 1 or len(values) != 1 or not os.path.isabs(values[0]) or "\0" in values[0]:
        return None, "owner approval cannot be checked: the pinned config is malformed; run setup again"
    if os.path.realpath(values[0]) != values[0]:
        return None, "owner approval cannot be checked: the pinned tickets folder runs through a link; run setup again"
    return values[0], ""


def read_record(path: str, trusted_uid: int = TRUSTED_UID) -> Tuple[Optional[Dict[str, Any]], str]:
    """Read and validate one approval record. Return (record, "") or (None, reason)."""
    data = read_plain_file(path, MAX_RECORD_BYTES, trusted_uid)
    if data is None:
        return None, "the owner approval record is not a plain system owned file"
    try:
        record = json.loads(data.decode("utf-8"))
    except ValueError:
        return None, "the owner approval record is not valid"
    if not isinstance(record, dict) or set(record) != set(RECORD_KEYS):
        return None, "the owner approval record has the wrong keys"
    version = record["v"]
    if type(version) is not int or version != RECORD_VERSION:
        return None, "the owner approval record has an unknown version"
    if not all(isinstance(record[k], str) for k in ("ticket", "stage", "sha256")):
        return None, "the owner approval record has a wrong value type"
    return record, ""


def check_approval(
    ticket: str, stage: str, artifact_path: str, base: Optional[str] = None,
    trusted_uid: int = TRUSTED_UID, chain_start: str = "/",
) -> ApprovalResult:
    """Say whether the owner approved this exact spec or design file. Fails closed on any doubt."""
    try:
        return _check(ticket.upper(), stage, artifact_path, base, trusted_uid, chain_start)
    except (OSError, ValueError) as error:
        return ApprovalResult(False, "owner approval could not be read ({0})".format(type(error).__name__))


def _check(
    ticket: str, stage: str, artifact_path: str, base: Optional[str], trusted_uid: int, chain_start: str
) -> ApprovalResult:
    base = base or store_base()
    if not base or not os.path.isdir(base):
        return ApprovalResult(False, NOT_SET_UP)
    if stage not in STAGES or re.fullmatch(TICKET_ID_RE, ticket) is None:
        return ApprovalResult(False, "owner approval cannot be checked: the ticket or stage name is not valid")
    approvals = os.path.join(base, APPROVALS_SUBDIR)
    safe, why = chain_is_safe(approvals, trusted_uid, chain_start)
    if not safe:
        return ApprovalResult(False, "owner approval cannot be trusted: {0}".format(why))
    record_path = os.path.join(approvals, "{0}-{1}.json".format(ticket, stage))
    if not os.path.lexists(record_path):
        return ApprovalResult(False, "there is no owner approval for the {0} of {1}".format(stage, ticket))
    record, why = read_record(record_path, trusted_uid)
    if record is None:
        return ApprovalResult(False, why)
    if record["ticket"] != ticket or record["stage"] != stage:
        return ApprovalResult(False, "the owner approval record is for a different ticket or stage")
    digest = sha256_of_file(artifact_path)
    if digest is None:
        return ApprovalResult(False, "the {0} file is missing, is not a plain file, or is too large for owner approval".format(stage))
    if not hmac.compare_digest(digest.encode("ascii"), record["sha256"].encode("utf-8", "replace")):
        return ApprovalResult(False, "the {0} changed after the owner approval".format(stage))
    return ApprovalResult(True)
