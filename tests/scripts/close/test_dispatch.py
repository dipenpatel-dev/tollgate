"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/tg-close-tool: the name check, the allow list, routing of .py and .sh
       tools and exit code passthrough
Ticket: TG-21 (B-03)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

REFUSED = 2


class Dispatch(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)

    def test_refuses_bad_names(self) -> None:
        bad = ("", "Close_Rules", "close-rules", "close_rules1", "_common", "../close_rules", "/bin/ls",
               "close_rules.py", "close rules", "a/b", "..", "%", "close_rules;ls")
        for name in bad:
            result = self.fake.dispatch(name)
            self.assertEqual(result.returncode, REFUSED, repr(name))

    def test_refuses_name_not_on_allow_list(self) -> None:
        result = self.fake.dispatch("session")
        self.assertEqual(result.returncode, REFUSED)
        self.assertIn("unknown tool", result.stderr)

    def test_refuses_allowed_name_with_no_file(self) -> None:
        for name in ("close_outcome", "tracker_close"):
            if os.path.exists(os.path.join(helpers.CLOSE_DIR, name + ".py")):
                continue
            result = self.fake.dispatch(name)
            self.assertEqual(result.returncode, REFUSED)
            self.assertIn("no such tool file", result.stderr)

    def test_routes_py_tool_and_passes_stdout(self) -> None:
        self.fake.dispatch("close_rules", "set", "ZZ", "tracker_comment", "auto")
        result = self.fake.dispatch("close_rules", "get", "ZZ", "tracker_comment")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "auto"))

    def test_passes_exit_codes(self) -> None:
        self.assertEqual(self.fake.dispatch("close_rules", "set", "ZZ", "tracker_comment", "maybe").returncode, 1)
        self.assertEqual(self.fake.dispatch("close_rules", "get", "ZZ").returncode, 2)

    def test_routes_sh_tool(self) -> None:
        result = self.fake.dispatch("worktree_sweep", "--no-such-option")
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("refused", result.stderr)
        root = self.fake.dispatch("worktree_sweep", "--root", os.path.join(self.fake.top, "missing"))
        self.assertEqual(root.returncode, 2)

    def test_sweep_through_dispatcher_on_empty_root(self) -> None:
        result = self.fake.dispatch("worktree_sweep", "--root", self.fake.roots)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_retire_route_passes_arguments_and_exit_code(self) -> None:
        tree = os.path.join(self.fake.vault, "ticket")
        os.makedirs(tree)
        base = ("retire", "--ticket", "ZZ-1", "--terminal-status", "SHIPPED 2026-12-31",
                "--close-date", "2026-12-31", "--outcome-sentence", "Done.")
        empty = self.fake.dispatch(*base, "--tree", tree)
        self.assertEqual(empty.returncode, 0, empty.stdout + empty.stderr)
        self.assertIn("No session logs found for ZZ-1", empty.stdout)
        with open(os.path.join(tree, "ZZ-1-session-2026-12-30.md"), "w", encoding="utf-8") as handle:
            handle.write("log\n")
        moved = self.fake.dispatch(*base, "--tree", tree)
        self.assertEqual(moved.returncode, 0, moved.stdout + moved.stderr)
        self.assertIn("Retired 1 session log(s)", moved.stdout)
        self.assertTrue(os.path.exists(os.path.join(tree, "archive", "ZZ-1-session-2026-12-30.md")))
        self.assertEqual(self.fake.dispatch("retire", "--ticket", "ZZ-1").returncode, 2)

    def test_retire_refuses_a_tree_outside_the_vault(self) -> None:
        outside = os.path.join(self.fake.top, "elsewhere")
        os.makedirs(outside)
        log = os.path.join(outside, "ZZ-1-session-2026-12-30.md")
        with open(log, "w", encoding="utf-8") as handle:
            handle.write("log\n")
        base = ("retire", "--ticket", "ZZ-1", "--terminal-status", "SHIPPED 2026-12-31",
                "--close-date", "2026-12-31", "--outcome-sentence", "Done.")
        link = os.path.join(self.fake.vault, "link")
        os.symlink(outside, link)
        for tree in (outside, self.fake.vault, link, os.path.join(self.fake.vault, "..", "elsewhere")):
            for form in (("--tree", tree), ("--tree=" + tree,)):
                result = self.fake.dispatch(*base, *form)
                self.assertEqual(result.returncode, 2, (form, result.stdout))
                self.assertIn("tree is outside the vault", result.stdout)
        self.assertTrue(os.path.exists(log))


if __name__ == "__main__":
    unittest.main()
