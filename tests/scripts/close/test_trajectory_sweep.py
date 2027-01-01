"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/trajectory_sweep.py
Ticket: TG-21 (B-06)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

HOUR = 3600
SESSION_ID = "abcdef0123456789"


class TrajectorySweep(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        from core import paths
        self.folder_name = paths.folder_name("trajectories", self.fake.env)
        self.folder = os.path.join(self.fake.vault, self.folder_name)
        os.makedirs(self.folder)

    def _git(self, *args: str) -> None:
        env = dict(self.fake.env, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@x", GIT_COMMITTER_NAME="t",
                   GIT_COMMITTER_EMAIL="t@x")
        subprocess.run(["git", "-C", self.fake.vault, *args], check=True, capture_output=True, env=env)

    def _file(self, name: str, age_seconds: int, folder: str | None = None) -> str:
        path = os.path.join(folder or self.folder, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("x\n")
        stamp = time.time() - age_seconds
        os.utime(path, (stamp, stamp))
        return path

    def test_name_uses_session_id_prefix(self) -> None:
        done = self.fake.script("trajectory_sweep", "name", "--skill", "session", "--session", SESSION_ID,
                                "--day", "2026-12-31")
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(done.stdout.strip(), os.path.join(self.folder, "2026-12-31-session-abcdef01.md"))

    def test_name_random_without_id_and_two_differ(self) -> None:
        env = {k: v for k, v in self.fake.env.items() if k != "TG_SESSION_ID"}
        names = set()
        for _ in range(6):
            done = self.fake.script("trajectory_sweep", "name", "--skill", "ticket", "--key", "ZZ-1",
                                    "--day", "2026-12-31", env=env)
            self.assertRegex(done.stdout.strip(), re.escape(self.folder) + r"/2026-12-31-ticket-[0-9a-f]{6}\.md$")
            names.add(done.stdout.strip())
        self.assertGreater(len(names), 1)

    def test_name_reads_env_and_rejects_bad_input(self) -> None:
        env = dict(self.fake.env, TG_SESSION_ID="envid123456")
        done = self.fake.script("trajectory_sweep", "name", "--skill", "session", env=env)
        self.assertIn("-session-envid123.md", done.stdout)
        bad_id = self.fake.script("trajectory_sweep", "name", "--skill", "session", "--session", "../x")
        self.assertNotIn("..", bad_id.stdout)
        for args in (["--skill", "other"], ["--skill", "ticket", "--key", "bad key"], []):
            self.assertEqual(self.fake.script("trajectory_sweep", "name", *args).returncode, 2, args)

    def test_finished_lists_only_the_old_dirty_file(self) -> None:
        self._git("init", "-q")
        old = self._file("2026-12-31-session-aaaaaaaa.md", 2 * HOUR)
        self._file("2026-12-31-session-bbbbbbbb.md", 10 * 60)
        note = os.path.join(self.fake.vault, "note.md")
        with open(note, "w", encoding="utf-8") as handle:
            handle.write("unrelated\n")
        done = self.fake.script("trajectory_sweep", "finished", "--session", SESSION_ID)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.splitlines(), [os.path.relpath(old, self.fake.vault)])

    def test_finished_skips_own_symlink_clean_and_odd_names(self) -> None:
        self._git("init", "-q")
        self._file("2026-12-31-session-abcdef01.md", 5 * HOUR)  # this session's own file
        self._file("notes.md", 5 * HOUR)
        target = self._file("2026-12-31-session-cccccccc.md", 5 * HOUR)
        link = os.path.join(self.folder, "2026-12-31-session-dddddddd.md")
        os.symlink(target, link)
        self._git("add", "--", os.path.join(self.folder_name, "2026-12-31-session-cccccccc.md"))
        self._git("-c", "commit.gpgsign=false", "commit", "-q", "-m", "seed")
        done = self.fake.script("trajectory_sweep", "finished", "--session", SESSION_ID)
        self.assertEqual(done.stdout, "")  # cccccccc is clean now, the link is skipped

    def test_finished_modified_tracked_file_and_min_age(self) -> None:
        self._git("init", "-q")
        path = self._file("2026-12-31-session-eeeeeeee.md", 5 * HOUR)
        self._git("add", "--", os.path.join(self.folder_name, "2026-12-31-session-eeeeeeee.md"))
        self._git("-c", "commit.gpgsign=false", "commit", "-q", "-m", "seed")
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("more\n")
        stamp = time.time() - 30 * 60
        os.utime(path, (stamp, stamp))
        self.assertEqual(self.fake.script("trajectory_sweep", "finished").stdout, "")
        done = self.fake.script("trajectory_sweep", "finished", "--min-age", "60")
        self.assertEqual(len(done.stdout.splitlines()), 1)

    def test_finished_ignores_a_stray_git_dir(self) -> None:
        self._git("init", "-q")
        old = self._file("2026-12-31-session-aaaaaaaa.md", 2 * HOUR)
        other = os.path.join(self.fake.top, "other-repo")
        os.makedirs(other)
        subprocess.run(["git", "init", "-q", other], check=True, capture_output=True, env=self.fake.env)
        env = dict(self.fake.env, GIT_DIR=os.path.join(other, ".git"), GIT_WORK_TREE=other)
        done = self.fake.script("trajectory_sweep", "finished", "--session", SESSION_ID, env=env)
        self.assertEqual(done.stdout.splitlines(), [os.path.relpath(old, self.fake.vault)])

    def test_finished_with_no_git_prints_nothing(self) -> None:
        self._file("2026-12-31-session-ffffffff.md", 5 * HOUR)
        done = self.fake.script("trajectory_sweep", "finished")
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_finished_bad_arguments(self) -> None:
        self.assertEqual(self.fake.script("trajectory_sweep", "finished", "--min-age", "x").returncode, 2)
        self.assertEqual(self.fake.script("trajectory_sweep").returncode, 2)


if __name__ == "__main__":
    unittest.main()
