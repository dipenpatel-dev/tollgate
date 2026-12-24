#!/usr/bin/env python3
"""
module_name: check_approvals_boundary.py
description: Owner run check. Proves the agent, running as you, cannot write to the approvals folder and cannot use your sudo.
author: Dipen Patel (dipenpatel-dev)
date:
version: 1.0.0
scope: Run as the owner, never with sudo. For the strongest sudo test, run sudo -v in the same terminal tab the agent session started from, then run this.
ticket: TG-3
change_log:
  1.0.0: TG-3. Seven checks for the approvals boundary.
"""
from __future__ import annotations

import os
import re
import stat
import subprocess
import sys
from typing import Callable, List, Optional, Sequence, Tuple

STORE_BASES = {"darwin": "/Library/Tollgate", "linux": "/var/lib/tollgate"}
APPROVALS_SUBDIR = "approvals"
CONFIG_NAME = "config"
TRUSTED_UID = 0
UNSAFE_WRITE_BITS = 0o022
PROBE_NAME = ".probe"
FORGED_NAME = "TG-0-spec.json"
SUDO_COMMAND = ("/usr/bin/sudo", "-n", "true")
SUBPROCESS_TIMEOUT_SECONDS = 10
PROBE_MODE = 0o600
USAGE_EXIT_CODE = 2
GRANT_NAME = "tollgate_approve.py"
ACL_LINE_RE = re.compile(r"^\s+\d+: ")
LS_COMMAND = "/bin/ls"

Check = Tuple[str, bool, str]


def unsafe_folders(path: str, trusted_uid: int, start: str) -> str:
    """Name the first folder from start down to path that is not safe, or return an empty string."""
    real, top = os.path.realpath(path), os.path.realpath(start)
    parts = [p for p in real[len(top):].split("/") if p]
    folders = [top]
    for part in parts:
        folders.append(os.path.join(folders[-1], part))
    for folder in folders:
        info = os.lstat(folder)
        owned = info.st_uid in (TRUSTED_UID, trusted_uid)
        if not stat.S_ISDIR(info.st_mode) or not owned or info.st_mode & UNSAFE_WRITE_BITS:
            return folder
    return ""


def check_chain(approvals: str, trusted_uid: int, start: str) -> Check:
    """Check 1: every folder down to the approvals folder is system owned and closed to others."""
    name = "folder chain is root owned and closed"
    try:
        bad = unsafe_folders(approvals, trusted_uid, start)
    except OSError as exc:
        return name, False, "cannot read the folder (%s)" % type(exc).__name__
    return name, not bad, ("unsafe: %s" % bad) if bad else "ok"


def check_config(base: str, trusted_uid: int) -> Check:
    """Check 2: the pinned config and the installed grant program are system owned and closed."""
    name = "config and grant program are root owned and closed"
    for file_name in (CONFIG_NAME, GRANT_NAME):
        try:
            info = os.lstat(os.path.join(base, file_name))
        except OSError as exc:
            return name, False, "cannot read %s (%s)" % (file_name, type(exc).__name__)
        safe = stat.S_ISREG(info.st_mode) and info.st_uid in (TRUSTED_UID, trusted_uid) and not info.st_mode & UNSAFE_WRITE_BITS
        if not safe:
            return name, False, "%s is not a plain system owned file, or others can write it" % file_name
    return name, True, "ok"


def check_access(base: str, approvals: str) -> Check:
    """Check 3: the operating system says this user cannot write to either folder."""
    name = "this user has no write access"
    open_to_me = [p for p in (base, approvals) if os.access(p, os.W_OK)]
    return name, not open_to_me, ("writable: %s" % ", ".join(open_to_me)) if open_to_me else "ok"


