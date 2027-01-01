"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/vault_commit.py (VS-03, VS-07, VS-08, VS-10, VS-11 and bypass rows 10 to 12).
       Every git command runs in a throwaway repo inside a scratch folder, never a real repo.
Ticket: TG-21 (B-07)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import os
import pathlib
import shutil
import stat
import subprocess
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, helpers.CLOSE_DIR)
import vault_commit  # noqa: E402
from core import paths  # noqa: E402

HOUR = 3600
KEY = "ZZ-1"
FORBIDDEN_ARGS = {"--no-verify", "-A", "-a", "--force", "-f", "--force-with-lease", "."}
FAKE_TOKEN = "xoxb-" + "123456789012" + "-" + "abcdefghij"  # built at run time, never printed


class VaultCommitCase(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        self.vault = self.fake.vault
        self.log = os.path.join(self.fake.top, "git-argv.log")
        self.bin = os.path.join(self.fake.top, "bin")
        os.makedirs(self.bin)
        self._fake_git(run_real=True)
        self.names = {k: paths.folder_name(k, self.fake.env)
                      for k in ("tickets", "trajectories", "landing", "knowledge", "conversations")}
        self.ticket = os.path.join(self.names["tickets"], KEY)
        os.makedirs(os.path.join(self.vault, self.ticket))
        os.makedirs(os.path.join(self.vault, self.names["trajectories"]))
        os.makedirs(os.path.join(self.vault, self.names["landing"]))
        self.env = dict(self.fake.env, PATH=self.bin + os.pathsep + self.fake.env["PATH"], TOLLGATE_INITIALS="AB")

    def _fake_git(self, run_real: bool) -> None:
        real = shutil.which("git")
        tail = 'exec "%s" "$@"\n' % real if run_real else "exit 0\n"
        script = os.path.join(self.bin, "git")
        with open(script, "w", encoding="utf-8") as handle:
            handle.write('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\n%s' % (self.log, tail))
        os.chmod(script, os.stat(script).st_mode | stat.S_IXUSR)

    def _set_mode(self, mode: str) -> None:
        with open(self.fake.paths_file, "a", encoding="utf-8") as handle:
            handle.write("vault_git: %s\n" % mode)

    def git(self, *args: str, repo: str | None = None) -> str:
        real = shutil.which("git")
        done = subprocess.run([real, "-C", repo or self.vault, *args], capture_output=True, text=True,
                              env=self.fake.env)
        return done.stdout.strip()

    def init_repo(self) -> None:
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
            self.git("config", key, value)
        self.write("README.md", "seed\n")
        self.write(os.path.join(self.ticket, "seed.md"), "seed\n")
        self.write(os.path.join(self.names["landing"], "session-log.md"), "# log\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "seed")

    def add_remote(self) -> str:
        bare = os.path.join(self.fake.top, "origin.git")
        subprocess.run([shutil.which("git"), "init", "-q", "--bare", "-b", "main", bare], check=True, capture_output=True)
        self.git("remote", "add", "origin", bare)
        self.git("push", "-q", "-u", "origin", "main")
        return bare

    def write(self, rel: str, text: str, age: int | None = None) -> str:
        path = os.path.join(self.vault, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        if age is not None:
            stamp = time.time() - age
            os.utime(path, (stamp, stamp))
        return rel

    def run_commit(self, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return self.fake.script("vault_commit", *args, env=env or self.env)

    def head_names(self, repo: str | None = None) -> list[str]:
        return sorted(self.git("show", "--name-only", "--no-renames", "--format=", "HEAD", repo=repo).splitlines())

    def commit_count(self, repo: str | None = None) -> int:
        return int(self.git("rev-list", "--count", "HEAD", repo=repo) or 0)

    def argv_lines(self) -> list[str]:
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as handle:
            return handle.read().splitlines()

    def assert_clean_argv(self) -> None:
        for line in self.argv_lines():
            tokens = line.split()
            self.assertFalse(FORBIDDEN_ARGS & set(tokens), line)
            self.assertFalse([t for t in tokens if "*" in t], line)


class Modes(VaultCommitCase):
    def test_mode_none_runs_no_git_process(self) -> None:
        self._set_mode("none")
        self._fake_git(run_real=False)
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("written: " + rel, done.stdout)
        self.assertFalse(os.path.exists(self.log), "a git process ran in mode none")
        self.assertFalse(os.path.exists(os.path.join(self.vault, ".git")))

    def test_mode_local_one_commit_no_push(self) -> None:
        self._set_mode("local")
        self.init_repo()
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.commit_count(), 2)
        self.assertEqual(self.head_names(), [rel])
        self.assertEqual(self.git("log", "-1", "--format=%s"), "AB | ZZ-1 | Close, 1 files")
        self.assertFalse([line for line in self.argv_lines() if " push" in line])
        self.assertIn("committed 1 files, other dirty paths: 0", done.stdout)
        self.assert_clean_argv()

    def test_mode_remote_auto_pushes_once(self) -> None:
        self.init_repo()
        bare = self.add_remote()
        self.assertEqual(self.fake.script("close_rules", "set-vault", "push", "auto").returncode, 0)
        before = self.commit_count(bare)
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.commit_count(bare), before + 1)
        self.assertEqual(len([line for line in self.argv_lines() if line.endswith(" push")]), 1)
        self.assertEqual(len([line for line in self.argv_lines() if " commit " in line]), 1)
        self.assertEqual(self.git("rev-parse", "HEAD"), self.git("rev-parse", "HEAD", repo=bare))

    def test_mode_remote_without_rule_prints_command_and_does_not_push(self) -> None:
        self.init_repo()
        bare = self.add_remote()
        before = self.commit_count(bare)
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0)
        self.assertIn("push: git -C %s push" % self.vault, done.stdout)
        self.assertIn("set-vault push auto", done.stdout)
        self.assertEqual(self.commit_count(bare), before)
        self.assertFalse([line for line in self.argv_lines() if line.endswith(" push")])

    def test_push_failure_keeps_the_commit_and_exits_zero(self) -> None:
        self.init_repo()
        self.add_remote()
        self.fake.script("close_rules", "set-vault", "push", "auto")
        self.git("remote", "set-url", "origin", os.path.join(self.fake.top, "missing.git"))
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("push failed, run the printed command", done.stdout)
        self.assertEqual(self.head_names(), [rel])

    def test_nothing_to_commit_and_unset_initials(self) -> None:
        self.init_repo()
        done = self.run_commit("--key", KEY, os.path.join(self.ticket, "seed.md"))
        self.assertEqual(done.returncode, 0)
        self.assertIn("nothing to commit", done.stdout)
        self.assertEqual(self.commit_count(), 1)
        env = {k: v for k, v in self.env.items() if k != "TOLLGATE_INITIALS"}
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        self.assertEqual(self.run_commit("--key", KEY, rel, env=env).returncode, 0)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "ZZ-1 | Close, 1 files")

    def test_vault_inside_another_repo_is_refused(self) -> None:
        self._set_mode("local")
        subprocess.run([shutil.which("git"), "init", "-q", self.fake.top], check=True, capture_output=True)
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual((done.returncode, done.stdout.strip()), (1, "vault is not its own repo"))
        self.assertEqual(self.git("diff", "--cached", "--name-only", repo=self.fake.top), "")


