"""Tests for state_close (TG-21 B-05).

Author: Dipen Patel (dipenpatel-dev)
Date:
Purpose: Prove the terminal write sets front matter status, terminal_status and the body Status
line in one atomic write, is idempotent, refuses bad input without writing, and produces a file
that ticket_state_check and the gate rules accept. Fake vault in a scratch folder only.

Run: bash tests/scripts/close/run.sh
"""
from __future__ import annotations

import hashlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import REPO, FakeEnv  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "hooks"))
sys.path.insert(0, os.path.join(REPO, "scripts", "state"))
sys.path.insert(0, os.path.join(REPO, "scripts", "close"))

from core.paths import folder_name  # noqa: E402
import gate_rules  # noqa: E402
import state_close  # noqa: E402
import ticket_state_check  # noqa: E402

KEY = "ZZ-1"
DATE = "2026-12-31"


def state_text(front_extra: str = "", body: str = "# ZZ-1 state\nStatus: SPEC_APPROVED\n") -> str:
    return "---\nticket_id: ZZ-1\nstatus: SPEC_APPROVED\n" + front_extra + "---\n" + body


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class StateCloseTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeEnv()
        self.addCleanup(self.fake.close)
        self.folder = Path(self.fake.vault) / folder_name("tickets") / KEY
        self.folder.mkdir(parents=True)
        self.path = self.folder / f"{KEY}-state.md"

    def put(self, text: str) -> None:
        self.path.write_text(text, encoding="utf-8")

    def run_cli(self, word: str, date: str = DATE):
        return self.fake.script("state_close", KEY, "--terminal", word, "--date", date)

    def test_sets_all_three_places_and_a_second_run_is_byte_identical(self) -> None:
        self.put(state_text())
        done = self.run_cli("shipped")
        self.assertEqual((done.returncode, done.stdout), (0, f"terminal written: SHIPPED {DATE}\n"))
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("status: SHIPPED\n", text)
        self.assertIn(f"terminal_status: SHIPPED {DATE}\n", text)
        self.assertIn("\nStatus: SHIPPED\n", text)
        self.assertNotIn("SPEC_APPROVED", text)
        first = digest(self.path)
        again = self.run_cli("SHIPPED", "2027-01-02")
        self.assertEqual((again.returncode, again.stdout), (0, f"terminal already set: SHIPPED {DATE}\n"))
        self.assertEqual(digest(self.path), first)

    def test_the_written_file_passes_the_state_check_and_the_gate_reader(self) -> None:
        for word in ("SHIPPED", "CLOSED", "ABANDONED"):
            self.put(state_text())
            self.assertEqual(self.run_cli(word).returncode, 0)
            self.assertEqual(ticket_state_check.check_ticket(self.folder, KEY), [])
            result = gate_rules.read_status(self.path.read_bytes())
            self.assertEqual((result.ok, result.value), (True, word))
            self.assertFalse(gate_rules.check_arch("Status: APPROVED\n", self.path.read_bytes()).ok)

    def test_null_and_empty_terminal_status_are_treated_as_absent(self) -> None:
        for form in ("terminal_status: null\n", "terminal_status: ~\n", "terminal_status:\n"):
            self.put(state_text(front_extra=form))
            self.assertEqual(self.run_cli("CLOSED").returncode, 0)
            text = self.path.read_text(encoding="utf-8")
            self.assertEqual(text.count("terminal_status:"), 1)
            self.assertIn(f"terminal_status: CLOSED {DATE}\n", text)

    def test_a_missing_body_status_line_is_inserted_after_the_first_heading(self) -> None:
        self.put(state_text(body="# ZZ-1 state\n\nNotes here.\n"))
        self.assertEqual(self.run_cli("ABANDONED").returncode, 0)
        lines = self.path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines[lines.index("# ZZ-1 state") + 1], "Status: ABANDONED")
        self.assertEqual(ticket_state_check.check_ticket(self.folder, KEY), [])

    def test_a_status_line_inside_a_code_fence_is_left_alone(self) -> None:
        body = "# ZZ-1 state\nStatus: SPEC_APPROVED\n```\nStatus: SPEC_APPROVED\n```\n"
        self.put(state_text(body=body))
        self.assertEqual(self.run_cli("SHIPPED").returncode, 0)
        text = self.path.read_text(encoding="utf-8")
        self.assertIn("```\nStatus: SPEC_APPROVED\n```", text)
        self.assertEqual(gate_rules.read_status(text).value, "SHIPPED")

    def test_two_invalid_words_write_nothing(self) -> None:
        self.put(state_text())
        before = digest(self.path)
        for word in ("DONE", "SUPERSEDED", "CANCELLED", "", "SHIPPED CLOSED"):
            done = self.run_cli(word)
            self.assertEqual((done.returncode, done.stdout), (1, "invalid terminal word\n"))
            self.assertEqual(digest(self.path), before)

    def test_a_bad_date_writes_nothing(self) -> None:
        self.put(state_text())
        before = digest(self.path)
        for date in ("2026-1-5", "20261231", "2026-13-45", "today"):
            self.assertEqual(self.run_cli("SHIPPED", date).returncode, 1)
        self.assertEqual(digest(self.path), before)

    def test_two_different_status_lines_are_refused_and_nothing_is_written(self) -> None:
        self.put(state_text(body="# t\nStatus: SPEC_APPROVED\nStatus: IN_DEV\n"))
        before = digest(self.path)
        done = self.run_cli("SHIPPED")
        self.assertEqual((done.returncode, done.stdout), (1, "bad status lines\n"))
        self.assertEqual(digest(self.path), before)

    def test_a_file_without_front_matter_is_refused(self) -> None:
        self.put("# t\nStatus: SPEC_APPROVED\n")
        before = digest(self.path)
        self.assertEqual(self.run_cli("SHIPPED").returncode, 1)
        self.assertEqual(digest(self.path), before)

    def test_a_missing_state_file_exits_2(self) -> None:
        done = self.run_cli("SHIPPED")
        self.assertEqual((done.returncode, done.stdout), (2, "no state file\n"))
        other = self.fake.script("state_close", "ZZ-9", "--terminal", "SHIPPED", "--date", DATE)
        self.assertEqual((other.returncode, other.stdout), (2, "no state file\n"))

    def test_bad_arguments_exit_2_and_a_bad_key_is_refused(self) -> None:
        self.assertEqual(self.fake.script("state_close", KEY).returncode, 2)
        bad = self.fake.script("state_close", "../x", "--terminal", "SHIPPED", "--date", DATE)
        self.assertEqual(bad.returncode, 2)

    def test_no_state_folder_is_not_set_up(self) -> None:
        env = dict(self.fake.env)
        env.pop("TOLLGATE_KNOWLEDGE")
        env["TOLLGATE_PATHS"] = os.path.join(self.fake.top, "missing-paths.txt")
        done = self.fake.script("state_close", KEY, "--terminal", "SHIPPED", "--date", DATE, env=env)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stderr, "")

    def test_crlf_files_keep_their_line_endings(self) -> None:
        self.path.write_bytes(state_text().replace("\n", "\r\n").encode())
        self.assertEqual(self.run_cli("SHIPPED").returncode, 0)
        data = self.path.read_bytes()
        self.assertNotIn(b"\n", data.replace(b"\r\n", b""))
        self.assertTrue(gate_rules.read_status(data).ok)

    def test_a_recorded_legacy_word_is_idempotent_even_with_a_word_that_would_be_refused(self) -> None:
        self.put(state_text("terminal_status: SUPERSEDED 2026-12-01\n"))
        before = digest(self.path)
        done = self.run_cli("whatever")
        self.assertEqual((done.returncode, done.stdout), (0, "terminal already set: SUPERSEDED 2026-12-01\n"))
        self.assertEqual(digest(self.path), before)

    def test_a_missing_status_line_in_a_crlf_file_is_inserted_with_crlf(self) -> None:
        text = "---\r\nticket_id: ZZ-1\r\nstatus: SPEC_APPROVED\r\n---\r\n# ZZ-1 state\r\nbody\r\n"
        self.path.write_bytes(text.encode("utf-8"))
        self.assertEqual(self.run_cli("SHIPPED").returncode, 0)
        raw = self.path.read_bytes().decode("utf-8")
        self.assertNotRegex(raw, r"(?<!\r)\n")

    def test_no_temp_file_is_left_beside_the_state_file(self) -> None:
        self.put(state_text())
        self.run_cli("SHIPPED")
        left = sorted(p.name for p in self.folder.iterdir())
        self.assertEqual(left, [f"{KEY}-state.md"])

    def lock_files(self) -> list[str]:
        return sorted(p.name for p in self.folder.iterdir() if p.name.endswith(".lock"))

    def test_no_lock_file_remains_after_write_noop_and_refusal(self) -> None:
        self.put(state_text())
        self.assertEqual(self.run_cli("SHIPPED").returncode, 0)
        self.assertEqual(self.lock_files(), [])
        self.assertEqual(self.run_cli("SHIPPED").returncode, 0)  # already set, nothing written
        self.assertEqual(self.lock_files(), [])
        self.put(state_text(body="# t\nStatus: SPEC_APPROVED\nStatus: IN_DEV\n"))
        self.assertEqual(self.run_cli("CLOSED").returncode, 1)
        self.assertEqual(self.lock_files(), [])

    def test_a_pre_existing_lock_file_is_left_alone(self) -> None:
        self.put(state_text())
        lock = self.folder / f"{KEY}-state.md.lock"
        lock.write_text("", encoding="utf-8")
        self.assertEqual(self.run_cli("SHIPPED").returncode, 0)
        self.assertTrue(lock.is_file())

    def test_a_failed_unlink_does_not_fail_the_close(self) -> None:
        self.put(state_text())
        with mock.patch.object(Path, "unlink", side_effect=PermissionError("no")):
            message = state_close.apply(self.folder, KEY, "SHIPPED", DATE)
        self.assertEqual(message, f"terminal written: SHIPPED {DATE}")


if __name__ == "__main__":
    unittest.main()
