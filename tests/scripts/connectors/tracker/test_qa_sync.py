# Module:      test_qa_sync.py
# Description: QA fix round tests for sync: the ledger moves only after a send works, shrink loop, status comment, cleaners, hostile replies.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; the Jira site is a fake that keeps state, so no network call is made
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from connectors.comms import jira_connector as jira
from connectors.tracker import sync_ledger
from connectors.tracker.jira_fields import comment_key
from connectors.tracker.sync_ledger import SyncLedger, ledger_path, save_ledger
from jira_test_support import JiraSyncCase

SYNC = ["sync", "HL-5", "--live"]
DRY = ["sync", "HL-5"]
FAKE_CREDENTIAL = "pass" + "word=" + "Zz9Yy8Xx7Ww6Vv5Uu4"
HIDDEN = "".join(chr(c) for c in (0x200B, 0x200F, 0x2028, 0x202A, 0x202E, 0x2066, 0x2069, 0xFEFF))
COMMENT_LIMIT = 30000


class BreakableCase(JiraSyncCase):
    def break_call(self, method: str, suffix: str) -> dict:
        """Make every matching call raise until the returned switch is turned off."""
        real = self.site.request
        switch = {"on": True}

        def request(call_method: str, url: str, **kwargs: object) -> dict:
            if switch["on"] and call_method == method and url.endswith(suffix):
                raise OSError("down")
            return real(call_method, url, **kwargs)

        self.site.request = request
        return switch

    def ledger_bytes(self) -> bytes:
        return ledger_path(self.state / "tracker", self.KEY).read_bytes()


