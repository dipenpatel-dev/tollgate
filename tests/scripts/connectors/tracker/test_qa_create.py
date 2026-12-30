# Module:      test_qa_create.py
# Description: QA fix round tests for create and the command line: key checks, write errors, empty titles, help text, failure lines.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; the Jira site is a recorder and the Plane connector is replaced, so no network call is made
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import contextlib
import io
import json
import unittest
import uuid
from unittest import mock

from connectors.comms import jira_connector as jira
from connectors.tracker import jira_adapter, jira_create, plane_adapter
from connectors.tracker.sync_ledger import LedgerError, ledger_path
from tracker_test_support import TrackerCase, create_argv

ADDRESS = "https://api.example.invalid"
ISSUE = ADDRESS + "/rest/api/2/issue"
CHECK_JIRA = "; check Jira for a new issue before running create again"


class Site:
    def __init__(self, key: str = "HL-5") -> None:
        self.key = key
        self.calls: list[str] = []
        self.reply: object = None
        self.error: BaseException | None = None

    def request(self, method, url, **kwargs):
        self.calls.append(method + " " + url)
        if self.error is not None:
            raise self.error
        if self.reply is not None:
            return self.reply
        return {"status": 201, "body": json.dumps({"key": self.key})}


class CreateCase(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        self.site = Site()
        self.client = jira.JiraClient(ADDRESS, "tgfake-" + uuid.uuid4().hex, self.site)
        for patcher in (mock.patch.object(jira_adapter, "jira_client", lambda env: self.client),
                        mock.patch.object(jira.time, "sleep")):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.run_cli(["route", "add", "HL", "jira"])

    def ledger_files(self) -> list[str]:
        folder = self.state / "tracker"
        return sorted(p.name for p in folder.rglob("*")) if folder.exists() else []


class TestKeyFromTheReply(CreateCase):
    def test_a_key_must_match_in_full(self) -> None:
        for key in ("HL-1x", "HL-1\n", " HL-1", "HL-1 ", "HL-", "hl-1", "HL-1" + chr(0x665), "HL-" + "1" * 10):
            self.site.key = key
            self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2, repr(key))
            self.assertTrue(self.lines[0].startswith("stopped | Jira returned an unexpected key; no folder written"),
                            (key, self.lines))
            self.assertEqual(self.folder_names(), [], repr(key))
            self.assertEqual(self.ledger_files(), [], repr(key))

    def test_nine_digits_are_accepted(self) -> None:
        self.site.key = "HL-" + "1" * 9
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 0)

    def test_the_key_line_never_holds_control_characters(self) -> None:
        self.site.key = "HL-1\x1b[31m\n" + chr(0x202E)
        self.run_cli(create_argv("HL", "--live"))
        self.assertEqual(len(self.lines), 1)
        self.assertNotIn("\x1b", self.lines[0])
        self.assertNotIn(chr(0x202E), self.lines[0])


class TestFailureLines(CreateCase):
    def test_no_answer_and_unreadable_reply_say_to_check_jira_before_trying_again(self) -> None:
        self.site.error = OSError("down")
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 3)
        self.assertEqual(self.lines, ["stopped | POST /rest/api/2/issue -> no answer" + CHECK_JIRA])
        self.site.error = None
        for reply in ({"status": 200, "body": "not json"}, {"status": 200, "body": "[" * 100000},
                      {"status": 201, "body": json.dumps({"key": 5})}):
            self.site.reply = reply
            self.assertEqual(self.run_cli(create_argv("HL", "--live")), 3)
            self.assertEqual(self.lines, ["stopped | POST /rest/api/2/issue -> unreadable reply" + CHECK_JIRA])
        self.assertEqual(self.folder_names(), [])

    def test_a_refusal_from_jira_does_not_carry_the_check_advice(self) -> None:
        self.site.reply = {"status": 400, "body": "{}"}
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 3)
        self.assertEqual(self.lines, ["stopped | POST /rest/api/2/issue -> 400"])

    def test_a_ledger_write_failure_keeps_the_issue_and_says_what_to_do(self) -> None:
        with mock.patch.object(jira_create, "save_ledger", side_effect=LedgerError("HL-5 ledger cannot be written")):
            self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(self.lines, ["stopped | HL-5 ledger cannot be written; issue HL-5 kept; "
                                      "next: fix the cause, then sync HL-5 --live"])

    def test_a_vault_write_failure_keeps_the_issue_and_says_what_to_do(self) -> None:
        self.make_ticket_dir("HL", "HL-5")
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(self.lines, ["stopped | folder for HL-5 exists; issue HL-5 kept; "
                                      "next: fix the cause, then sync HL-5 --live"])

    def test_a_file_name_that_is_too_long_stops_with_exit_two_and_keeps_the_issue(self) -> None:
        prefix = "L" * 300
        self.run_cli(["route", "add", prefix, "jira"])
        self.site.key = prefix + "-5"
        self.assertEqual(self.run_cli(create_argv(prefix, "--live")), 2)
        self.assertEqual(self.lines, [f"stopped | sync_ledger.json cannot be written; issue {prefix}-5 kept; "
                                      f"next: fix the cause, then sync {prefix}-5 --live"])

    def test_an_os_error_while_writing_the_folder_is_not_a_traceback(self) -> None:
        with mock.patch.object(jira_create, "write_new_ticket_folder", side_effect=PermissionError("denied")):
            self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(self.lines, ["stopped | the ticket files cannot be written; issue HL-5 kept; "
                                      "next: fix the cause, then sync HL-5 --live"])
        self.assertTrue(ledger_path(self.state / "tracker", "HL-5").exists())


