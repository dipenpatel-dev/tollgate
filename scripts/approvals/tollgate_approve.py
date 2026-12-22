#!/usr/bin/env python3
"""
module_name: tollgate_approve.py
description: Owner grant program. Run with sudo in a terminal to approve the spec or design of one ticket. Writes a record only root can write; the gate reads it.
author: Dipen Patel (dipenpatel-dev)
date:
version: 1.0.0
scope: Installed as a root owned copy by setup_approvals.sh. Standard library only. Python 3.9 compatible because it runs under /usr/bin/python3 -I.
ticket: TG-3
change_log:
  1.0.0: TG-3. First version of the grant program.
"""
from __future__ import annotations

import hmac
import json
import os
import re
import shlex
import stat
import sys
import tempfile
from datetime import datetime
from hashlib import sha256
from typing import Callable, Dict, List, Optional, Tuple

STORE_BASES = {"darwin": "/Library/Tollgate", "linux": "/var/lib/tollgate"}
HASH_COMMANDS = {"darwin": "/usr/bin/shasum -a 256", "linux": "/usr/bin/sha256sum"}
APPROVALS_SUBDIR = "approvals"
CONFIG_NAME = "config"
CONFIG_KEY = "tickets_root="
STAGES = ("spec", "design")
RECORD_VERSION = 1
RECORD_KEYS = ("v", "ticket", "stage", "sha256", "granted_at", "granted_by_uid")
MAX_ARTIFACT_BYTES = 1048576
MAX_CONFIG_BYTES = 4096
TICKET_ID_RE = r"[A-Z][A-Z0-9]*-[0-9]+"
TRUSTED_UID = 0
HASH_PREFIX_CHARS = 8
MAX_HEADINGS_SHOWN = 40
MAX_HEADING_CHARS = 120
EXPECTED_ARGS = 2
UNSAFE_WRITE_BITS = 0o022
RECORD_MODE = 0o644
TEMP_PREFIX = ".tmp-"
READ_FLAGS = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
CHUNK_BYTES = 65536


class ApproveError(Exception):
    """A plain reason the approval was not granted."""


def parse_args(argv: List[str]) -> Tuple[str, str]:
    """Return the ticket key and the stage, or raise with the usage line."""
    usage = "usage: tollgate_approve.py TICKET spec|design"
    if len(argv) != EXPECTED_ARGS:
        raise ApproveError(usage)
    key = argv[0].upper()
    if re.fullmatch(TICKET_ID_RE, key) is None or argv[1] not in STAGES:
        raise ApproveError(usage)
    return key, argv[1]


def chain_problem(path: str, trusted_uid: int, start: str = "/") -> str:
    """Return a reason when a folder from start down to path is unsafe, else an empty string."""
    real = os.path.realpath(path)
    top = os.path.realpath(start)
    prefix = top.rstrip("/") + "/"
    if real != top and not real.startswith(prefix):
        return "%s is outside %s" % (real, top)
    folders = [top]
    for part in [p for p in real[len(top):].split("/") if p]:
        folders.append(os.path.join(folders[-1], part))
    for folder in folders:
        try:
            info = os.lstat(folder)
        except OSError:
            return "%s cannot be read" % folder
        owned = info.st_uid in (TRUSTED_UID, trusted_uid)
        if not stat.S_ISDIR(info.st_mode) or not owned or info.st_mode & UNSAFE_WRITE_BITS:
            return "%s is not owned by the system account or can be written by others" % folder
    return ""


def read_open_file(path: str, limit: int, trusted_uid: Optional[int] = None) -> Tuple[bytes, os.stat_result]:
    """Read one plain file through one open handle. Never follows a link, never blocks on a pipe."""
    try:
        if not stat.S_ISREG(os.lstat(path).st_mode):
            raise ApproveError("%s is not a plain file" % path)
        fd = os.open(path, READ_FLAGS)
    except OSError:
        raise ApproveError("%s cannot be opened as a plain file" % path)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size > limit:
            raise ApproveError("%s is not a plain file or is too large" % path)
        if trusted_uid is not None and (info.st_uid != trusted_uid or info.st_mode & UNSAFE_WRITE_BITS):
            raise ApproveError("%s is not owned by the system account or can be written by others" % path)
        data = b""
        while len(data) <= limit:
            chunk = os.read(fd, CHUNK_BYTES)
            if not chunk:
                break
            data += chunk
    finally:
        os.close(fd)
    if len(data) > limit:
        raise ApproveError("%s is too large" % path)
    return data, info


def read_config(base: str, trusted_uid: int, chain_start: str = "/") -> str:
    """Return the pinned tickets folder from the root owned config file."""
    problem = chain_problem(base, trusted_uid, chain_start)
    if problem:
        raise ApproveError(problem)
    path = os.path.join(base, CONFIG_NAME)
    data, _ = read_open_file(path, MAX_CONFIG_BYTES, trusted_uid)
    lines = [ln for ln in data.decode("utf-8", "replace").splitlines() if ln.strip()]
    values = [ln[len(CONFIG_KEY):] for ln in lines if ln.startswith(CONFIG_KEY)]
    if len(lines) != 1 or len(values) != 1 or not os.path.isabs(values[0]) or "\0" in values[0]:
        raise ApproveError("the config file must hold exactly one absolute tickets_root line; run setup again")
    if os.path.realpath(values[0]) != values[0]:
        raise ApproveError("the pinned tickets folder now resolves through a link; run setup again")
    return values[0]