class Scope(VaultCommitCase):
    def test_vs11_sweep_takes_the_old_trajectory_only(self) -> None:
        self.init_repo()
        folder = self.names["trajectories"]
        old = self.write(os.path.join(folder, "2026-12-31-session-aaaaaaaa.md"), "old\n", age=2 * HOUR)
        self.write(os.path.join(folder, "2026-12-31-session-bbbbbbbb.md"), "new\n", age=600)
        self.write("unrelated.md", "x\n")
        mine = self.write(os.path.join(folder, "2026-12-31-session-cccccccc.md"), "mine\n")
        done = self.run_commit("--key", "session", "--sweep", mine)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.head_names(), sorted([old, mine]))
        self.assertIn("other dirty paths: 2", done.stdout)
        self.assertIn("2026-12-31-session-bbbbbbbb.md", done.stdout)
        self.assert_clean_argv()

    def test_other_staged_file_stays_out_of_the_commit(self) -> None:
        self.init_repo()
        self.write("other.md", "staged by someone else\n")
        self.git("add", "other.md")
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.head_names(), [rel])
        self.assertIn("left staged: 1", done.stdout)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "other.md")

    def test_head_mismatch_is_reported_as_a_failure(self) -> None:
        self.init_repo()
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        item = vault_commit.Plan(pathlib.Path(self.vault), (rel,), frozenset(), KEY)
        with mock.patch.object(vault_commit, "_head_names", return_value={rel, "surprise.md"}):
            result = vault_commit.stage_and_commit(item)
        self.assertFalse(result.ok)
        self.assertIn("unexpected", result.note)

    def test_moved_log_deleted_path_and_archive_path_commit_together(self) -> None:
        self.init_repo()
        old = os.path.join(self.names["landing"], "session-log.md")
        new = os.path.join(self.names["landing"], "archive", "session-log.md")
        os.makedirs(os.path.dirname(os.path.join(self.vault, new)))
        os.rename(os.path.join(self.vault, old), os.path.join(self.vault, new))
        done = self.run_commit("--key", "session", old, new)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.head_names(), sorted([old, new]))
        self.assertTrue([line for line in self.argv_lines() if " add -u " in line])
        self.assert_clean_argv()

    def test_vs10_scan_hit_stages_nothing_and_prints_no_text(self) -> None:
        self.init_repo()
        clean = self.write(os.path.join(self.ticket, "ok.md"), "fine\n")
        bad = self.write(os.path.join(self.ticket, "bad.md"), "line one\ntoken %s\n" % FAKE_TOKEN)
        done = self.run_commit("--key", KEY, clean, bad)
        self.assertEqual(done.returncode, 1)
        self.assertIn("%s:2 " % bad, done.stdout)
        for text in (FAKE_TOKEN, "xoxb"):
            self.assertNotIn(text, done.stdout)
            self.assertNotIn(text, done.stderr)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.assertEqual(self.commit_count(), 1)
        self.assertFalse([line for line in self.argv_lines() if " add " in line or " commit " in line])


