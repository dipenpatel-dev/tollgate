"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/session_log.py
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
import session_log  # noqa: E402

PREAMBLE = "# Session log\n\n"


def entry(number: int, body: str = "Done: x") -> str:
    return "## 2026-12-%02d 10:00 UTC - title %d\n%s\n" % (number, number, body)


class SessionLog(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        from core import paths
        landing = os.path.join(self.fake.vault, paths.folder_name("landing", self.fake.env))
        os.makedirs(landing)
        self.log = os.path.join(landing, "session-log.md")

    def _append(self, text: str):
        source = os.path.join(self.fake.top, "entry.md")
        with open(source, "w", encoding="utf-8") as handle:
            handle.write(text)
        return self.fake.script("session_log", "append", "--entry-file", source)

    def _read(self) -> str:
        with open(self.log, encoding="utf-8") as handle:
            return handle.read()

    def _seed(self, count: int) -> None:
        text = PREAMBLE + "\n".join(entry(n) for n in range(count, 0, -1))
        with open(self.log, "w", encoding="utf-8") as handle:
            handle.write(text)

    def test_twenty_first_entry_removes_oldest(self) -> None:
        self._seed(20)
        done = self._append(entry(21))
        self.assertEqual(done.returncode, 0, done.stdout)
        body = self._read()
        _, entries = session_log.split_log(body)
        self.assertEqual(len(entries), 20)
        self.assertTrue(entries[0].startswith("## 2026-12-21"))
        self.assertNotIn("title 1\n", body)
        self.assertTrue(body.startswith(PREAMBLE))

    def test_existing_entry_not_duplicated(self) -> None:
        self._seed(3)
        before = self._read()
        done = self._append(entry(3))
        self.assertEqual(done.stdout.strip(), "log unchanged")
        self.assertEqual(self._read(), before)
        self.assertEqual(self._append(entry(3)).stdout.strip(), "log unchanged")

    def test_same_header_new_body_replaces(self) -> None:
        self._seed(3)
        done = self._append(entry(2, "Done: rewritten"))
        self.assertEqual(done.stdout.strip(), "log replaced")
        body = self._read()
        self.assertEqual(body.count("title 2"), 1)
        self.assertIn("rewritten", body)

    def test_cap_alone_and_missing_log(self) -> None:
        self.assertEqual(self.fake.script("session_log", "cap").returncode, 0)
        self.assertFalse(os.path.exists(self.log))
        self._seed(25)
        self.assertEqual(self.fake.script("session_log", "cap").stdout.strip(), "log capped")
        _, entries = session_log.split_log(self._read())
        self.assertEqual(len(entries), 20)
        self.assertTrue(entries[-1].startswith("## 2026-12-06"))

    def test_new_log_created_and_bad_entry(self) -> None:
        self.assertEqual(self._append(entry(1)).stdout.strip(), "log appended")
        self.assertEqual(self._append("no header here\n").returncode, 1)
        self.assertEqual(self.fake.script("session_log", "bogus").returncode, 2)

    def test_cap_entries_function(self) -> None:
        text = PREAMBLE + "\n".join(entry(n) for n in range(30, 0, -1))
        _, entries = session_log.split_log(session_log.cap_entries(text))
        self.assertEqual(len(entries), session_log.MAX_ENTRIES)
        _, few = session_log.split_log(session_log.cap_entries(text, keep=3))
        self.assertEqual(len(few), 3)


if __name__ == "__main__":
    unittest.main()
