"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: every argparse script in scripts/close/ refuses an abbreviated option (exit 2), and the retire
       guard checks the values that the retire script really uses
Ticket: TG-21 (QA round 2, R2-1)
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

USAGE = 2
KEY = "ZZ-1"
DAY = "2026-12-31"


class Abbreviations(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        self.work = os.path.join(self.fake.top, "work")
        os.makedirs(self.work)

    def ticket_state(self) -> str:
        from core import paths
        folder = os.path.join(self.fake.vault, paths.folder_name("tickets", self.fake.env), KEY)
        os.makedirs(folder)
        path = os.path.join(folder, "%s-state.md" % KEY)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("---\nticket_id: %s\nstatus: SPEC_APPROVED\n---\nStatus: SPEC_APPROVED\n" % KEY)
        return path

    def test_close_evidence_refuses_an_abbreviated_option(self) -> None:
        done = self.fake.script("close_evidence", KEY, "--wor", "ticket", "--cwd", self.work)
        self.assertEqual(done.returncode, USAGE, done.stdout)

    def test_state_close_refuses_an_abbreviated_option(self) -> None:
        path = self.ticket_state()
        with open(path, encoding="utf-8") as handle:
            before = handle.read()
        done = self.fake.script("state_close", KEY, "--termin", "SHIPPED", "--date", DAY)
        self.assertEqual(done.returncode, USAGE, done.stdout)
        with open(path, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), before)

    def test_tracker_close_refuses_an_abbreviated_option(self) -> None:
        self.ticket_state()
        done = self.fake.script("tracker_close", KEY, "--outc", "Done.")
        self.assertEqual(done.returncode, USAGE, done.stdout)

    def test_vault_commit_refuses_an_abbreviated_option(self) -> None:
        self.assertEqual(self.fake.script("vault_commit", "--ke", KEY).returncode, USAGE)
        self.assertEqual(self.fake.script("vault_commit", "--key", KEY, "--swe").returncode, USAGE)

    def test_retire_refuses_an_abbreviated_tree_and_moves_nothing(self) -> None:
        outside = os.path.join(self.fake.top, "elsewhere")
        os.makedirs(outside)
        log = os.path.join(outside, "%s-session-2026-12-30.md" % KEY)
        with open(log, "w", encoding="utf-8") as handle:
            handle.write("log\n")
        base = ("--ticket", KEY, "--terminal-status", "SHIPPED " + DAY, "--close-date", DAY,
                "--outcome-sentence", "Done.")
        for flag in ("--tr", "--tre"):
            for form in ((flag, outside), (flag + "=" + outside,)):
                done = self.fake.script("retire", *base, *form)
                self.assertEqual(done.returncode, USAGE, (form, done.stdout))
        self.assertTrue(os.path.exists(log))
        self.assertFalse(os.path.exists(os.path.join(outside, "archive")))

    def test_retire_abbreviated_other_options_are_refused_too(self) -> None:
        tree = os.path.join(self.fake.vault, "t")
        os.makedirs(tree)
        done = self.fake.script("retire", "--tick", KEY, "--terminal-status", "SHIPPED " + DAY,
                                "--close-date", DAY, "--outcome-sentence", "Done.", "--tree", tree)
        self.assertEqual(done.returncode, USAGE, done.stdout)


if __name__ == "__main__":
    unittest.main()
