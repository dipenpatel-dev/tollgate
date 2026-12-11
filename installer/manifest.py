#!/usr/bin/env python3
"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: the owned-entries manifest. Records what Tollgate installed into ~/.claude so an
       update can remove what upstream dropped and --uninstall can remove only Tollgate's own files.
Ticket: TG-6
ChangeLog:
  - TG-6: the record is trusted only while COMMANDS_MARKER is in commands (an older installer rewrites
    commands and drops it). stage-hashes saves a fingerprint before a skill is written, with the one other
    text the file may hold (command_hashes_before), so a stopped run leaves every skill matching the record.
    A link is never moved by sync-commands or uninstall-commands. A bad record write no longer relies on
    `or hashes` (it had no effect).
  - TG-6: command_hashes records the SHA-256 of each command file Tollgate wrote (get-hashes, set-hashes),
    so a rerun can keep a skill the person changed since. Stale and uninstalled names lose their entry.
  - Option parsing uses parse_intermixed_args: on python 3.9 the command names after the options were
    rejected as unrecognized arguments, which stopped the installer.
  - Created.

Manifest file: ~/.claude/tollgate/manifest.json, a JSON object with these keys:
  version      the Tollgate version that wrote it
  commands     file names (not paths) of the command files Tollgate installed into ~/.claude/commands
  hooks        identities of the hook entries Tollgate added to settings.json (written by merge_settings.py)
  permissions  {allow|ask|deny|additionalDirectories: [rules Tollgate added]} (written by merge_settings.py)
  env          settings.json env names Tollgate set (written by merge_settings.py)
  cron         names of scheduled jobs Tollgate created
  command_hashes  {command file name: SHA-256 of the file as Tollgate last wrote it}
  command_hashes_before  {command file name: the one other SHA-256 the file may hold during an update}
  The entry ".tollgate-fingerprints" in commands marks command_hashes as trustworthy. It fails safe_name,
  so no code moves it as a file. An older installer rewrites commands and drops it, which voids the record.

A rename is a remove plus an add: the old file name is in the manifest, the new list no longer holds it,
so the old file is moved to a backup folder and the new one is installed. Nothing else is ever removed.

Usage:
  manifest.py sync-commands --manifest FILE --commands-dir DIR --backup-dir DIR [--version V] NAME...
  manifest.py uninstall-commands --manifest FILE --commands-dir DIR --backup-dir DIR
  manifest.py set-list --manifest FILE --key KEY [VALUE...]
  manifest.py get-list --manifest FILE --key KEY
  manifest.py get-hashes --manifest FILE              prints NAME<TAB>SHA per recorded fingerprint (both keys);
                                                      prints nothing unless the mark is present
  manifest.py stage-hashes --manifest FILE NAME=NEW[,BEFORE]...
                                                      save before a write; bad pair exit 2, no mark exit 3
  manifest.py set-hashes --manifest FILE NAME=SHA...  merges by name, clears before, adds the mark; an untrusted
                                                      record is discarded first; one bad pair writes nothing (exit 2)

Format rule: a change of record format must use a new key and a new mark name. Older code ignores keys it
does not know and erases marks.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from typing import Optional

KEEP_REMOVED_BACKUPS = 3
HASH_KEY = "command_hashes"
BEFORE_KEY = "command_hashes_before"
COMMANDS_MARKER = ".tollgate-fingerprints"
MAX_PAIR_VALUES = 2
SHA256_HEX_LEN = 64
_SHA256_RE = re.compile(r"[0-9a-f]{%d}" % SHA256_HEX_LEN)


def load(path: str) -> dict:
    try:
        with open(path) as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path: str, data: dict) -> bool:
    """Write only when the content changes. Returns True when the file was written."""
    text = json.dumps(data, indent=2, sort_keys=True) + "\n"
    try:
        with open(path) as fh:
            if fh.read() == text:
                return False
    except OSError:
        pass
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return True


def safe_name(name: str) -> bool:
    """A command file name: no folder part, ends in .md, not hidden."""
    return bool(name) and name == os.path.basename(name) and name.endswith(".md") and not name.startswith(".")


def safe_sha(value: object) -> bool:
    """A SHA-256 as hashlib prints it: 64 lowercase hex characters."""
    return isinstance(value, str) and _SHA256_RE.fullmatch(value) is not None


def trusted(data: dict) -> bool:
    """True when the mark is in the commands list: the record was written by code that keeps fingerprints."""
    commands = data.get("commands")
    return isinstance(commands, list) and COMMANDS_MARKER in commands


def _entries(data: dict, key: str) -> dict[str, str]:
    """The valid name: sha pairs under key. A value that is not a dict gives {}."""
    found = data.get(key)
    if not isinstance(found, dict):
        return {}
    return {n: h for n, h in found.items() if isinstance(n, str) and safe_name(n) and safe_sha(h)}


def get_hashes(manifest: str) -> int:
    """Print NAME<TAB>SHA for each valid entry, newest first then before. Prints nothing unless trusted."""
    data = load(manifest)
    if trusted(data):
        for key in (HASH_KEY, BEFORE_KEY):
            for name, sha in sorted(_entries(data, key).items()):
                print(f"{name}\t{sha}")
    return 0


def _parse_pairs(pairs: list[str], allow_before: bool) -> Optional[dict[str, list[str]]]:
    """NAME=SHA (or NAME=NEW,BEFORE when allowed) to name: [shas]. None after one stderr line on a bad pair."""
    parsed: dict[str, list[str]] = {}
    for pair in pairs:
        name, sep, rest = pair.partition("=")
        shas = rest.split(",") if sep else []
        limit = MAX_PAIR_VALUES if allow_before else 1
        if not sep or not safe_name(name) or len(shas) > limit or not all(safe_sha(h) for h in shas):
            print(f"manifest.py: bad fingerprint pair: {name}", file=sys.stderr)
            return None
        parsed[name] = shas
    return parsed


