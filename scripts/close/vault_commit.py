#!/usr/bin/env python3
# Module:      vault_commit.py
# Description: Commits the files a close wrote to the vault by explicit path, and pushes by a stored rule.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Runs git only inside the vault from core.paths. The only committer of the close.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-07)
#   QA round 2: swept status compared by the vault relative name (R2-3); a hit in an own file prints
#   `blocked`; the other dirty list is `other dirty:`; a session close accepts only KEY-session- names
#   in another ticket's folder (R2-7, R2-8)
"""Usage:
    vault_commit.py --key KEY|session [--sweep] PATH...

There is no message, repo, -C, -a or any other option: the script builds the message, uses the vault
from core.paths, and prefix abbreviations are refused. PATH is a vault relative or absolute path of one
file. It must sit inside the allowed roots (the ticket folder of KEY, the session log and its archive,
the trajectories, conversations and knowledge folders), contain no `..`, cross no symlink and be a file
or a tracked file that was deleted. --sweep adds other sessions' finished trajectory files.
Vault git mode none: no git process runs. local: one commit. remote: one commit and, when the stored
push rule is auto and commits are ahead, one push. Otherwise the push command is printed.
The commit subject is `INITIALS | KEY | Close, N files` (technical rule 25; INITIALS from the
TOLLGATE_INITIALS variable, left out when unset or not letters and digits).
A refused path does not stop the others: it prints `refused PATH reason=LABEL` (path and label, never file text),
the rest commit, and the exit code is 1. A scan hit in another session's swept trajectory file drops only that
file (`unswept PATH reason=scan`); a hit in a file named on the command line stops the whole commit.
A hit in a file named on the command line prints `blocked PATH reason=scan` and the hit lines, and commits nothing.
With `--key session` a file named KEY-session-... may sit in the folder of ticket KEY, and only there.
Exit codes: 0 done or nothing to commit, 1 refused or failed (a label line), 2 bad arguments or not set up.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path
from typing import Callable, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import close_rules  # noqa: E402
import close_scan  # noqa: E402
import trajectory_sweep  # noqa: E402
from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, NOT_SET_UP, emit  # noqa: E402
from core import paths as core_paths  # noqa: E402
from close_outcome import SPECS_DIR_NAME  # noqa: E402
from session_log import LOG_NAME  # noqa: E402

KEY_PATTERN = re.compile(r"^[A-Za-z]+-[0-9]+$")
INITIALS_PATTERN = re.compile(r"^[A-Za-z0-9]{1,6}$")
SESSION_WORD = "session"
ARCHIVE_NAME = "archive"
HIT_NAME = re.compile(r"^(.*):[0-9]+ ")
NAME_KEY = re.compile(r"^([A-Za-z]+-[0-9]+)-session-")
R_OUTSIDE, R_SYMLINK, R_DIRECTORY = "outside", "symlink", "directory"
R_BAD_CHARS, R_PARENT, R_VANISHED = "bad_chars", "parent_ref", "vanished"
R_SCAN, R_UNREADABLE = "scan", "unreadable"
NO_PATH = "<invalid path>"
OUTSIDE_VAULT = "<outside vault>"
GIT_TIMEOUT_SECONDS = 60
LOCK_RETRY_SECONDS = 1
MAX_NAMES_SHOWN = 20
GLOB_AND_CONTROL = ("\0", "\n", "*", "?", "[")


class Plan(NamedTuple):
    vault: Path
    files: tuple[str, ...]       # vault relative names that are dirty and will be committed
    deleted: frozenset[str]      # the subset that no longer exists on disk
    key: str
    swept: frozenset[str] = frozenset()      # files taken from other sessions, which a scan hit may drop
    refused: tuple[tuple[str, str, bool], ...] = ()   # (shown path, reason, named on the command line)
    ignored: tuple[str, ...] = ()            # written files that .gitignore hides


class CommitResult(NamedTuple):
    ok: bool
    count: int
    note: str


class Refused(Exception):
    """A refusal. The message is the one label line to print."""


def clean_env() -> dict[str, str]:
    """A copy of the environment with every GIT_ variable removed."""
    return {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def _git(vault: Path, *args: str, literal: bool = True) -> subprocess.CompletedProcess:
    """Run git inside the vault with literal pathspecs (check-ignore refuses that flag; its names hold no
    glob character). One retry after an index.lock clash."""
    command = ["git", "-C", str(vault), *(["--literal-pathspecs"] if literal else []), *args]
    for attempt in (0, 1):
        done = subprocess.run(command, capture_output=True, text=True, env=clean_env(), timeout=GIT_TIMEOUT_SECONDS)
        if done.returncode == 0 or "index.lock" not in done.stderr:
            return done
        if attempt == 0:
            time.sleep(LOCK_RETRY_SECONDS)
    raise Refused("vault busy")


def key_roots(key: str) -> list[Path]:
    """The ticket folder and the specs tree of one ticket key (the places a close writes for it)."""
    if not KEY_PATTERN.fullmatch(key):
        return []
    roots = [core_paths.get_path("knowledge") / SPECS_DIR_NAME / key]
    folder = core_paths.ticket_folder(key)
    return roots + ([folder] if folder is not None else [])


def allowed_roots(key: str, vault: Path) -> list[Path]:
    """Folders and files a close may commit, as paths under the vault."""
    roots = [core_paths.get_path(name) for name in ("trajectories", "conversations")]
    landing = core_paths.get_path("landing")
    roots += [landing / LOG_NAME, landing / ARCHIVE_NAME]
    knowledge = core_paths.get_path("knowledge")
    for layout_key, names in core_paths.LAYOUT_SUBDIRS:
        if layout_key == "knowledge":
            roots += [knowledge / name for name in names]
    return roots + key_roots(key)


def display(raw: str, vault: Path) -> str:
    """The vault relative text to print for a refused path. Never file text."""
    if not raw or any(ord(ch) < 32 or ord(ch) == 127 for ch in raw):
        return NO_PATH
    candidate = Path(raw)
    try:
        return (candidate if candidate.is_absolute() else vault / candidate).relative_to(vault).as_posix()
    except ValueError:
        return OUTSIDE_VAULT


def check_path(raw: str, vault: Path, roots: list[Path]) -> Path:
    """The lexical absolute path of an allowed file, or raise Refused."""
    if not raw or any(ch in raw for ch in GLOB_AND_CONTROL):
        raise Refused(R_BAD_CHARS)
    if ".." in Path(raw).parts:
        raise Refused(R_PARENT)
    candidate = Path(raw)
    full = candidate if candidate.is_absolute() else vault / candidate
    try:
        relative = full.relative_to(vault)
    except ValueError:
        raise Refused(R_OUTSIDE) from None
    walk = vault
    for part in relative.parts:
        walk = walk / part
        if walk.is_symlink():
            raise Refused(R_SYMLINK)
    if not any(full == root or root in full.parents for root in roots):
        raise Refused(R_OUTSIDE)
    if full.is_dir():
        raise Refused(R_DIRECTORY)
    return full


def _status(vault: Path, names: list[str]) -> dict[str, str]:
    """Map vault relative name -> two letter git status, for the named paths that are dirty."""
    done = _git(vault, "status", "--porcelain", "-z", "-uall", "--", *names)
    if done.returncode != 0:
        raise Refused("git status failed")
    found: dict[str, str] = {}
    tokens = done.stdout.split("\0")
    skip = False
    for token in tokens:
        if skip:
            skip = False
            continue
        if len(token) > 3:
            found[token[3:]] = token[:2]
            skip = token[0] in "RC"
    return found


def _ignored(vault: Path, names: list[str]) -> tuple[str, ...]:
    """The names a .gitignore rule hides (git check-ignore exits 0 for them)."""
    return tuple(n for n in names if _git(vault, "check-ignore", "-q", "--", n, literal=False).returncode == 0)


def plan(paths: list[str], vault: Path, roots: list[Path], key: str = SESSION_WORD,
         swept: tuple[str, ...] = (), extra: Callable[[str], list[Path]] | None = None) -> Plan:
    """Validate every path and keep the dirty ones. A bad path is recorded, never raised."""
    refused: list[tuple[str, str, bool]] = []
    names: list[str] = []
    swept_names: set[str] = set()
    own_form = {display(p, vault) for p in paths}
    swept_form = {display(p, vault) for p in swept}
    for raw in dict.fromkeys(list(paths) + [p for p in swept if display(p, vault) not in own_form]):
        from_sweep = display(raw, vault) in swept_form and display(raw, vault) not in own_form
        try:
            full = check_path(raw, vault, roots + (extra(raw) if extra else []))
        except Refused as exc:
            refused.append((display(raw, vault), str(exc), not from_sweep))
            continue
        name = full.relative_to(vault).as_posix()
        names.append(name)
        if from_sweep:
            swept_names.add(name)
    names = list(dict.fromkeys(names))
    dirty = _status(vault, names) if names else {}
    gone = [n for n in names if n in dirty and not (vault / n).exists()]
    for name in (n for n in gone if "D" not in dirty[n]):
        refused.append((name, R_VANISHED, name not in swept_names))
    files = tuple(n for n in names if n in dirty and not (n in gone and "D" not in dirty[n]))
    deleted = frozenset(n for n in files if n in gone)
    hidden = _ignored(vault, [n for n in names if n not in dirty and (vault / n).exists()])
    return Plan(vault, files, deleted, key, frozenset(swept_names), tuple(refused), hidden)


def scan_plan(item: Plan) -> tuple[list[str], list[str]]:
    """(scan lines for the files named on the command line, swept file names to drop).
    A swept file with a hit or that cannot be read is dropped; any other such file raises Refused."""
    lines: list[str] = []
    dropped: list[str] = []
    for name in item.files:
        if name in item.deleted:
            continue
        try:
            found = close_scan.scan_file(item.vault / name)
        except Exception as exc:
            if name in item.swept:
                dropped.append(name)
                continue
            label = "unreadable" if isinstance(exc, (OSError, UnicodeDecodeError)) else "scan unavailable"
            raise Refused("%s %s" % (name, label)) from None
        if found and name in item.swept:
            dropped.append(name)
        else:
            lines += ["%s:%d %s" % (name, f.line, f.label) for f in found]
    return lines, dropped


def subject(key: str, count: int) -> str:
    initials = os.environ.get("TOLLGATE_INITIALS", "")
    head = [initials] if INITIALS_PATTERN.fullmatch(initials) else []
    return " | ".join(head + [key, "Close, %d files" % count])


def _head_names(vault: Path) -> set[str]:
    done = _git(vault, "show", "--name-only", "--no-renames", "--format=", "-z", "HEAD")
    return {name for name in done.stdout.split("\0") if name}


def stage_and_commit(item: Plan) -> CommitResult:
    """Stage each path, commit only those paths, then compare HEAD with the set."""
    for name in item.files:
        verb = ("add", "-u") if name in item.deleted else ("add",)
        done = _git(item.vault, *verb, "--", name)
        if done.returncode != 0:
            return CommitResult(False, 0, "git add failed")
    staged = _git(item.vault, "diff", "--cached", "--name-only", "-z").stdout.split("\0")
    outside = [n for n in staged if n and n not in item.files]
    done = _git(item.vault, "commit", "--only", "-m", subject(item.key, len(item.files)), "--", *item.files)
    if done.returncode != 0:
        return CommitResult(False, 0, "git commit failed")
    if not _head_names(item.vault) <= set(item.files):
        return CommitResult(False, len(item.files), "commit holds unexpected files")
    return CommitResult(True, len(item.files), "left staged: %d" % len(outside) if outside else "")


def _ahead(vault: Path) -> int:
    done = _git(vault, "rev-list", "--count", "@{u}..HEAD")
    return int(done.stdout.strip()) if done.returncode == 0 and done.stdout.strip().isdigit() else 0


def push_if_rule(mode: str, rule: str, vault: Path | None = None) -> str:
    """One push when mode is remote, the rule is auto and commits are ahead. Returns the line to print."""
    if mode != "remote" or vault is None or _ahead(vault) == 0:
        return ""
    command = "git -C %s push" % vault
    if rule != "auto":
        return "push: %s\nstore a rule: tg-close-tool close_rules set-vault push auto" % command
    done = _git(vault, "push")
    if done.returncode != 0:
        return "push failed, run the printed command\npush: %s" % command
    return "pushed 1"


def _other_dirty(vault: Path, committed: tuple[str, ...]) -> list[str]:
    done = _git(vault, "status", "--porcelain", "-z", "-uall")
    names = [t[3:] for t in done.stdout.split("\0") if len(t) > 3]
    return [n for n in names if n not in committed]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vault_commit.py", allow_abbrev=False, add_help=False)
    parser.add_argument("--key", required=True)
    parser.add_argument("--sweep", action="store_true")
    parser.add_argument("paths", nargs="*")
    return parser


def _collect(args: argparse.Namespace, vault: Path) -> tuple[list[str], tuple[str, ...]]:
    """(the paths named on the command line, other sessions' swept trajectory files)."""
    swept: list[str] = []
    if args.sweep and core_paths.vault_git_mode() != "none":
        folder = core_paths.get_path("trajectories")
        if folder.is_dir():
            session = os.environ.get(trajectory_sweep.SESSION_ENV)
            swept = trajectory_sweep.finished(folder, vault, trajectory_sweep.FINISHED_AFTER_SECONDS, session)
    return list(args.paths), tuple(swept)


def _same_repo(vault: Path) -> bool:
    done = _git(vault, "rev-parse", "--show-toplevel")
    return done.returncode == 0 and Path(done.stdout.strip()).resolve() == vault.resolve()


def _push_rule(mode: str) -> str:
    """The stored push rule, read only in remote mode. A corrupt rules file counts as no rule."""
    if mode != "remote":
        return ""
    try:
        return close_rules.get_vault("push")
    except close_rules.RuleError:
        emit("corrupt rules file")
        return ""


def _report(item: Plan) -> bool:
    """Print the refused and ignored lines. True when a path named on the command line was refused."""
    for shown, reason, own in item.refused:
        emit("refused %s reason=%s" % (shown, reason))
    for name in item.ignored:
        emit("ignored by git: %s" % name)
    return any(own for _, _, own in item.refused)


def _finish(item: Plan, mode: str) -> int:
    failed = _report(item)
    hits, dropped = scan_plan(item)
    if hits:
        for name in dict.fromkeys(HIT_NAME.match(line).group(1) for line in hits):
            emit("blocked %s reason=%s" % (name, R_SCAN))
        for line in hits:
            emit(line)
        return EXIT_FAIL
    for name in dropped:
        emit("unswept %s reason=%s" % (name, R_SCAN))
    item = item._replace(files=tuple(n for n in item.files if n not in dropped),
                         deleted=item.deleted - frozenset(dropped))
    result = stage_and_commit(item) if item.files else CommitResult(True, 0, "")
    if not result.ok:
        emit(result.note)
        return EXIT_FAIL
    if item.files:
        emit("committed %d files" % result.count)
    elif not item.ignored:
        emit("nothing to commit")
    if result.note:
        emit(result.note)
    line = push_if_rule(mode, _push_rule(mode), item.vault)
    if line:
        emit(line)
    other = _other_dirty(item.vault, item.files)
    emit("committed %d files, other dirty paths: %d" % (result.count, len(other)))
    if other:
        emit("other dirty: " + ", ".join(other[:MAX_NAMES_SHOWN]))
    return EXIT_FAIL if failed else EXIT_OK


def _real_roots(roots: list[Path], raw_vault: Path, vault: Path) -> list[Path]:
    return [vault / r.relative_to(raw_vault) if raw_vault in r.parents or r == raw_vault else r for r in roots]


def _none_mode(paths: list[str], vault: Path, roots: list[Path], extra: Callable[[str], list[Path]]) -> int:
    failed = False
    for raw in paths:
        try:
            emit("written: %s" % check_path(raw, vault, roots + extra(raw)).relative_to(vault).as_posix())
        except Refused as exc:
            emit("refused %s reason=%s" % (display(raw, vault), exc))
            failed = True
    return EXIT_FAIL if failed else EXIT_OK


def _run(args: argparse.Namespace) -> int:
    if args.key != SESSION_WORD and not KEY_PATTERN.fullmatch(args.key):
        emit("bad key")
        return EXIT_USAGE
    raw_vault = core_paths.get_path("vault")
    vault = Path(os.path.realpath(raw_vault))
    mode = core_paths.vault_git_mode()
    roots = _real_roots(allowed_roots(args.key, raw_vault), raw_vault, vault)

    def extra(raw: str) -> list[Path]:
        """In a session close, a file named KEY-... may sit in that ticket's folder."""
        found = NAME_KEY.match(Path(raw).name) if args.key == SESSION_WORD else None
        return _real_roots(key_roots(found.group(1)), raw_vault, vault) if found else []

    if mode == "none":
        return _none_mode(args.paths, vault, roots, extra)
    if not _same_repo(vault):
        raise Refused("vault is not its own repo")
    own, swept = _collect(args, vault)
    return _finish(plan(own, vault, roots, args.key, swept, extra), mode)


def main(argv: list[str]) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit:
        return EXIT_USAGE
    try:
        return _run(args)
    except core_paths.NotSetUp:
        emit(NOT_SET_UP)
        return EXIT_USAGE
    except Refused as exc:
        emit(str(exc))
        return EXIT_FAIL
    except (OSError, subprocess.SubprocessError):
        emit("git failed")
        return EXIT_FAIL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
