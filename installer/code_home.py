#!/usr/bin/env python3
"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: the fixed code home. Copies Tollgate into <base>/tollgate-dotfiles in two steps (stage, then swap),
       keeps the previous copy for rollback, and rolls back to it. Standard library only.
Ticket: TG-5
ChangeLog:
  - TG-5: created.

Folders:
  dest     the fixed code folder, for example ~/Developer/<login>/tollgate-dotfiles
  dest.new the staged copy, made beside dest so the final rename stays on one disk
  backups  <state>/backups; the previous copy lives in backups/code/previous

New-layout code is recognized by the file installer/code_home.py inside it. Older code lacks it.

Usage:
  code_home.py stage --src DIR --dest DIR
  code_home.py swap --dest DIR --backups DIR
  code_home.py rollback --dest DIR --backups DIR

Each command prints one line and returns 0 on success, 1 on failure. rollback returns 3 when there is no
backup made by the new layout; nothing is changed then.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import time
from pathlib import Path
from typing import Callable, Iterator

NEW_SUFFIX = ".new"
MARKER_FILE = Path("installer") / "code_home.py"
GIT_FOLDER = ".git"
TOP_LEVEL_SKIP = frozenset({GIT_FOLDER, "memory"})
ANY_DEPTH_SKIP = frozenset({"__pycache__", ".DS_Store"})
STAMP_FORMAT = "%Y%m%d%H%M%S"
CODE_BACKUP_FOLDER = "code"
PREVIOUS_NAME = "previous"
EXIT_OK = 0
EXIT_FAILED = 1
EXIT_NO_BACKUP = 3
NO_BACKUP_MESSAGE = "no backup from the new layout; nothing changed"

IgnoreFunction = Callable[[str, list[str]], set[str]]


def _fail(message: str) -> int:
    print(message, file=sys.stderr)
    return EXIT_FAILED


def _new_path(dest: Path) -> Path:
    return dest.with_name(dest.name + NEW_SUFFIX)


def _is_new_layout(folder: Path) -> bool:
    return (folder / MARKER_FILE).is_file()


def _make_ignore(src: Path) -> IgnoreFunction:
    """Return the copy filter: the top level drops .git and memory; every level drops caches."""

    def ignore(folder: str, names: list[str]) -> set[str]:
        skipped = {name for name in names if name in ANY_DEPTH_SKIP}
        if Path(folder) == src:
            skipped |= {name for name in names if name in TOP_LEVEL_SKIP}
        return skipped

    return ignore


def _expected_entries(src: Path, ignore: IgnoreFunction) -> Iterator[Path]:
    """Yield the path, relative to src, of every file and link the copy must hold."""
    for folder, folders, files in os.walk(src):
        skipped = ignore(folder, folders + files)
        folders[:] = [name for name in folders if name not in skipped]
        relative = Path(folder).relative_to(src)
        for name in files:
            if name not in skipped:
                yield relative / name
        for name in folders:
            if (Path(folder) / name).is_symlink():
                yield relative / name


def _missing_or_different(src: Path, new: Path, ignore: IgnoreFunction) -> list[Path]:
    problems: list[Path] = []
    for relative in _expected_entries(src, ignore):
        try:
            same = os.lstat(src / relative).st_size == os.lstat(new / relative).st_size
        except OSError:
            same = False
        if not same:
            problems.append(relative)
    return problems