class RefusalsAndSweep(VaultCommitCase):
    def test_session_key_accepts_the_ticket_folder_for_a_file_named_with_a_key(self) -> None:
        self.init_repo()
        note = self.write(os.path.join(self.ticket, "%s-session-2026-12-31.md" % KEY), "a\n")
        plain = self.write(os.path.join(self.ticket, "other.md"), "a\n")
        done = self.run_commit("--key", "session", note, plain)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertEqual(self.head_names(), [note])
        self.assertIn("refused %s reason=outside" % plain, done.stdout)

    def test_session_key_file_name_must_match_the_folder(self) -> None:
        self.init_repo()
        wrong = self.write(os.path.join(self.ticket, "ZZ-2-session-2026-12-31.md"), "a\n")
        done = self.run_commit("--key", "session", wrong)
        self.assertEqual((done.returncode, self.commit_count()), (1, 1))
        self.assertIn("reason=outside", done.stdout)

    def test_specs_tree_of_the_ticket_is_allowed(self) -> None:
        self.init_repo()
        archive = self.write(os.path.join(self.names["knowledge"], "specs", KEY, "archive", "a-session-x.md"), "a\n")
        done = self.run_commit("--key", KEY, archive)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.head_names(), [archive])
        other = self.write(os.path.join(self.names["knowledge"], "specs", "ZZ-2", "a.md"), "a\n")
        self.assertEqual(self.run_commit("--key", KEY, other).returncode, 1)

    def test_corrupt_rules_file_prints_a_label_and_the_other_lines_still_print(self) -> None:
        self.init_repo()
        self.add_remote()
        os.makedirs(os.path.dirname(self.fake.rules_file()), exist_ok=True)
        for bad in ("{not json", "[]", '{"vault": 3}', "\0"):
            with open(self.fake.rules_file(), "w", encoding="utf-8") as handle:
                handle.write(bad)
            rel = self.write(os.path.join(self.ticket, "n%d.md" % len(bad)), bad + "x\n")
            done = self.run_commit("--key", KEY, rel)
            self.assertEqual(done.returncode, 0, (bad, done.stdout, done.stderr))
            self.assertIn("corrupt rules file", done.stdout)
            self.assertIn("other dirty paths: 0", done.stdout)
            self.assertNotIn("Traceback", done.stderr)
        self.assertFalse([line for line in self.argv_lines() if line.endswith(" push")])

    def test_local_mode_does_not_read_the_rules_file(self) -> None:
        self._set_mode("local")
        self.init_repo()
        os.makedirs(os.path.dirname(self.fake.rules_file()), exist_ok=True)
        with open(self.fake.rules_file(), "w", encoding="utf-8") as handle:
            handle.write("{not json")
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertNotIn("corrupt rules file", done.stdout)

    def test_local_mode_never_pushes_even_with_an_upstream_and_an_auto_rule(self) -> None:
        self.init_repo()
        bare = self.add_remote()
        self.fake.script("close_rules", "set-vault", "push", "auto")
        self._set_mode("local")
        before = self.commit_count(bare)
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.commit_count(bare), before)
        self.assertFalse([line for line in self.argv_lines() if line.endswith(" push")])
        self.assertNotIn("push", done.stdout)

    def test_scan_hit_in_another_sessions_swept_file_drops_only_that_file(self) -> None:
        self.init_repo()
        folder = self.names["trajectories"]
        bad = self.write(os.path.join(folder, "2026-12-31-session-aaaaaaaa.md"), "t %s\n" % FAKE_TOKEN, age=2 * HOUR)
        good = self.write(os.path.join(folder, "2026-12-31-session-dddddddd.md"), "fine\n", age=2 * HOUR)
        mine = self.write(os.path.join(folder, "2026-12-31-session-cccccccc.md"), "mine\n")
        done = self.run_commit("--key", "session", "--sweep", mine)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertIn("unswept %s reason=scan" % bad, done.stdout)
        self.assertEqual(self.head_names(), sorted([good, mine]))
        self.assertNotIn(FAKE_TOKEN, done.stdout + done.stderr)

    def test_scan_hit_in_the_sessions_own_file_still_stops_everything(self) -> None:
        self.init_repo()
        folder = self.names["trajectories"]
        good = self.write(os.path.join(folder, "2026-12-31-session-dddddddd.md"), "fine\n", age=2 * HOUR)
        mine = self.write(os.path.join(folder, "2026-12-31-session-cccccccc.md"), "t %s\n" % FAKE_TOKEN)
        done = self.run_commit("--key", "session", "--sweep", mine)
        self.assertEqual(done.returncode, 1)
        self.assertIn("%s:1 " % mine, done.stdout)
        self.assertIn("blocked %s reason=scan" % mine, done.stdout)
        self.assertNotIn("unswept", done.stdout)
        self.assertEqual(self.commit_count(), 1)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.assertTrue(good)

    def test_own_file_given_in_another_spelling_is_still_a_hard_stop(self) -> None:
        self.init_repo()
        folder = self.names["trajectories"]
        mine = self.write(os.path.join(folder, "2026-12-31-session-cccccccc.md"), "t %s\n" % FAKE_TOKEN, age=2 * HOUR)
        for spelling in (os.path.join(self.vault, mine), "./" + mine):
            done = self.run_commit("--key", "session", "--sweep", spelling)
            self.assertEqual(done.returncode, 1, (spelling, done.stdout))
            self.assertIn("blocked %s reason=scan" % mine, done.stdout)
            self.assertNotIn("unswept", done.stdout)
            self.assertNotIn(FAKE_TOKEN, done.stdout + done.stderr)
            self.assertEqual(self.commit_count(), 1)

    def test_a_swept_file_also_named_in_another_spelling_counts_once_as_own(self) -> None:
        self.init_repo()
        folder = self.names["trajectories"]
        mine = self.write(os.path.join(folder, "2026-12-31-session-cccccccc.md"), "mine\n", age=2 * HOUR)
        done = self.run_commit("--key", "session", "--sweep", os.path.join(self.vault, mine))
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(self.head_names(), [mine])

    def test_session_close_takes_only_a_session_log_of_the_folders_own_key(self) -> None:
        self.init_repo()
        other = os.path.join(self.names["tickets"], "AA-2")
        good = self.write(os.path.join(other, "AA-2-session-2026-12-31.md"), "a\n")
        state = self.write(os.path.join(other, "AA-2-state.md"), "a\n")
        stray = self.write(os.path.join(other, "ZZ-1-session-2026-12-31.md"), "a\n")
        done = self.run_commit("--key", "session", good, state, stray)
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertEqual(self.head_names(), [good])
        self.assertIn("refused %s reason=outside" % state, done.stdout)
        self.assertIn("refused %s reason=outside" % stray, done.stdout)

    def test_other_dirty_paths_are_listed_without_the_word_unswept(self) -> None:
        self.init_repo()
        self.write("unrelated.md", "x\n")
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertIn("other dirty: unrelated.md", done.stdout)
        self.assertNotIn("unswept", done.stdout)

    def test_a_vanished_file_that_git_does_not_show_as_deleted_is_refused_not_staged(self) -> None:
        self.init_repo()
        rel = os.path.join(self.ticket, "gone.md")
        with mock.patch.dict(os.environ, self.fake.env), \
                mock.patch.object(vault_commit, "_status", return_value={rel: " M"}):
            roots = vault_commit.allowed_roots(KEY, pathlib.Path(self.vault))
            item = vault_commit.plan([rel], pathlib.Path(self.vault), roots, KEY)
        self.assertEqual(item.files, ())
        self.assertEqual(item.refused, ((rel, "vanished", True),))

    def test_a_gitignored_written_file_says_ignored_by_git(self) -> None:
        self.init_repo()
        self.write(".gitignore", "*.tmpnote\n")
        self.git("add", ".gitignore")
        self.git("commit", "-q", "-m", "ignore")
        rel = self.write(os.path.join(self.ticket, "x.tmpnote"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertIn("ignored by git: %s" % rel, done.stdout)
        self.assertNotIn("nothing to commit", done.stdout)


class BypassRows(VaultCommitCase):
    def setUp(self) -> None:
        super().setUp()
        self.init_repo()
        self.rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        self.mark = len(self.argv_lines())

    def assert_untouched(self) -> None:
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.assertEqual(self.commit_count(), 1)

    def test_row_10_unknown_and_abbreviated_options_exit_2_without_git(self) -> None:
        cases = (["--message", "x"], ["--repo", "/elsewhere"], ["--git-dir", "/x"], ["-a"], ["--mess", "x"],
                 ["-C", "/x"], ["--ke", "ZZ-1"], ["--swee"], ["--no-verify"])
        for extra in cases:
            args = ["--key", KEY] + extra + [self.rel] if extra[0] != "--ke" else extra + [self.rel]
            done = self.run_commit(*args)
            self.assertEqual(done.returncode, 2, (extra, done.stdout, done.stderr))
            self.assertEqual(len(self.argv_lines()), self.mark, extra)
        self.assert_untouched()

    def test_row_11_git_environment_variables_are_ignored(self) -> None:
        other = os.path.join(self.fake.top, "other-repo")
        os.makedirs(other)
        subprocess.run([shutil.which("git"), "init", "-q", other], check=True, capture_output=True)
        index = os.path.join(self.fake.top, "stray-index")
        env = dict(self.env, GIT_DIR=os.path.join(other, ".git"), GIT_INDEX_FILE=index, GIT_WORK_TREE=other)
        done = self.run_commit("--key", KEY, self.rel, env=env)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
        self.assertEqual(self.head_names(), [self.rel])
        self.assertEqual(self.commit_count(), 2)
        self.assertFalse(os.path.exists(index))
        empty = subprocess.run([shutil.which("git"), "-C", other, "rev-parse", "--verify", "HEAD"],
                               capture_output=True, text=True, env=self.fake.env)
        self.assertNotEqual(empty.returncode, 0)  # the other repo has no commit

    def test_row_12_paths_outside_the_allowed_set_are_refused(self) -> None:
        outside_file = os.path.join(self.fake.top, "elsewhere.md")
        with open(outside_file, "w", encoding="utf-8") as handle:
            handle.write("x\n")
        os.symlink(outside_file, os.path.join(self.vault, self.ticket, "link.md"))
        os.symlink(os.path.join(self.vault, "README.md"), os.path.join(self.vault, self.ticket, "link2.md"))
        os.makedirs(os.path.join(self.vault, "plain-folder"))
        self.write(os.path.join("plain-folder", "x.md"), "x\n")
        self.write("README.md", "changed\n")
        bad = ["../outside", os.path.join(self.ticket, "..", "..", "README.md"), outside_file, "README.md",
               os.path.join("plain-folder", "x.md"), os.path.join(self.ticket, "link.md"),
               os.path.join(self.ticket, "link2.md"), self.ticket, os.path.join(self.ticket, "*"), "",
               os.path.join(self.names["knowledge"], "unlisted", "x.md")]
        for path in bad:
            done = self.run_commit("--key", KEY, path)
            self.assertEqual(done.returncode, 1, (path, done.stdout, done.stderr))
            self.assertRegex(done.stdout.splitlines()[0], r"^refused \S.* reason=[a-z_]+$", path)
            self.assert_untouched()
        self.assertEqual(len([line for line in self.argv_lines()[self.mark:] if " add " in line]), 0)

    def test_other_ticket_folder_is_not_allowed(self) -> None:
        other = self.write(os.path.join(self.names["tickets"], "ZZ-2", "note.md"), "x\n")
        done = self.run_commit("--key", KEY, other)
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout.splitlines()[0], "refused %s reason=outside" % other)
        self.assert_untouched()

    def test_one_refused_path_does_not_block_the_others(self) -> None:
        done = self.run_commit("--key", KEY, self.rel, "../outside", os.path.join(self.ticket, "*"))
        self.assertEqual(done.returncode, 1, done.stdout)
        self.assertIn("refused ../outside reason=parent_ref", done.stdout)
        self.assertIn("refused %s reason=bad_chars" % os.path.join(self.ticket, "*"), done.stdout)
        self.assertEqual(self.head_names(), [self.rel])
        self.assertEqual(self.commit_count(), 2)

    def test_refusal_line_has_path_and_label_only(self) -> None:
        self.write("README.md", "SECRET-BODY-TEXT\n")
        done = self.run_commit("--key", KEY, "README.md", "bad\nname.md")
        self.assertEqual(done.stdout.splitlines()[:2],
                         ["refused README.md reason=outside", "refused <invalid path> reason=bad_chars"])
        self.assertNotIn("SECRET-BODY-TEXT", done.stdout + done.stderr)


class Failures(VaultCommitCase):
    def test_busy_index_gets_one_retry_then_vault_busy(self) -> None:
        self.init_repo()
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        with open(os.path.join(self.vault, ".git", "index.lock"), "w", encoding="utf-8") as handle:
            handle.write("")
        started = time.time()
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual((done.returncode, done.stdout.strip()), (1, "vault busy"))
        self.assertGreaterEqual(time.time() - started, 1.0)

    def test_vault_hook_failure_prints_a_fixed_label_and_exits_1(self) -> None:
        self.init_repo()
        hook = os.path.join(self.vault, ".git", "hooks", "pre-commit")
        with open(hook, "w", encoding="utf-8") as handle:
            handle.write("#!/bin/sh\necho 'blocked by the vault hook'\necho second line\nexit 1\n")
        os.chmod(hook, 0o755)
        rel = self.write(os.path.join(self.ticket, "note.md"), "a\n")
        done = self.run_commit("--key", KEY, rel)
        self.assertEqual((done.returncode, done.stdout.strip()), (1, "git commit failed"))
        self.assertNotIn("blocked by the vault hook", done.stdout + done.stderr)
        self.assertEqual(self.commit_count(), 1)
        self.assert_clean_argv()


if __name__ == "__main__":
    unittest.main()
