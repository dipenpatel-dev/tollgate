"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/close_scan.py
Ticket: TG-21 (B-06)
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

sys.path.insert(0, helpers.CLOSE_DIR)
import close_scan  # noqa: E402

FAKE_TOKEN = "xoxb-" + "123456789012" + "-" + "abcdefghij"  # built at run time, never printed
FAKE_MRN = "MRN" + "4455667"


class CloseScan(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)

    def _write(self, name: str, text: str) -> str:
        path = os.path.join(self.fake.top, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def test_patient_word_is_not_flagged(self) -> None:
        path = self._write("a.md", "the patient flow\nPatient intake notes\n")
        done = self.fake.script("close_scan", path)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertEqual(done.stdout, "")

    def test_token_and_mrn_flagged_without_text(self) -> None:
        path = self._write("b.md", "ok line\ntoken %s here\nid %s done\n" % (FAKE_TOKEN, FAKE_MRN))
        done = self.fake.script("close_scan", path)
        self.assertEqual(done.returncode, 1)
        lines = done.stdout.splitlines()
        self.assertTrue(any(line.startswith(path + ":2 ") for line in lines), lines)
        self.assertTrue(any(line.startswith(path + ":3 ") for line in lines), lines)
        self.assertEqual(sum(1 for line in lines if ":1 " in line), 0)
        for secret in (FAKE_TOKEN, FAKE_MRN, FAKE_MRN[3:], "xoxb"):
            self.assertNotIn(secret, done.stdout)
            self.assertNotIn(secret, done.stderr)
        with open(path, encoding="utf-8") as handle:
            self.assertIn(FAKE_TOKEN, handle.read())  # the scan did not rewrite the file

    def test_extra_patterns_alone(self) -> None:
        hits = [name for name, pattern in close_scan.EXTRA_PATTERNS if pattern.search("x " + FAKE_TOKEN)]
        self.assertEqual(hits, ["SLACK_TOKEN"])
        hits = [name for name, pattern in close_scan.EXTRA_PATTERNS if pattern.search("a " + FAKE_MRN)]
        self.assertEqual(hits, ["MRN"])
        self.assertFalse(any(p.search("xxMRN1234567x") for _, p in close_scan.EXTRA_PATTERNS))

    def test_scan_file_returns_findings(self) -> None:
        path = self._write("c.md", "fine\n" + FAKE_MRN + "\n")
        findings = close_scan.scan_file(close_scan.Path(path))
        self.assertEqual([item.line for item in findings], [2])

    def test_unreadable_and_no_args(self) -> None:
        done = self.fake.script("close_scan", os.path.join(self.fake.top, "missing.md"))
        self.assertEqual(done.returncode, 1)
        self.assertIn("unreadable", done.stdout)
        self.assertEqual(self.fake.script("close_scan").returncode, 2)

    def test_clean_file_exit_zero(self) -> None:
        path = self._write("d.md", "# Notes\nNothing here.\n")
        self.assertEqual(self.fake.script("close_scan", path).returncode, 0)


if __name__ == "__main__":
    unittest.main()