def _remove_tree(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.exists():
        shutil.rmtree(path)


def stage(src: Path, dest: Path) -> int:
    """Copy src to dest.new and verify every file by size. On failure dest.new is deleted."""
    new = _new_path(dest)
    ignore = _make_ignore(src)
    try:
        _remove_tree(new)
        shutil.copytree(src, new, symlinks=True, ignore=ignore)
        problems = _missing_or_different(src, new, ignore)
    except OSError as error:
        _remove_tree_quietly(new)
        return _fail("could not stage the copy: %s" % (error.strerror or error))
    if problems:
        _remove_tree_quietly(new)
        return _fail("staged copy is incomplete (%d files); nothing changed" % len(problems))
    print("staged %s" % new)
    return EXIT_OK


def _remove_tree_quietly(path: Path) -> None:
    try:
        _remove_tree(path)
    except OSError:
        pass


def _move_old_aside(dest: Path, backups: Path, stamp: str) -> Path | None:
    """Rename dest into backups. Returns where it went, or None when dest is missing."""
    if not os.path.lexists(dest):
        return None
    if not _is_new_layout(dest):
        target = backups / ("legacy-code-%s" % stamp)
        dest.rename(target)
        return target
    code_backups = backups / CODE_BACKUP_FOLDER
    code_backups.mkdir(parents=True, exist_ok=True)
    target = code_backups / PREVIOUS_NAME
    # The old previous is set aside first and deleted only after dest has moved, so a failed
    # rename never leaves the install without a rollback copy.
    aside = code_backups / (PREVIOUS_NAME + ".old")
    _remove_tree(aside)
    if os.path.lexists(target):
        target.rename(aside)
    try:
        dest.rename(target)
    except OSError:
        if os.path.lexists(aside):
            aside.rename(target)
        raise
    _remove_tree_quietly(aside)
    return target


def swap(dest: Path, backups: Path) -> int:
    """Move the old code into backups and put dest.new in its place. Renames the old one back on failure."""
    new = _new_path(dest)
    if not new.is_dir():
        return _fail("nothing staged at %s" % new)
    stamp = time.strftime(STAMP_FORMAT)
    moved: Path | None = None
    try:
        backups.mkdir(parents=True, exist_ok=True)
        moved = _move_old_aside(dest, backups, stamp)
        new.rename(dest)
    except OSError as error:
        if moved is not None:
            try:
                moved.rename(dest)
            except OSError:
                return _fail("swap failed and the old copy is in %s: %s" % (moved, error.strerror))
        return _fail("swap failed, the old copy is back in place: %s" % error.strerror)
    print("swapped: the new copy is in %s" % dest)
    return EXIT_OK


def rollback(dest: Path, backups: Path) -> int:
    """Swap dest with backups/code/previous, so a second rollback goes forward again."""
    previous = backups / CODE_BACKUP_FOLDER / PREVIOUS_NAME
    if os.path.islink(dest) or os.path.lexists(dest / GIT_FOLDER):
        return _fail("%s is a link or a git clone; rollback changes nothing there" % dest)
    if not _is_new_layout(previous):
        print(NO_BACKUP_MESSAGE, file=sys.stderr)
        return EXIT_NO_BACKUP
    rolled = backups / CODE_BACKUP_FOLDER / ("rolled-back-%s" % time.strftime(STAMP_FORMAT))
    try:
        if not os.path.lexists(dest):
            previous.rename(dest)
        else:
            dest.rename(rolled)
            _finish_rollback(dest, previous, rolled)
    except OSError as error:
        return _fail("rollback failed: %s" % error.strerror)
    print("rolled back: %s holds the previous copy" % dest)
    return EXIT_OK


def _finish_rollback(dest: Path, previous: Path, rolled: Path) -> None:
    try:
        previous.rename(dest)
    except OSError:
        rolled.rename(dest)
        raise
    rolled.rename(previous)


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Fixed code home for Tollgate.")
    commands = parser.add_subparsers(dest="command", required=True)
    stage_parser = commands.add_parser("stage")
    stage_parser.add_argument("--src", required=True, type=Path)
    stage_parser.add_argument("--dest", required=True, type=Path)
    for name in ("swap", "rollback"):
        sub = commands.add_parser(name)
        sub.add_argument("--dest", required=True, type=Path)
        sub.add_argument("--backups", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    if args.command == "stage":
        return stage(args.src, args.dest)
    if args.command == "swap":
        return swap(args.dest, args.backups)
    return rollback(args.dest, args.backups)


if __name__ == "__main__":
    sys.exit(main())
