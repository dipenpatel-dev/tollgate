"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/worktree_sweep.sh against the six VS-14 fixtures
Ticket: TG-21 (B-08)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sweep_fixture as fx  # noqa: E402

EXPECTED_REMOVE = 1
EXPECTED_KEEP = 5
BAD_ARGS = 2


def lines_for(output: str, word: str) -> list[str]:
    return [line for line in output.splitlines() if line.startswith(word)]


class WorktreeSweep(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = fx.SweepFixture()
        self.addCleanup(self.fx.close)

    def test_dry_run_one_remove_five_keep_and_removes_nothing(self) -> None:
        before = self.fx.worktree_list()
        result = self.fx.run_sweep()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(lines_for(result.stdout, "REMOVE")), EXPECTED_REMOVE, result.stdout)
        self.assertEqual(len(lines_for(result.stdout, "KEEP")), EXPECTED_KEEP, result.stdout)
        self.assertIn(fx.MERGED_CLEAN, lines_for(result.stdout, "REMOVE")[0])
        self.assertEqual(self.fx.worktree_list(), before)

    def test_keep_reasons(self) -> None:
        out = self.fx.run_sweep().stdout
        reasons = {
            fx.MERGED_DIRTY: "uncommitted or untracked files",
            fx.UNMERGED: "no merged pull request",
            fx.DETACHED: "detached HEAD",
            fx.NOT_PUSHED: "branch not on origin/main",
            fx.FRESH: "no merged pull request",
        }
        for name, reason in reasons.items():
            matching = [line for line in lines_for(out, "KEEP") if f" {name} " in line + " "]
            self.assertEqual(len(matching), 1, (name, out))
            self.assertIn(reason, matching[0])

    def test_apply_removes_only_the_first_and_its_branch(self) -> None:
        result = self.fx.run_sweep("--apply")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(lines_for(result.stdout, "REMOVED")), EXPECTED_REMOVE, result.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.fx.wt, fx.MERGED_CLEAN)))
        for name in fx.ALL_NAMES[1:]:
            self.assertTrue(os.path.isdir(os.path.join(self.fx.wt, name)), name)
        branches = self.fx.git("branch", "--format=%(refname:short)").split()
        self.assertNotIn(fx.MERGED_CLEAN, branches)
        for name in (fx.MERGED_DIRTY, fx.UNMERGED, fx.NOT_PUSHED, fx.FRESH):
            self.assertIn(name, branches)

    def test_no_force_and_no_branch_d_capital(self) -> None:
        self.fx.run_sweep("--apply")
        with open(self.fx.git_log) as handle:
            log = handle.read()
        self.assertIn("worktree remove", log)
        self.assertIsNone(re.search(r"--force|(^|\s)-f(\s|$)|branch -D", log), log)

    def test_pr_lookup_failure_keeps_everything(self) -> None:
        env = {**self.fx.env, "FAKE_GH_FAIL": "1"}
        out = self.fx.run_sweep("--apply", env=env).stdout
        self.assertEqual(lines_for(out, "REMOVED"), [])
        self.assertIn("pull request lookup failed", out)
        self.assertTrue(os.path.isdir(os.path.join(self.fx.wt, fx.MERGED_CLEAN)))

    def test_stale_local_main_does_not_cause_a_keep(self) -> None:
        self.assertEqual(self.fx.git("rev-parse", "main").strip(),
                         self.fx.git("rev-list", "--max-parents=0", "origin/main").strip())
        out = self.fx.run_sweep().stdout
        self.assertEqual(len(lines_for(out, "REMOVE")), EXPECTED_REMOVE)

    def test_no_remote_base_branch_is_kept(self) -> None:
        env = {**self.fx.env, "TOLLGATE_PROTECTED_BRANCHES": "nosuch,other"}
        out = self.fx.run_sweep(env=env).stdout
        self.assertEqual(len(lines_for(out, "KEEP")), len(fx.ALL_NAMES))
        self.assertIn("no remote base branch", out)
        self.assertEqual(lines_for(out, "REMOVE"), [])

    def test_ticket_filter(self) -> None:
        out = self.fx.run_sweep("--ticket", "merged-clean").stdout
        self.assertEqual(len(lines_for(out, "REMOVE")), 1)
        self.assertEqual(lines_for(out, "KEEP"), [])

    def test_bad_arguments_and_missing_root_exit_2(self) -> None:
        bad = subprocess.run(["bash", fx.SWEEP, "--nope"], capture_output=True, text=True, env=self.fx.env)
        self.assertEqual(bad.returncode, BAD_ARGS)
        missing = subprocess.run(["bash", fx.SWEEP, "--root", os.path.join(self.fx.top, "none")],
                                 capture_output=True, text=True, env=self.fx.env)
        self.assertEqual(missing.returncode, BAD_ARGS)
        self.assertIn("worktree root not found", missing.stderr)

    def test_ignored_files_keep_the_worktree(self) -> None:
        path = self.fx.add_merged("merged-ignored")
        with open(os.path.join(self.fx.repo, ".git", "info", "exclude"), "a") as handle:
            handle.write("*.localnote\n")
        with open(os.path.join(path, "work.localnote"), "w") as handle:
            handle.write("local work")
        out = self.fx.run_sweep("--apply").stdout
        keep = [line for line in lines_for(out, "KEEP") if "merged-ignored" in line]
        self.assertEqual(len(keep), 1, out)
        self.assertIn("ignored files", keep[0])
        self.assertTrue(os.path.exists(os.path.join(path, "work.localnote")))
        self.assertFalse(os.path.exists(os.path.join(self.fx.wt, fx.MERGED_CLEAN)))

    def exclude(self, *patterns: str) -> None:
        with open(os.path.join(self.fx.repo, ".git", "info", "exclude"), "a") as handle:
            handle.write("\n".join(patterns) + "\n")

    def add_branch(self, folder: str, branch: str) -> str:
        """A merged, pushed, clean worktree whose folder name and branch name differ."""
        path = self.fx._worktree(folder, "-b", branch)
        self.fx._commit(path, folder + ".txt")
        self.fx.git("push", "-q", "origin", "%s:main" % branch, cwd=path)
        self.fx.git("fetch", "-q", "origin")
        with open(self.fx.merged_file, "a") as handle:
            handle.write(branch + "\n")
        return path

    def test_only_cache_folders_ignored_the_worktree_is_removed(self) -> None:
        path = self.fx.add_merged("merged-cache")
        self.exclude("__pycache__/", ".pytest_cache/")
        for name in ("__pycache__", ".pytest_cache"):
            os.makedirs(os.path.join(path, name))
            with open(os.path.join(path, name, "x.pyc"), "w") as handle:
                handle.write("cache")
        dry = self.fx.run_sweep("--ticket", "merged-cache").stdout
        self.assertEqual(len(lines_for(dry, "REMOVE")), 1, dry)
        self.assertTrue(os.path.isdir(os.path.join(path, "__pycache__")))
        out = self.fx.run_sweep("--apply", "--ticket", "merged-cache").stdout
        self.assertEqual(len(lines_for(out, "REMOVED")), 1, out)
        self.assertFalse(os.path.exists(path))
        with open(self.fx.git_log) as handle:
            self.assertNotIn("--force", handle.read())

    def test_cache_folder_next_to_another_ignored_file_keeps_everything(self) -> None:
        path = self.fx.add_merged("merged-mixed")
        self.exclude("__pycache__/", ".env")
        os.makedirs(os.path.join(path, "__pycache__"))
        for name in (os.path.join("__pycache__", "x.pyc"), ".env"):
            with open(os.path.join(path, name), "w") as handle:
                handle.write("x")
        out = self.fx.run_sweep("--apply", "--ticket", "merged-mixed").stdout
        keep = lines_for(out, "KEEP")
        self.assertEqual(len(keep), 1, out)
        self.assertIn("(ignored files)", keep[0])
        self.assertTrue(os.path.exists(os.path.join(path, "__pycache__", "x.pyc")))
        self.assertTrue(os.path.exists(os.path.join(path, ".env")))

    def test_a_cache_name_that_is_a_symlink_is_not_followed(self) -> None:
        path = self.fx.add_merged("merged-link")
        self.exclude("__pycache__")
        outside = os.path.join(self.fx.top, "outside")
        os.makedirs(outside)
        keepsake = os.path.join(outside, "keep.txt")
        with open(keepsake, "w") as handle:
            handle.write("mine")
        os.symlink(outside, os.path.join(path, "__pycache__"))
        out = self.fx.run_sweep("--apply", "--ticket", "merged-link").stdout
        self.assertEqual(len(lines_for(out, "KEEP")), 1, out)
        self.assertTrue(os.path.exists(keepsake))
        self.assertTrue(os.path.islink(os.path.join(path, "__pycache__")))

    def test_a_link_inside_a_cache_folder_is_removed_not_followed(self) -> None:
        path = self.fx.add_merged("merged-inner")
        self.exclude("__pycache__/")
        outside = os.path.join(self.fx.top, "outside2")
        os.makedirs(outside)
        keepsake = os.path.join(outside, "keep.txt")
        with open(keepsake, "w") as handle:
            handle.write("mine")
        os.makedirs(os.path.join(path, "__pycache__"))
        os.symlink(outside, os.path.join(path, "__pycache__", "link"))
        out = self.fx.run_sweep("--apply", "--ticket", "merged-inner").stdout
        self.assertEqual(len(lines_for(out, "REMOVED")), 1, out)
        self.assertTrue(os.path.exists(keepsake))

    def test_ticket_key_matches_whole_names_only(self) -> None:
        short = self.add_branch("tollgate-TG-2", "TG-2/work")
        long_ = self.add_branch("tollgate-TG-21", "TG-21/work")
        out = self.fx.run_sweep("--ticket", "TG-2").stdout
        self.assertEqual([line.split()[1] for line in lines_for(out, "REMOVE")], ["tollgate-TG-2"], out)
        self.assertNotIn("TG-21", out)
        out = self.fx.run_sweep("--ticket", "TG-21").stdout
        self.assertEqual([line.split()[1] for line in lines_for(out, "REMOVE")], ["tollgate-TG-21"], out)
        self.assertTrue(short and long_)

    def test_ticket_key_matches_by_branch_prefix_when_the_folder_has_another_name(self) -> None:
        self.add_branch("scratch-folder", "TG-2/work")
        self.add_branch("other-folder", "TG-21/work")
        out = self.fx.run_sweep("--ticket", "TG-2").stdout
        self.assertEqual([line.split()[1] for line in lines_for(out, "REMOVE")], ["scratch-folder"], out)

    def test_a_symlink_in_the_root_is_kept_and_not_followed(self) -> None:
        real_root = os.path.join(self.fx.top, "elsewhere")
        os.makedirs(real_root)
        path = self.fx.add_merged("merged-away")
        target = os.path.join(real_root, "merged-away")
        self.fx.git("worktree", "move", path, target)
        os.symlink(target, os.path.join(self.fx.wt, "merged-away"))
        out = self.fx.run_sweep("--apply", "--ticket", "merged-away").stdout
        keep = lines_for(out, "KEEP")
        self.assertEqual(len(keep), 1, out)
        self.assertIn("(symlink)", keep[0])
        self.assertEqual(lines_for(out, "REMOVED"), [])
        self.assertTrue(os.path.isdir(target))

    def test_current_worktree_is_kept_from_root_and_subfolder(self) -> None:
        path = self.fx.add_merged("merged-current")
        sub = os.path.join(path, "sub")
        os.makedirs(sub)
        for here in (path, sub):
            out = self.fx.run_sweep("--apply", cwd=here).stdout
            keep = [line for line in lines_for(out, "KEEP") if "merged-current" in line]
            self.assertEqual(len(keep), 1, out)
            self.assertIn("current worktree", keep[0])
            self.assertTrue(os.path.isdir(path))

    def test_empty_root_prints_summary_only(self) -> None:
        empty = os.path.join(self.fx.top, "empty")
        os.makedirs(empty)
        out = subprocess.run(["bash", fx.SWEEP, "--root", empty], capture_output=True, text=True, env=self.fx.env)
        self.assertEqual(out.returncode, 0)
        self.assertEqual(lines_for(out.stdout, "KEEP") + lines_for(out.stdout, "REMOVE"), [])
        self.assertIn("dry run: 0 would be removed, 0 kept", out.stdout)


if __name__ == "__main__":
    unittest.main()