def stage_hashes(manifest: str, pairs: list[str]) -> int:
    """Save NAME=NEW[,BEFORE] before a skill is written. Bad pair: 2. Untrusted record: 3. Else 0."""
    parsed = _parse_pairs(pairs, True)
    if parsed is None:
        return 2
    data = load(manifest)
    if not trusted(data):
        return 3
    hashes = _entries(data, HASH_KEY)
    before = _entries(data, BEFORE_KEY)
    for name, shas in parsed.items():
        hashes[name] = shas[0]
        if len(shas) > 1:
            before[name] = shas[1]
        else:
            before.pop(name, None)
    data[HASH_KEY] = hashes
    data[BEFORE_KEY] = before
    save(manifest, data)
    return 0


def set_hashes(manifest: str, pairs: list[str]) -> int:
    """Set NAME=SHA, clear each before entry, add the mark. An untrusted record is discarded first."""
    parsed = _parse_pairs(pairs, False)
    if parsed is None:
        return 2
    data = load(manifest)
    keep = trusted(data)
    hashes = _entries(data, HASH_KEY) if keep else {}
    before = _entries(data, BEFORE_KEY) if keep else {}
    for name, shas in parsed.items():
        hashes[name] = shas[0]
        before.pop(name, None)
    commands = data.get("commands")
    items = [n for n in commands if isinstance(n, str)] if isinstance(commands, list) else []
    data["commands"] = sorted(set(items) | {COMMANDS_MARKER})
    data[HASH_KEY] = hashes
    data[BEFORE_KEY] = before
    save(manifest, data)
    return 0


def prune_siblings(path: str, keep: int = KEEP_REMOVED_BACKUPS) -> None:
    """Keep only the newest `keep` folders beside `path` (and path itself counts)."""
    parent = os.path.dirname(os.path.abspath(path))
    if not os.path.isdir(parent):
        return
    dirs = sorted(d for d in os.listdir(parent) if os.path.isdir(os.path.join(parent, d)))
    for old in dirs[:-keep] if len(dirs) > keep else []:
        shutil.rmtree(os.path.join(parent, old), ignore_errors=True)


def remove_files(names: list[str], commands_dir: str, backup_dir: str) -> list[str]:
    """Move each named command file into backup_dir. A link is left in place. Returns the names moved."""
    moved = []
    for name in names:
        if not safe_name(name):
            continue
        src = os.path.join(commands_dir, name)
        if os.path.islink(src):
            print(f"  Left in place, it is a link to your own file: {name}")
            continue
        if not os.path.isfile(src):
            continue
        os.makedirs(backup_dir, exist_ok=True)
        shutil.move(src, os.path.join(backup_dir, name))
        moved.append(name)
    if moved:
        prune_siblings(backup_dir)
    return moved


def sync_commands(manifest: str, commands_dir: str, backup_dir: str, names: list[str], version: str) -> int:
    data = load(manifest)
    old = [n for n in data.get("commands", []) if isinstance(n, str)]
    keep = COMMANDS_MARKER in old
    new = sorted(set(names) | ({COMMANDS_MARKER} if keep else set()))
    stale = [n for n in old if n not in new]
    for name in remove_files(stale, commands_dir, backup_dir):
        print(f"  Removed command dropped upstream: {name} (copy in {backup_dir})")
    data["commands"] = new
    if HASH_KEY in data or BEFORE_KEY in data:
        for key in (HASH_KEY, BEFORE_KEY):
            entries = _entries(data, key)
            for name in stale:
                entries.pop(name, None)
            data[key] = entries
    if version:
        data["version"] = version
    save(manifest, data)
    return 0


def uninstall_commands(manifest: str, commands_dir: str, backup_dir: str) -> int:
    data = load(manifest)
    for name in remove_files([n for n in data.get("commands", []) if isinstance(n, str)], commands_dir, backup_dir):
        print(f"  Removed command: {name} (copy in {backup_dir})")
    data["commands"] = []
    data[HASH_KEY] = {}
    data[BEFORE_KEY] = {}
    save(manifest, data)
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(prog="manifest.py")
    ap.add_argument("action", choices=["sync-commands", "uninstall-commands", "set-list", "get-list",
                                       "get-hashes", "stage-hashes", "set-hashes"])
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--commands-dir")
    ap.add_argument("--backup-dir")
    ap.add_argument("--version", default="")
    ap.add_argument("--key")
    ap.add_argument("values", nargs="*")
    args = ap.parse_intermixed_args(argv[1:])   # python 3.9 parse_args drops names that follow options
    if args.action == "sync-commands":
        return sync_commands(args.manifest, args.commands_dir, args.backup_dir, args.values, args.version)
    if args.action == "uninstall-commands":
        return uninstall_commands(args.manifest, args.commands_dir, args.backup_dir)
    if args.action == "get-hashes":
        return get_hashes(args.manifest)
    if args.action == "stage-hashes":
        return stage_hashes(args.manifest, args.values)
    if args.action == "set-hashes":
        return set_hashes(args.manifest, args.values)
    data = load(args.manifest)
    if args.action == "get-list":
        print("\n".join(str(v) for v in data.get(args.key, [])))
        return 0
    data[args.key] = sorted(set(args.values))
    save(args.manifest, data)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
