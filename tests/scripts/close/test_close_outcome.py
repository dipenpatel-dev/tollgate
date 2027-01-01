"""Tests for close_outcome (TG-21 B-12).

Author: Dipen Patel (dipenpatel-dev)
Date:
Purpose: Prove the four outcome checks print one pass or fail line each, that four fixtures each
break exactly one check, that a missing baseline fails with "no baseline", and that no file text
reaches the output. Fake vault in a scratch folder only.

Run: bash tests/scripts/close/run.sh
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import CLOSE_DIR, REPO, FakeEnv  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "scripts"))
from core.paths import folder_name  # noqa: E402

KEY = "ZZ-1"
SESSION = "sess-1"
BASELINE = 5
MARKER = "CANARY-LINE-TEXT"
STATE = "---\nticket_id: ZZ-1\nstatus: SHIPPED\nterminal_status: SHIPPED 2026-12-31\n---\n# ZZ-1 state\nStatus: SHIPPED\n" + MARKER + "\n"
SHIPPED = "# ZZ-1 shipped\n\n## What shipped\n\nOne thing.\n"
CLEAN_OUT = ("pass 1 status set\npass 2 shipped record found\npass 3 no live session logs\n"
             "pass 4 dead links 5 to 5\n")


class CloseOutcomeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeEnv()
        self.addCleanup(self.fake.close)
        self.folder = Path(self.fake.vault) / folder_name("tickets") / KEY
        self.folder.mkdir(parents=True)
        self.work = Path(self.fake.top) / "work"
        self.work.mkdir()
        self.folder.joinpath(f"{KEY}-state.md").write_text(STATE, encoding="utf-8")
        shipped = self.folder / "shipped"
        shipped.mkdir()
        shipped.joinpath(f"{KEY}-shipped.md").write_text(SHIPPED, encoding="utf-8")
        self.set_dead_links(BASELINE)
        self.write_record(BASELINE)

    def set_dead_links(self, count: int) -> None:
        text = "".join("[[missing-target-%d]]\n" % number for number in range(count))
        Path(self.fake.vault, "notes.md").write_text(text, encoding="utf-8")

    def write_record(self, baseline: int | None) -> None:
        sessions = Path(self.fake.state) / "close" / "sessions"
        sessions.mkdir(parents=True, exist_ok=True)
        record = {"session_id": SESSION, "cwd": str(self.work), "dead_links": baseline}
        sessions.joinpath(SESSION + ".json").write_text(json.dumps(record), encoding="utf-8")

    def run_close(self, session: str | None = SESSION, key: str = KEY) -> subprocess.CompletedProcess:
        env = dict(self.fake.env)
        if session is not None:
            env["TG_SESSION_ID"] = session
        return subprocess.run([sys.executable, "-B", os.path.join(CLOSE_DIR, "close_outcome.py"), key],
                              capture_output=True, text=True, env=env, cwd=str(self.work))

    def assert_one_fail(self, done: subprocess.CompletedProcess, number: int, text: str) -> None:
        self.assertEqual(done.returncode, 1, done.stderr)
        lines = done.stdout.splitlines()
        fails = [line for line in lines if line.startswith("fail ")]
        self.assertEqual(fails, ["fail %d %s" % (number, text)])
        self.assertEqual(len(lines), 4)
        self.assertEqual(sum(1 for line in lines if line.startswith("pass ")), 3)
        self.assertEqual(done.stderr, "")

    def test_clean_fixture_prints_four_passes(self) -> None:
        done = self.run_close()
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, CLEAN_OUT, ""))

    def test_no_file_text_in_output(self) -> None:
        self.assertNotIn(MARKER, self.run_close().stdout)

    def test_check_1_terminal_status_missing_fails_alone(self) -> None:
        text = STATE.replace("terminal_status: SHIPPED 2026-12-31\n", "")
        self.folder.joinpath(f"{KEY}-state.md").write_text(text, encoding="utf-8")
        self.assert_one_fail(self.run_close(), 1, "status not set")

    def test_check_1_body_status_disagreeing_fails_alone(self) -> None:
        text = STATE.replace("\nStatus: SHIPPED", "\nStatus: SPEC_APPROVED")
        self.folder.joinpath(f"{KEY}-state.md").write_text(text, encoding="utf-8")
        self.assert_one_fail(self.run_close(), 1, "body Status line disagrees")

    def test_check_2_shipped_record_missing_fails_alone(self) -> None:
        self.folder.joinpath("shipped", f"{KEY}-shipped.md").unlink()
        self.assert_one_fail(self.run_close(), 2, "shipped record missing")

    def test_check_3_live_session_log_fails_alone(self) -> None:
        self.folder.joinpath(f"{KEY}-session-2026-12-31.md").write_text("log\n", encoding="utf-8")
        self.assert_one_fail(self.run_close(), 3, "live session logs remain: 1")

    def test_check_3_log_in_specs_tree_fails_alone(self) -> None:
        tree = Path(self.fake.vault) / folder_name("knowledge") / "specs" / KEY
        tree.mkdir(parents=True)
        tree.joinpath(f"{KEY}-session-2026-12-30.md").write_text("log\n", encoding="utf-8")
        self.assert_one_fail(self.run_close(), 3, "live session logs remain: 1")

    def test_archived_log_is_not_live(self) -> None:
        archive = self.folder / "archive"
        archive.mkdir()
        archive.joinpath(f"{KEY}-session-2026-12-31.md").write_text("log\n", encoding="utf-8")
        self.assertEqual(self.run_close().stdout, CLEAN_OUT)

    def test_check_4_dead_links_rose_fails_alone(self) -> None:
        self.set_dead_links(7)
        self.assert_one_fail(self.run_close(), 4, "dead links rose from 5 to 7")

    def test_check_4_no_baseline_file_fails_alone(self) -> None:
        self.assert_one_fail(self.run_close(session="other-id"), 4, "no baseline")

    def test_check_4_no_session_id_fails_alone(self) -> None:
        self.assert_one_fail(self.run_close(session=None), 4, "no baseline")

    def test_check_4_null_baseline_fails_alone(self) -> None:
        self.write_record(None)
        self.assert_one_fail(self.run_close(), 4, "no baseline")

    def test_missing_ticket_folder_exits_2(self) -> None:
        done = self.run_close(key="ZZ-9")
        self.assertEqual((done.returncode, done.stdout), (2, "ticket folder not found\n"))

    def test_bad_arguments_exit_2(self) -> None:
        done = subprocess.run([sys.executable, "-B", os.path.join(CLOSE_DIR, "close_outcome.py")],
                              capture_output=True, text=True, env=self.fake.env)
        self.assertEqual(done.returncode, 2)

    def test_exception_in_one_check_becomes_its_fail_line(self) -> None:
        sys.path.insert(0, CLOSE_DIR)
        import close_outcome
        results = close_outcome.run_checks(Path("/nonexistent/x"), KEY, Path("/nonexistent/k"), "")
        self.assertEqual([result.ok for result in results], [False, False, True, False])


if __name__ == "__main__":
    unittest.main()