class TestLedgerMovesOnlyAfterASend(BreakableCase):
    def test_a_failed_comment_keeps_the_ledger_and_the_next_sync_posts_it(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.write_session("one", "Old.\n")
        self.run_cli(SYNC)
        before = self.ledger_bytes()
        self.write_session("one", "Fresh work.\n", append=True)
        switch = self.break_call("POST", "/comment")
        self.assertEqual(self.run_cli(SYNC), 3)
        self.assertEqual(self.lines, ["stopped | POST /rest/api/2/issue/HL-5/comment -> no answer"])
        self.assertEqual(self.ledger_bytes(), before)
        self.assertEqual(self.site.comments, [])
        switch["on"] = False
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertEqual(self.lines, ["synced | HL-5 | description=same status=same comment=posted cut=no first_sync=no"])
        self.assertEqual(len(self.site.comments), 1)
        self.assertIn("Fresh work.", self.site.comments[0])

    def test_a_failed_description_update_keeps_the_ledger_and_the_retry_updates(self) -> None:
        path = self.make_ticket(status="IN_DEV")
        self.run_cli(SYNC)
        before = self.ledger_bytes()
        path.write_text(path.read_text(encoding="utf-8") + "\nA new note.\n", encoding="utf-8")
        switch = self.break_call("PUT", "/HL-5")
        self.assertEqual(self.run_cli(SYNC), 3)
        self.assertEqual(self.ledger_bytes(), before)
        switch["on"] = False
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertIn("description=updated", self.lines[0])
        self.assertIn("state-sha: " + comment_key(path.read_text(encoding="utf-8")), self.site.issue["description"])

    def test_a_failed_status_move_keeps_the_status_word_and_the_retry_moves(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        before = self.ledger()
        path.write_text(path.read_text(encoding="utf-8").replace("status: BACKLOG", "status: IN_DEV"), encoding="utf-8")
        switch = self.break_call("POST", "/transitions")
        self.assertEqual(self.run_cli(SYNC), 3)
        after = self.ledger()
        self.assertEqual((after.status_word, after.posted_keys), (before.status_word, before.posted_keys))
        self.assertEqual(self.site.issue["status"], "To Do")
        switch["on"] = False
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertIn("status=moved", self.lines[0])
        self.assertEqual(self.site.issue["status"], "In Progress")
        self.assertEqual(self.ledger().status_word, "IN_DEV")

    def test_a_comment_that_fails_after_the_move_is_retried_without_moving_again(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        path.write_text(path.read_text(encoding="utf-8").replace("status: BACKLOG", "status: IN_DEV"), encoding="utf-8")
        switch = self.break_call("POST", "/comment")
        self.assertEqual(self.run_cli(SYNC), 3)
        self.assertEqual(self.site.issue["status"], "In Progress")
        self.assertEqual(self.ledger().status_word, "BACKLOG")
        switch["on"] = False
        self.site.calls.clear()
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertEqual(self.lines, ["synced | HL-5 | description=same status=same comment=posted cut=no first_sync=no"])
        self.assertEqual(self.site.writes_to("POST", "/transitions"), [])
        self.assertEqual(len(self.site.comments), 1)


class TestOffsetsDoNotAdvanceWithoutAPost(BreakableCase):
    def first_sync_then_new_text(self) -> bytes:
        self.make_ticket(status="IN_DEV")
        self.write_session("one", "Old.\n")
        self.run_cli(SYNC)
        before = self.ledger_bytes()
        self.write_session("one", "New text here.\n", append=True)
        return before

    def test_offsets_stay_when_the_post_fails(self) -> None:
        before = self.first_sync_then_new_text()
        self.break_call("POST", "/comment")
        self.run_cli(SYNC)
        self.assertEqual(self.ledger().session_offsets, {"HL-5-session-one.md": len("Old.\n")})
        self.assertEqual(self.ledger_bytes(), before)

    def test_offsets_stay_when_the_scan_stops_the_comment(self) -> None:
        before = self.first_sync_then_new_text()
        self.write_session("one", FAKE_CREDENTIAL + "\n", append=True)
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.ledger_bytes(), before)
        self.assertEqual(self.site.comments, [])

    def test_offsets_stay_in_a_dry_run(self) -> None:
        before = self.first_sync_then_new_text()
        self.assertEqual(self.run_cli(DRY), 0)
        self.assertEqual(self.ledger_bytes(), before)


class TestShrinkLoopAfterWikiConversion(JiraSyncCase):
    def test_a_body_that_fits_as_markdown_but_not_as_wiki_is_shrunk_below_the_limit(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.write_session("one", "x\n")
        self.run_cli(SYNC)
        self.write_session("one", "{" * 20000, append=True)
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertEqual(self.lines, ["synced | HL-5 | description=same status=same comment=posted cut=yes first_sync=no"])
        self.assertLessEqual(len(self.site.comments[0]), COMMENT_LIMIT)
        self.assertIn("(cut; full text in the HL-5 files in the vault)", self.site.comments[0])


class TestStatusCommentShowsInTheSummary(BreakableCase):
    def change_status(self, path, old: str, new: str) -> None:
        path.write_text(path.read_text(encoding="utf-8").replace(f"status: {old}", f"status: {new}"), encoding="utf-8")

    def test_a_dry_run_says_would_post(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        self.change_status(path, "BACKLOG", "IN_DEV")
        self.assertEqual(self.run_cli(DRY), 0)
        self.assertEqual(self.lines[0], "dry-run | HL-5 | description=would-update status=would-move comment=would-post "
                                        "cut=no first_sync=no")

    def test_a_first_sync_status_move_posts_no_comment(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.run_cli(SYNC)
        self.assertIn("comment=none", self.lines[0])

    def test_an_unknown_word_still_exits_two_with_its_summary(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        self.change_status(path, "BACKLOG", "MYSTERY")
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertIn("status=unknown:MYSTERY", self.lines[0])
        self.assertTrue(self.lines[0].startswith("synced | HL-5"))


class TestHiddenCharactersAreCleaned(JiraSyncCase):
    def test_transition_names_in_the_error_hold_no_direction_or_separator_characters(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.site.transitions = {"1": "Open" + HIDDEN + "Name", "2": "Other"}
        self.assertEqual(self.run_cli(SYNC), 3)
        self.assertIn("OpenName", self.lines[0])
        for char in HIDDEN:
            self.assertNotIn(char, self.lines[0])

    def test_the_drift_wrong_status_line_holds_no_hidden_characters(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.site.issue["status"] = "Weird" + HIDDEN + "Status"
        self.assertEqual(self.run_cli(["drift", "HL-5"]), 2)
        line = next(item for item in self.lines if item.startswith("wrong_status"))
        self.assertIn("WeirdStatus", line)
        for char in HIDDEN:
            self.assertNotIn(char, line)

    def test_the_client_cleaner_strips_each_range(self) -> None:
        for char in HIDDEN:
            self.assertEqual(jira._clean(f"a{char}b"), "ab", hex(ord(char)))


class TestHostileReplies(JiraSyncCase):
    def test_deeply_nested_json_is_an_unreadable_reply(self) -> None:
        deep = "[" * 100000 + "]" * 100000
        for body in (deep, '{"a":' * 100000):
            with self.assertRaises(jira.JiraApiError) as caught:
                jira.JiraClient._reply("GET /x", {"status": 200, "body": body})
            self.assertEqual(str(caught.exception), "GET /x -> unreadable reply")

    def test_a_sync_against_a_deeply_nested_reply_exits_three_with_a_line(self) -> None:
        self.make_ticket()
        self.site.request = lambda method, url, **kw: {"status": 200, "body": "[" * 100000}
        self.assertEqual(self.run_cli(SYNC), 3)
        self.assertEqual(self.lines, ["stopped | GET /rest/api/2/issue/HL-5 -> unreadable reply"])


class TestLedgerFile(unittest.TestCase):
    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = ledger_path(Path(temp.name), "HL-5")
        self.ledger = SyncLedger("HL-5", "HL-5", "abc", None, {}, [])

    def test_the_ledger_file_is_private_whatever_the_umask(self) -> None:
        old = os.umask(0)
        self.addCleanup(os.umask, old)
        save_ledger(self.path, self.ledger)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(sorted(p.name for p in self.path.parent.iterdir()), [self.path.name])

    def test_a_failed_save_keeps_the_old_file_and_leaves_no_temp_file(self) -> None:
        save_ledger(self.path, self.ledger)
        before = self.path.read_bytes()
        self.ledger.description_sha = "changed"
        for target in ("replace", "fdopen"):
            with mock.patch.object(sync_ledger.os, target, side_effect=OSError("disk")):
                with self.assertRaises(sync_ledger.LedgerError):
                    save_ledger(self.path, self.ledger)
            self.assertEqual(self.path.read_bytes(), before)
            self.assertEqual(sorted(p.name for p in self.path.parent.iterdir()), [self.path.name])

    def test_the_data_is_written_to_a_temp_file_first(self) -> None:
        seen: list[str] = []
        real = os.replace

        def replace(source: object, target: object) -> None:
            seen.append(str(source))
            real(source, target)

        with mock.patch.object(sync_ledger.os, "replace", replace):
            save_ledger(self.path, self.ledger)
        self.assertEqual(len(seen), 1)
        self.assertNotEqual(seen[0], str(self.path))
        self.assertTrue(seen[0].endswith(".tmp"))


if __name__ == "__main__":
    unittest.main()