class TestPreflightBeforeTheIssueIsMade(CreateCase):
    def setUp(self) -> None:
        super().setUp()
        self.outside = self.base / "outside-dir"
        self.outside.mkdir()

    def test_a_tickets_folder_that_is_a_link_stops_before_any_call(self) -> None:
        self.tickets.symlink_to(self.outside)
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(self.lines, ["stopped | the tickets folder is a symbolic link; nothing sent"])
        self.assertEqual(self.site.calls, [])
        self.assertEqual(list(self.outside.iterdir()), [])

    def test_a_prefix_folder_that_is_a_link_stops_before_any_call(self) -> None:
        self.tickets.mkdir()
        (self.tickets / "HL").symlink_to(self.outside)
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(self.lines, ["stopped | the HL folder is a symbolic link; nothing sent"])
        self.assertEqual(self.site.calls, [])
        self.assertEqual(list(self.outside.iterdir()), [])

    def test_a_vault_under_a_linked_parent_still_works(self) -> None:
        link = self.base / "vault-link"
        link.symlink_to(self.vault)
        self.env["TOLLGATE_KNOWLEDGE"] = str(link)
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 0)
        self.assertTrue((self.tickets / "HL" / "HL-5" / "HL-5-state.md").exists())
        self.assertEqual(len(self.site.calls), 1)


class TestEmptyTitle(CreateCase):
    def argv_with_title(self, title: str, *extra: str) -> list[str]:
        argv = create_argv("HL", *extra)
        argv[argv.index("--title") + 1] = title
        return argv

    def test_a_blank_title_stops_for_jira_without_a_call(self) -> None:
        for title in ("", "   ", "\t\n", chr(0x200B)):
            self.assertEqual(self.run_cli(self.argv_with_title(title, "--live")), 2, repr(title))
            self.assertEqual(self.lines, ["stopped | title is empty"])
        self.assertEqual(self.site.calls, [])
        self.assertEqual(self.folder_names(), [])

    def test_a_blank_title_stops_for_local(self) -> None:
        self.run_cli(["route", "add", "LC", "local"])
        argv = create_argv("LC")
        argv[argv.index("--title") + 1] = "  "
        self.assertEqual(self.run_cli(argv), 2)
        self.assertEqual(self.lines, ["stopped | title is empty"])
        self.assertEqual(self.folder_names(), [])

    def test_a_blank_title_stops_for_plane_before_the_connector_is_called(self) -> None:
        self.run_cli(["route", "add", "PL", "plane"])
        argv = create_argv("PL", "--live")
        argv[argv.index("--title") + 1] = " "
        recorder = mock.Mock(return_value=0)
        with mock.patch.object(plane_adapter.plane_cli, "main", recorder):
            self.assertEqual(self.run_cli(argv), 2)
            argv.remove("--live")
            self.assertEqual(self.run_cli(argv), 2)
        self.assertEqual(self.lines, ["stopped | title is empty"])
        recorder.assert_not_called()

    def test_abbreviated_options_are_still_refused(self) -> None:
        argv = create_argv("HL")
        argv[argv.index("--title")] = "--tit"
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(self.run_cli(argv), 2)
        self.assertEqual(self.site.calls, [])


class TestHelp(TrackerCase):
    def help_text(self, argv: list[str]) -> tuple[int, str]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = self.run_cli(argv)
        return code, buffer.getvalue()

    def test_every_help_flag_prints_usage_and_exits_zero(self) -> None:
        cases = (["--help"], ["-h"], ["create", "--help"], ["sync", "--help"], ["drift", "--help"],
                 ["route", "--help"], ["route", "add", "--help"], ["create", "-h"], ["sync", "HL-1", "--help"],
                 ["drift", "HL-1", "-h"], ["create", "--prefix", "HL", "--help"])
        for argv in cases:
            code, text = self.help_text(argv)
            self.assertEqual(code, 0, argv)
            self.assertIn("usage:", text, argv)
            self.assertEqual(self.lines, [], argv)

    def test_each_verb_shows_its_own_options(self) -> None:
        self.assertIn("--title", self.help_text(["create", "--help"])[1])
        self.assertIn("--extras", self.help_text(["sync", "--help"])[1])
        self.assertIn("ticket_ids", self.help_text(["drift", "--help"])[1])
        self.assertIn("create,sync,drift,route", self.help_text(["--help"])[1])

    def test_help_needs_no_routes_file_and_writes_nothing(self) -> None:
        (self.state / "config").mkdir()
        (self.state / "config" / "tracker-routes.json").write_text("not json", encoding="utf-8")
        self.assertEqual(self.help_text(["create", "--help"])[0], 0)

    def test_route_options_cannot_be_abbreviated(self) -> None:
        for argv in (["route", "add", "HL", "local", "--stat", "A=B"], ["route", "add", "HL", "local", "--issue", "fix=B"],
                     ["route", "add", "HL", "local", "--number", "2"]):
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(self.run_cli(argv), 2, argv)
        self.assertFalse((self.state / "config" / "tracker-routes.json").exists())

    def test_a_missing_verb_still_stops_with_a_line(self) -> None:
        self.assertEqual(self.run_cli([]), 2)
        self.assertEqual(self.lines, ["stopped | verb must be one of create, sync, drift, route"])


if __name__ == "__main__":
    unittest.main()
