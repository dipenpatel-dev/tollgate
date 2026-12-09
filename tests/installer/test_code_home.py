#!/usr/bin/env python3
"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: unit tests for installer/code_home.py: stage (ignore rules, size check), swap (new layout, legacy,
       missing dest, rename failure) and rollback (no backup, forward and back again). No install.sh run.
Ticket: TG-5
ChangeLog:
  - TG-5: created.
"""

from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "installer"))
import code_home  # noqa: E402

MARKER = Path("installer") / "code_home.py"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def make_new_layout(folder: Path, version: str) -> None:
    write(folder / MARKER, "marker")
    write(folder / "VERSION", version)


def quiet(function, *args) -> int:
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        return function(*args)


class TempFolderCase(unittest.TestCase):
    def setUp(self) -> None:
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = Path(holder.name)
        self.dest = self.root / "base" / "tollgate-dotfiles"
        self.backups = self.root / "state" / "backups"
        self.dest.parent.mkdir(parents=True)


class StageTests(TempFolderCase):
    def make_source(self) -> Path:
        src = self.root / "download"
        make_new_layout(src, "1.0.0")
        write(src / ".git" / "HEAD", "ref")
        write(src / "memory" / "note.md", "mine")
        write(src / "scripts" / "core" / "memory" / "_enums.py", "enums")
        write(src / "scripts" / "__pycache__" / "x.pyc", "cache")
        write(src / "scripts" / ".git" / "keep", "deep git")
        write(src / ".DS_Store", "junk")
        return src

    def test_top_level_git_and_memory_are_dropped_and_deeper_ones_kept(self) -> None:
        src = self.make_source()
        self.assertEqual(quiet(code_home.stage, src, self.dest), 0)
        new = self.dest.with_name("tollgate-dotfiles.new")
        self.assertFalse((new / ".git").exists())
        self.assertFalse((new / "memory").exists())
        self.assertTrue((new / "scripts" / "core" / "memory" / "_enums.py").is_file())
        self.assertTrue((new / "scripts" / ".git" / "keep").is_file())

    def test_caches_are_dropped_at_any_depth(self) -> None:
        src = self.make_source()
        quiet(code_home.stage, src, self.dest)
        new = self.dest.with_name("tollgate-dotfiles.new")
        self.assertFalse((new / "scripts" / "__pycache__").exists())
        self.assertFalse((new / ".DS_Store").exists())

    def test_old_staged_copy_is_replaced(self) -> None:
        src = self.make_source()
        new = self.dest.with_name("tollgate-dotfiles.new")
        write(new / "stale.txt", "old")
        quiet(code_home.stage, src, self.dest)
        self.assertFalse((new / "stale.txt").exists())
        self.assertTrue((new / "VERSION").is_file())

    def test_size_check_failure_deletes_the_staged_copy(self) -> None:
        src = self.make_source()
        real_lstat = os.lstat

        def short_lstat(path, *args, **kwargs):
            result = real_lstat(path, *args, **kwargs)
            if str(path).endswith(".new/VERSION"):
                return mock.Mock(st_size=result.st_size + 1)
            return result

        with mock.patch("code_home.os.lstat", side_effect=short_lstat):
            code = quiet(code_home.stage, src, self.dest)
        self.assertEqual(code, 1)
        self.assertFalse(self.dest.with_name("tollgate-dotfiles.new").exists())

    def test_copy_error_returns_one_and_leaves_no_staged_copy(self) -> None:
        src = self.make_source()
        with mock.patch("code_home.shutil.copytree", side_effect=PermissionError(13, "denied")):
            code = quiet(code_home.stage, src, self.dest)
        self.assertEqual(code, 1)
        self.assertFalse(self.dest.with_name("tollgate-dotfiles.new").exists())


class SwapTests(TempFolderCase):
    def stage_version(self, version: str) -> None:
        make_new_layout(self.dest.with_name("tollgate-dotfiles.new"), version)

    def test_new_layout_dest_goes_to_previous(self) -> None:
        make_new_layout(self.dest, "1.0.0")
        self.stage_version("2.0.0")
        self.assertEqual(quiet(code_home.swap, self.dest, self.backups), 0)
        self.assertEqual((self.dest / "VERSION").read_text(), "2.0.0")
        self.assertEqual((self.backups / "code" / "previous" / "VERSION").read_text(), "1.0.0")

    def test_old_previous_is_replaced(self) -> None:
        write(self.backups / "code" / "previous" / "VERSION", "0.9.0")
        make_new_layout(self.dest, "1.0.0")
        self.stage_version("2.0.0")
        quiet(code_home.swap, self.dest, self.backups)
        self.assertEqual((self.backups / "code" / "previous" / "VERSION").read_text(), "1.0.0")

    def test_legacy_dest_goes_to_a_legacy_backup(self) -> None:
        write(self.dest / "VERSION", "0.5.0")
        self.stage_version("2.0.0")
        self.assertEqual(quiet(code_home.swap, self.dest, self.backups), 0)
        legacy = list(self.backups.glob("legacy-code-*"))
        self.assertEqual(len(legacy), 1)
        self.assertEqual((legacy[0] / "VERSION").read_text(), "0.5.0")
        self.assertFalse((self.backups / "code" / "previous").exists())

    def test_missing_dest_moves_nothing(self) -> None:
        self.stage_version("2.0.0")
        self.assertEqual(quiet(code_home.swap, self.dest, self.backups), 0)
        self.assertEqual((self.dest / "VERSION").read_text(), "2.0.0")
        self.assertEqual(list(self.backups.iterdir()), [])

    def test_nothing_staged_returns_one(self) -> None:
        make_new_layout(self.dest, "1.0.0")
        self.assertEqual(quiet(code_home.swap, self.dest, self.backups), 1)
        self.assertEqual((self.dest / "VERSION").read_text(), "1.0.0")

    def test_second_rename_failure_puts_the_old_folder_back(self) -> None:
        make_new_layout(self.dest, "1.0.0")
        self.stage_version("2.0.0")
        new = self.dest.with_name("tollgate-dotfiles.new")
        real_rename = Path.rename

        def failing_rename(path: Path, target):
            if path == new:
                raise OSError(18, "cross-device")
            return real_rename(path, target)

        with mock.patch.object(Path, "rename", failing_rename):
            code = quiet(code_home.swap, self.dest, self.backups)
        self.assertEqual(code, 1)
        self.assertEqual((self.dest / "VERSION").read_text(), "1.0.0")
        self.assertTrue(new.is_dir())

    def test_failed_move_keeps_the_old_previous(self) -> None:
        make_new_layout(self.dest, "1.0.0")
        make_new_layout(self.backups / "code" / "previous", "0.9.0")
        self.stage_version("2.0.0")
        real_rename = Path.rename

        def failing_rename(path: Path, target):
            if path == self.dest:
                raise OSError(18, "cross-device")
            return real_rename(path, target)

        with mock.patch.object(Path, "rename", failing_rename):
            code = quiet(code_home.swap, self.dest, self.backups)
        self.assertEqual(code, 1)
        self.assertEqual((self.dest / "VERSION").read_text(), "1.0.0")
        self.assertEqual((self.backups / "code" / "previous" / "VERSION").read_text(), "0.9.0")
        self.assertFalse((self.backups / "code" / "previous.old").exists())


class RollbackTests(TempFolderCase):
    def test_git_clone_or_link_dest_is_refused(self) -> None:
        make_new_layout(self.backups / "code" / "previous", "1.0.0")
        make_new_layout(self.dest, "2.0.0")
        (self.dest / ".git").mkdir()
        self.assertEqual(quiet(code_home.rollback, self.dest, self.backups), 1)
        self.assertTrue((self.dest / ".git").is_dir())
        self.assertEqual((self.backups / "code" / "previous" / "VERSION").read_text(), "1.0.0")
        real = self.root / "elsewhere"
        make_new_layout(real, "3.0.0")
        (self.dest / ".git").rmdir()
        os.rename(self.dest, self.root / "moved")
        os.symlink(real, self.dest)
        self.assertEqual(quiet(code_home.rollback, self.dest, self.backups), 1)
        self.assertTrue(os.path.islink(self.dest))

    def test_without_a_new_layout_backup_exit_three_changes_nothing(self) -> None:
        make_new_layout(self.dest, "1.0.0")
        write(self.backups / "legacy-code-20200101000000" / "VERSION", "0.5.0")
        errors = io.StringIO()
        with redirect_stderr(errors):
            code = code_home.rollback(self.dest, self.backups)
        self.assertEqual(code, 3)
        self.assertIn("no backup from the new layout", errors.getvalue())
        self.assertEqual((self.dest / "VERSION").read_text(), "1.0.0")
        self.assertEqual([p.name for p in self.backups.iterdir()], ["legacy-code-20200101000000"])

    def test_forward_and_back_again(self) -> None:
        make_new_layout(self.dest, "2.0.0")
        make_new_layout(self.backups / "code" / "previous", "1.0.0")
        self.assertEqual(quiet(code_home.rollback, self.dest, self.backups), 0)
        self.assertEqual((self.dest / "VERSION").read_text(), "1.0.0")
        self.assertEqual((self.backups / "code" / "previous" / "VERSION").read_text(), "2.0.0")
        self.assertEqual(quiet(code_home.rollback, self.dest, self.backups), 0)
        self.assertEqual((self.dest / "VERSION").read_text(), "2.0.0")
        self.assertEqual((self.backups / "code" / "previous" / "VERSION").read_text(), "1.0.0")

    def test_missing_dest_is_filled_from_previous(self) -> None:
        make_new_layout(self.backups / "code" / "previous", "1.0.0")
        self.assertEqual(quiet(code_home.rollback, self.dest, self.backups), 0)
        self.assertEqual((self.dest / "VERSION").read_text(), "1.0.0")

    def test_cli_exit_codes(self) -> None:
        args = ["rollback", "--dest", str(self.dest), "--backups", str(self.backups)]
        self.assertEqual(quiet(code_home.main, args), 3)


if __name__ == "__main__":
    unittest.main()
