"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/_common.py and session_record.py
Ticket: TG-21 (B-03)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, helpers.CLOSE_DIR)
import _common  # noqa: E402
import session_record  # noqa: E402


class SessionRecord(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        patcher = mock.patch.dict(os.environ, self.fake.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_id_pattern(self) -> None:
        for good in ("a", "A_b-9", "x" * 64):
            self.assertTrue(_common.valid_session_id(good), good)
        for bad in ("", "x" * 65, "a b", "a/b", "..", "a.b", "a\n", None, 5):
            self.assertFalse(_common.valid_session_id(bad), repr(bad))

    def test_missing_record_reads_none(self) -> None:
        self.assertIsNone(session_record.read("abc"))
        self.assertIsNone(session_record.read("../abc"))

    def test_first_write_wins(self) -> None:
        self.assertTrue(session_record.write_new("abc", "/first"))
        self.assertFalse(session_record.write_new("abc", "/second"))
        record = session_record.read("abc")
        self.assertEqual(record["cwd"], "/first")
        self.assertEqual(record["session_id"], "abc")
        self.assertIsInstance(record["started"], int)

    def test_bad_id_raises_and_writes_nothing(self) -> None:
        with self.assertRaises(ValueError):
            session_record.write_new("../x", "/c")
        self.assertFalse(os.path.exists(os.path.join(self.fake.state, "close")))

    def test_no_temp_file_left(self) -> None:
        session_record.write_new("abc", "/c")
        session_record.write_new("abc", "/c")
        folder = os.path.join(self.fake.state, "close", session_record.SESSIONS_DIR_NAME)
        self.assertEqual(os.listdir(folder), ["abc.json"])

    def test_corrupt_record_reads_none(self) -> None:
        session_record.write_new("abc", "/c")
        path = os.path.join(self.fake.state, "close", session_record.SESSIONS_DIR_NAME, "abc.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("[1]")
        self.assertIsNone(session_record.read("abc"))

    def test_write_atomic_replaces_whole_file(self) -> None:
        target = os.path.join(self.fake.top, "deep", "f.txt")
        _common.write_atomic(_common.Path(target), "one")
        _common.write_atomic(_common.Path(target), "two")
        with open(target, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "two")
        self.assertEqual(os.listdir(os.path.dirname(target)), ["f.txt"])

    def test_cli_exit_codes(self) -> None:
        self.assertEqual(self.fake.script("session_record", "read", "abc").returncode, 1)
        self.assertEqual(self.fake.script("session_record", "write-new", "abc", "/c").returncode, 0)
        self.assertEqual(self.fake.script("session_record", "write-new", "abc", "/c").returncode, 1)
        self.assertEqual(self.fake.script("session_record", "read", "abc").returncode, 0)
        self.assertEqual(self.fake.script("session_record", "write-new", "a b", "/c").returncode, 2)
        self.assertEqual(self.fake.script("session_record").returncode, 2)


if __name__ == "__main__":
    unittest.main()