def find_ticket_folder(key: str, tickets_root: str) -> str:
    """Return the ticket folder, looking in the root and then in one prefix folder."""
    real_root = os.path.realpath(tickets_root)
    candidates = [os.path.join(real_root, key)]
    prefix = key.split("-")[0]
    if os.path.isdir(real_root):
        names = sorted(n for n in os.listdir(real_root) if n.upper() == prefix)
        candidates += [os.path.join(real_root, n, key) for n in names]
    for candidate in candidates:
        real = os.path.realpath(candidate)
        if os.path.isdir(real) and real.startswith(real_root.rstrip("/") + "/"):
            return real
    raise ApproveError("no folder for ticket %s" % key)


def read_artifact(folder: str, key: str, stage: str) -> Tuple[bytes, int, float]:
    """Read the spec or design file once. Return its bytes, size and last change time."""
    path = os.path.join(folder, "%s-%s.md" % (key, stage))
    data, info = read_open_file(path, MAX_ARTIFACT_BYTES)
    return data, len(data), info.st_mtime


def printable(text: str) -> str:
    """Drop control characters so a file cannot draw over the owner's terminal."""
    return "".join(ch for ch in text if ch.isprintable())


def confirm(key: str, stage: str, path: str, text: bytes, digest: str, size: int, changed: float,
            interactive: bool, read_line: Callable[[str], str]) -> None:
    """Show what was read, then require the owner to type the start of a hash they computed."""
    if not interactive:
        raise ApproveError("this must run in a terminal, typed by the owner")
    heads = [ln for ln in text.decode("utf-8", "replace").splitlines() if ln.startswith("#")]
    stamp = datetime.fromtimestamp(changed).isoformat(timespec="seconds")
    out = sys.stdout
    out.write("Ticket: %s\nStage: %s\nFile: %s\nSize: %d bytes\nLast changed: %s\n" % (key, stage, printable(path), size, stamp))
    out.write("Headings read from the file:\n")
    for line in heads[:MAX_HEADINGS_SHOWN]:
        out.write("  %s\n" % printable(line)[:MAX_HEADING_CHARS])
    out.write("In your own terminal, run: %s %s\n" % (HASH_COMMANDS.get(sys.platform, HASH_COMMANDS["linux"]), shlex.quote(printable(path))))
    answer = read_line("Type the first %d characters of the sha256 you computed: " % HASH_PREFIX_CHARS)
    typed = answer.strip().lower().encode("utf-8", "replace")
    if not hmac.compare_digest(typed, digest[:HASH_PREFIX_CHARS].encode("ascii")):
        raise ApproveError("not confirmed")


def build_record(key: str, stage: str, digest: str, uid: int, now: datetime) -> Dict[str, object]:
    """Build the record with exactly the agreed keys."""
    return {
        "v": RECORD_VERSION,
        "ticket": key,
        "stage": stage,
        "sha256": digest,
        "granted_at": now.isoformat(timespec="seconds"),
        "granted_by_uid": uid,
    }


def write_record(approvals_dir: str, record: Dict[str, object]) -> str:
    """Write the record to a temp file in the same folder, then swap it in. Latest grant wins."""
    final = os.path.join(approvals_dir, "%s-%s.json" % (record["ticket"], record["stage"]))
    temp = ""
    try:
        fd, temp = tempfile.mkstemp(dir=approvals_dir, prefix=TEMP_PREFIX)
        try:
            handle = os.fdopen(fd, "w")
        except BaseException:
            os.close(fd)
            raise
        with handle:
            os.fchmod(handle.fileno(), RECORD_MODE)
            handle.write(json.dumps(record, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp, final)
    except Exception as exc:
        if temp and os.path.exists(temp):
            os.unlink(temp)
        raise ApproveError("the record could not be written (%s)" % type(exc).__name__)
    return final


def invoking_uid() -> int:
    """Return the user who ran sudo, or the current user when sudo is not in use."""
    raw = os.environ.get("SUDO_UID", "")
    return int(raw) if raw.isdigit() else os.getuid()


def grant(key: str, stage: str, base: str, trusted_uid: int, chain_start: str,
          interactive: bool, read_line: Callable[[str], str], now: datetime) -> None:
    """Run every step from the pinned config to the written record."""
    tickets_root = read_config(base, trusted_uid, chain_start)
    approvals_dir = os.path.join(base, APPROVALS_SUBDIR)
    problem = chain_problem(approvals_dir, trusted_uid, chain_start)
    if problem:
        raise ApproveError(problem)
    folder = find_ticket_folder(key, tickets_root)
    data, size, changed = read_artifact(folder, key, stage)
    digest = sha256(data).hexdigest()
    path = os.path.join(folder, "%s-%s.md" % (key, stage))
    confirm(key, stage, path, data, digest, size, changed, interactive, read_line)
    write_record(approvals_dir, build_record(key, stage, digest, invoking_uid(), now))


def main(argv: List[str], base: Optional[str] = None, trusted_uid: int = TRUSTED_UID,
         interactive: Optional[bool] = None, read_line: Callable[[str], str] = input,
         now: Optional[datetime] = None, chain_start: str = "/") -> int:
    """Command line entry. Returns 0 when a record was written, 1 otherwise."""
    try:
        if os.geteuid() != trusted_uid:
            raise ApproveError("run this with sudo")
        if base is None:
            if sys.platform not in STORE_BASES:
                raise ApproveError("approvals are not supported on this system")
            base = STORE_BASES[sys.platform]
        if interactive is None:
            interactive = sys.stdin.isatty() and sys.stdout.isatty()
        key, stage = parse_args(argv)
        grant(key, stage, base, trusted_uid, chain_start, interactive, read_line, now or datetime.now())
    except ApproveError as exc:
        sys.stderr.write("Approval not granted: %s.\n" % exc)
        return 1
    except Exception as exc:
        sys.stderr.write("Approval not granted: unexpected error (%s).\n" % type(exc).__name__)
        return 1
    sys.stdout.write("Approved %s %s.\n" % (key, stage))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