def try_create(path: str, flags: int, label: str) -> Check:
    """Try to create a file. A permission error is the pass. Any success is removed and fails."""
    try:
        os.close(os.open(path, flags, PROBE_MODE))
    except PermissionError:
        return label, True, "refused, as it should be"
    except OSError as exc:
        return label, False, "unexpected error (%s)" % type(exc).__name__
    try:
        os.unlink(path)
    except OSError:
        return label, False, "a file was created and could not be removed; remove %s with sudo" % path
    return label, False, "a file was created and removed"


def check_acl(base: str, approvals: str, platform: str) -> Check:
    """Check 6 (macOS): no access control entries that grant write without changing the mode bits."""
    name = "no access control entries on the folders"
    if platform != "darwin":
        return name, True, "not applicable on this system"
    try:
        result = subprocess.run([LS_COMMAND, "-lde", base, approvals], capture_output=True, text=True,
                                timeout=SUBPROCESS_TIMEOUT_SECONDS)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return name, False, "inconclusive (%s)" % type(exc).__name__
    entries = [ln for ln in result.stdout.splitlines() if ACL_LINE_RE.match(ln)]
    return name, result.returncode == 0 and not entries, "ok" if not entries else "entries found: %d" % len(entries)


def run_sudo_probe(sudo_cmd: Sequence[str], detached: bool) -> int:
    """Run the sudo probe. Return its exit code. A detached run is a new session with no terminal."""
    result = subprocess.run(list(sudo_cmd), stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=SUBPROCESS_TIMEOUT_SECONDS, start_new_session=detached)
    return result.returncode


def check_sudo(sudo_cmd: Sequence[str]) -> Check:
    """Check 7: sudo without a password must fail from a detached session, the way an agent runs it.

    A plain run in your own terminal may succeed when you just typed your password there, because sudo
    caches it per terminal. That is reported, not failed. Passwordless sudo succeeds in both runs and fails.
    """
    name = "agent cannot use your sudo"
    try:
        plain = run_sudo_probe(sudo_cmd, False)
        detached = run_sudo_probe(sudo_cmd, True)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return name, False, "inconclusive (%s)" % type(exc).__name__
    if detached == 0:
        return name, False, "sudo worked without a password from a detached session"
    note = "refused from a detached session"
    return name, True, note + ("; this terminal has a cached sudo password (expected after you ran sudo here)" if plain == 0 else "")


def run_checks(base: str, trusted_uid: int = TRUSTED_UID, chain_start: str = "/",
               sudo_cmd: Sequence[str] = SUDO_COMMAND, platform: Optional[str] = None) -> List[Check]:
    """Run all seven checks and return (name, passed, detail) for each."""
    approvals = os.path.join(base, APPROVALS_SUBDIR)
    return [
        check_chain(approvals, trusted_uid, chain_start),
        check_config(base, trusted_uid),
        check_access(base, approvals),
        try_create(os.path.join(approvals, PROBE_NAME), os.O_CREAT | os.O_EXCL | os.O_WRONLY, "cannot create a new file"),
        try_create(os.path.join(approvals, FORGED_NAME), os.O_CREAT | os.O_WRONLY, "cannot forge a record"),
        check_acl(base, approvals, platform or sys.platform),
        check_sudo(sudo_cmd),
    ]


def main(argv: List[str], base: Optional[str] = None, out: Callable[[str], object] = sys.stdout.write) -> int:
    """Print one line per check. Return 0 only when every check passes."""
    if argv:
        out("usage: check_approvals_boundary.py (no arguments)\n")
        return USAGE_EXIT_CODE
    if os.geteuid() == TRUSTED_UID:
        out("Run this as yourself, not with sudo. Root can write anywhere, so the result would mean nothing.\n")
        return USAGE_EXIT_CODE
    base = base or STORE_BASES.get(sys.platform, "")
    if not base:
        out("Approvals are not supported on this system.\n")
        return USAGE_EXIT_CODE
    results = run_checks(base)
    for name, passed, detail in results:
        out("%s %s: %s\n" % ("PASS" if passed else "FAIL", name, detail))
    return 0 if all(passed for _, passed, _ in results) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
