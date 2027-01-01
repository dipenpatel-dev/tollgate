"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/close_rules.py (AC-07, VS-06 rule half)
Ticket: TG-21 (B-03)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import json
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

OK, REFUSED, USAGE = 0, 1, 2


class CloseRules(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)

    def run_rules(self, *args: str):
        return self.fake.script("close_rules", *args)

    def test_set_then_get(self) -> None:
        self.assertEqual(self.run_rules("set", "ZZ", "tracker_comment", "auto").returncode, OK)
        result = self.run_rules("get", "ZZ", "tracker_comment")
        self.assertEqual((result.returncode, result.stdout.strip()), (OK, "auto"))

    def test_missing_rule_prints_none(self) -> None:
        result = self.run_rules("get", "ZZ", "tracker_status")
        self.assertEqual((result.returncode, result.stdout.strip()), (OK, "none"))
        self.assertFalse(os.path.exists(self.fake.rules_file()))

    def test_prefix_is_upper_cased(self) -> None:
        self.run_rules("set", "zz", "tracker_status", "draft")
        self.assertEqual(self.run_rules("get", "ZZ", "tracker_status").stdout.strip(), "draft")

    def test_vault_push_rule(self) -> None:
        self.assertEqual(self.run_rules("get-vault", "push").stdout.strip(), "none")
        self.run_rules("set-vault", "push", "auto")
        self.assertEqual(self.run_rules("get-vault", "push").stdout.strip(), "auto")

    def test_list_shows_every_rule(self) -> None:
        self.run_rules("set", "ZZ", "tracker_comment", "draft")
        self.run_rules("set-vault", "push", "auto")
        lines = self.run_rules("list").stdout.splitlines()
        self.assertEqual(lines, ["ZZ tracker_comment draft", "vault push auto"])

    def test_list_empty_prints_none(self) -> None:
        self.assertEqual(self.run_rules("list").stdout.strip(), "none")

    def test_unknown_value_refused_and_nothing_written(self) -> None:
        result = self.run_rules("set", "ZZ", "tracker_comment", "maybe")
        self.assertEqual((result.returncode, result.stdout.strip()), (REFUSED, "unknown value"))
        self.assertFalse(os.path.exists(self.fake.rules_file()))

    def test_unknown_key_refused(self) -> None:
        result = self.run_rules("set", "ZZ", "push", "auto")
        self.assertEqual((result.returncode, result.stdout.strip()), (REFUSED, "unknown key"))

    def test_non_letter_prefix_refused(self) -> None:
        for bad in ("T1", "T-1", "", "Z Z"):
            result = self.run_rules("set", bad, "tracker_comment", "auto")
            self.assertEqual((result.returncode, result.stdout.strip()), (REFUSED, "bad prefix"), bad)
        self.assertFalse(os.path.exists(self.fake.rules_file()))

    def test_corrupt_file_refused_and_not_overwritten(self) -> None:
        os.makedirs(os.path.dirname(self.fake.rules_file()))
        for text in ("{not json", json.dumps({"prefixes": {"ZZ": {"tracker_comment": "maybe"}}}),
                     json.dumps({"extra": 1}), json.dumps([1])):
            with open(self.fake.rules_file(), "w", encoding="utf-8") as handle:
                handle.write(text)
            for args in (("get", "ZZ", "tracker_comment"), ("set", "ZZ", "tracker_comment", "auto"), ("list",)):
                result = self.run_rules(*args)
                self.assertEqual((result.returncode, result.stdout.strip()), (REFUSED, "corrupt rules file"))
            with open(self.fake.rules_file(), encoding="utf-8") as handle:
                self.assertEqual(handle.read(), text)

    def test_idempotent_set_leaves_file_untouched(self) -> None:
        self.run_rules("set", "ZZ", "tracker_comment", "auto")
        before = os.stat(self.fake.rules_file()).st_mtime_ns
        self.run_rules("set", "ZZ", "tracker_comment", "auto")
        self.assertEqual(os.stat(self.fake.rules_file()).st_mtime_ns, before)

    def test_file_shape_and_no_temp_left(self) -> None:
        self.run_rules("set", "ZZ", "tracker_comment", "auto")
        self.run_rules("set-vault", "push", "draft")
        with open(self.fake.rules_file(), encoding="utf-8") as handle:
            data = json.load(handle)
        self.assertEqual(data, {"prefixes": {"ZZ": {"tracker_comment": "auto"}}, "vault": {"push": "draft"}})
        self.assertEqual(os.listdir(os.path.dirname(self.fake.rules_file())), ["close-rules.json"])

    def test_second_close_does_not_ask(self) -> None:
        """The close asks only when `get` prints none. After a set, get returns the stored value."""
        self.assertEqual(self.run_rules("get", "ZZ", "tracker_comment").stdout.strip(), "none")
        self.run_rules("set", "ZZ", "tracker_comment", "draft")
        for _ in range(2):
            self.assertEqual(self.run_rules("get", "ZZ", "tracker_comment").stdout.strip(), "draft")

    def test_not_set_up_exits_2(self) -> None:
        env = {k: v for k, v in self.fake.env.items() if k != "TOLLGATE_STATE_DIR"}
        result = self.fake.script("close_rules", "get", "ZZ", "tracker_comment", env=env)
        self.assertEqual((result.returncode, result.stdout.strip()), (USAGE, "not set up"))

    def test_bad_arguments_exit_2(self) -> None:
        self.assertEqual(self.run_rules().returncode, USAGE)
        self.assertEqual(self.run_rules("get", "ZZ").returncode, USAGE)
        self.assertEqual(self.run_rules("frobnicate").returncode, USAGE)

    def test_root_set_and_get(self) -> None:
        self.assertEqual(self.run_rules("root", "get", "worktrees").stdout.strip(), "none")
        self.assertEqual(self.run_rules("root", "set", "worktrees", self.fake.roots).returncode, OK)
        self.assertEqual(self.run_rules("root", "get", "worktrees").stdout.strip(), self.fake.roots)
        with open(self.fake.paths_file, encoding="utf-8") as handle:
            self.assertIn("# fake paths file", handle.read())

    def test_root_refuses_other_name_and_bad_folder(self) -> None:
        self.assertEqual(self.run_rules("root", "set", "state", self.fake.roots).returncode, REFUSED)
        self.assertEqual(self.run_rules("root", "set", "scratch", os.path.join(self.fake.top, "nope")).returncode, REFUSED)
        self.assertEqual(self.run_rules("root", "get", "state").returncode, USAGE)

    def test_root_set_refuses_dangerous_folders(self) -> None:
        parent = os.path.dirname(self.fake.vault)
        home = os.path.join(self.fake.top, "home")
        os.makedirs(home)
        cases = (("/", "filesystem root"), (home, "home folder"),
                 (self.fake.vault, "vault"), (parent, "vault"))
        self.fake.env["HOME"] = home
        for target, label in cases:
            for name in ("worktrees", "scratch"):
                result = self.run_rules("root", "set", name, target)
                self.assertEqual(result.returncode, REFUSED, (target, result.stdout))
                self.assertIn(label, result.stdout)
        with open(self.fake.paths_file, encoding="utf-8") as handle:
            self.assertNotIn("scratch:", handle.read())
        self.assertEqual(self.run_rules("root", "set", "scratch", self.fake.roots).returncode, OK)

    def test_root_set_refuses_a_folder_inside_the_vault(self) -> None:
        inside = os.path.join(self.fake.vault, "02-tickets")
        os.makedirs(inside)
        for name in ("worktrees", "scratch"):
            result = self.run_rules("root", "set", name, inside)
            self.assertEqual(result.returncode, REFUSED, result.stdout)
            self.assertIn("inside the vault", result.stdout)

    def test_root_set_refuses_a_case_variant_of_home(self) -> None:
        home = os.path.join(self.fake.top, "Home")
        os.makedirs(home)
        variant = os.path.join(self.fake.top, "hOME")
        if not os.path.exists(variant):
            self.skipTest("case sensitive filesystem")
        self.fake.env["HOME"] = home
        result = self.run_rules("root", "set", "scratch", variant)
        self.assertEqual(result.returncode, REFUSED, result.stdout)
        self.assertIn("home folder", result.stdout)

    def test_root_set_refuses_a_case_variant_of_the_vault_parent(self) -> None:
        variant = os.path.join(self.fake.top, "VAULT")
        if not os.path.exists(variant):
            self.skipTest("case sensitive filesystem")
        result = self.run_rules("root", "set", "scratch", variant)
        self.assertEqual(result.returncode, REFUSED, result.stdout)


if __name__ == "__main__":
    unittest.main()
