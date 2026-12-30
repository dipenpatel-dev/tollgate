# Module:      test_jira_create.py
# Description: Tests for Jira create: a search that lies (AC-04), not live and scan stops (AC-06), not set up (AC-08), the registry path.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; the Jira site is a recorder, so no network call is made
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import contextlib
import http.client
import io
import json
import os
import unittest
import urllib.error
import uuid
from unittest import mock

from connector_helpers import FakeSecretStore, assert_no_network
from connectors import connect, registry
from connectors.comms import comms_common
from connectors.comms import jira_connector as jira
from connectors.tracker import jira_adapter, jira_create
from connectors.tracker.sync_ledger import ledger_path, load_ledger
from tracker_test_support import TrackerCase, create_argv

ADDRESS = "https://api.example.invalid"
ISSUE = ADDRESS + "/rest/api/2/issue"
SEARCH_WORDS = ("search", "jql")
CHECK_JIRA = "; check Jira for a new issue before running create again"
KEPT_NEXT = "; issue HL-5 kept; next: fix the cause, then sync HL-5 --live"


class Site:
    """A fake Jira site: create answers with `key`; any search answers with a number that lies."""

    def __init__(self, key: str = "HL-5") -> None:
        self.key = key
        self.calls: list[dict] = []
        self.error: BaseException | None = None

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, "kwargs": kwargs})
        if self.error is not None:
            raise self.error
        if any(word in url for word in SEARCH_WORDS):
            return {"status": 200, "body": json.dumps({"issues": [{"key": "HL-999"}]})}
        if method == "POST" and url == ISSUE:
            return {"status": 201, "body": json.dumps({"key": self.key})}
        return {"status": 200, "body": "{}"}

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)

    def writes(self) -> list[dict]:
        return [c for c in self.calls if c["method"] != "GET"]


class JiraCreateCase(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        self.secret = "tgfake-" + uuid.uuid4().hex
        self.site = Site()
        self.client = jira.JiraClient(ADDRESS, self.secret, self.site)
        patcher = mock.patch.object(jira_adapter, "jira_client", lambda env: self.client)
        patcher.start()
        self.addCleanup(patcher.stop)
        sleeper = mock.patch.object(jira.time, "sleep")
        sleeper.start()
        self.addCleanup(sleeper.stop)
        self.run_cli(["route", "add", "HL", "jira"])

    def ledger_files(self) -> list[str]:
        folder = self.state / "tracker"
        return sorted(p.name for p in folder.rglob("*")) if folder.exists() else []


class TestCreateLive(JiraCreateCase):
    def test_ac04_the_key_comes_from_jira_and_a_lying_search_is_never_read(self) -> None:
        self.make_ticket_dir("HL", "HL-2")
        self.assertEqual(self.run_cli(create_argv("hl", "--live")), 0)
        self.assertEqual(self.lines, ["created | HL-5 | jira; next: sync HL-5 --live"])
        self.assertEqual([(c["method"], c["url"]) for c in self.site.calls], [("POST", ISSUE)])
        self.assertTrue((self.tickets / "HL" / "HL-5" / "HL-5-state.md").is_file())
        self.assertNotIn("HL-3", self.folder_names())

    def test_the_issue_sent_holds_the_title_and_the_fixed_stub_only(self) -> None:
        self.run_cli(create_argv("HL", "--live"))
        fields = json.loads(self.site.calls[0]["kwargs"]["data"])["fields"]
        self.assertEqual(fields["project"], {"key": "HL"})
        self.assertEqual(fields["summary"], "A new ticket")
        self.assertEqual(fields["description"], jira_create.STUB_DESCRIPTION)
        self.assertEqual(fields["issuetype"], {"name": "Task"})
        self.assertEqual(fields["priority"], {"name": "Medium"})
        self.assertNotIn("scripts", json.dumps(fields))

    def test_a_route_override_and_a_fix_type_pick_the_issue_type(self) -> None:
        self.run_cli(["route", "add", "HL", "jira", "--issue-type", "fix=Defect"])
        argv = create_argv("HL", "--live")
        argv[argv.index("--type") + 1] = "fix"
        self.run_cli(argv)
        self.assertEqual(json.loads(self.site.calls[0]["kwargs"]["data"])["fields"]["issuetype"], {"name": "Defect"})

    def test_an_unknown_priority_is_left_out(self) -> None:
        argv = create_argv("HL", "--live")
        argv[argv.index("--priority") + 1] = "P9"
        self.assertEqual(self.run_cli(argv), 0)
        self.assertNotIn("priority", json.loads(self.site.calls[0]["kwargs"]["data"])["fields"])

    def test_the_ledger_is_written_before_the_folder(self) -> None:
        order: list[str] = []
        real_write = jira_create.write_new_ticket_folder
        real_save = jira_create.save_ledger
        with mock.patch.object(jira_create, "save_ledger", lambda *a: (order.append("ledger"), real_save(*a))[1]), \
                mock.patch.object(jira_create, "write_new_ticket_folder",
                                  lambda *a: (order.append("folder"), real_write(*a))[1]):
            self.assertEqual(self.run_cli(create_argv("HL", "--live")), 0)
        self.assertEqual(order, ["ledger", "folder"])
        ledger = load_ledger(ledger_path(self.state / "tracker", "HL-5"))
        self.assertEqual((ledger.ticket_id, ledger.issue_key, ledger.description_sha, ledger.status_word,
                          ledger.session_offsets, ledger.posted_keys), ("HL-5", "HL-5", None, None, {}, []))

    def test_a_key_with_another_prefix_stops_with_no_folder_and_no_ledger(self) -> None:
        self.site.key = "ZZ-7"
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(self.lines, ["stopped | Jira returned an unexpected key; no folder written; issue ZZ-7 kept"])
        self.assertEqual(self.folder_names(), [])
        self.assertEqual(self.ledger_files(), [])

    def test_a_digit_that_is_not_ascii_is_not_a_key_number(self) -> None:
        self.site.key = "HL-" + chr(0x665)
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertTrue(self.lines[0].startswith("stopped | Jira returned an unexpected key; no folder written"))
        self.assertEqual(self.folder_names(), [])
        self.assertEqual(self.ledger_files(), [])

    def test_an_existing_ledger_is_not_overwritten_when_the_folder_exists(self) -> None:
        self.make_ticket_dir("HL", "HL-5")
        path = ledger_path(self.state / "tracker", "HL-5")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"ticket_id": "HL-5", "issue_key": "HL-5", "description_sha": "abc123abc123",
                                    "status_word": "BACKLOG", "session_offsets": {}, "posted_keys": []}))
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(load_ledger(path).description_sha, "abc123abc123")

    def test_unexpected_exceptions_from_the_http_object_exit_three_without_a_traceback(self) -> None:
        errors = (http.client.IncompleteRead(b"partial"), ValueError("address must be https"),
                  UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad"))
        for error in errors:
            self.site.error = error
            self.assertEqual(self.run_cli(create_argv("HL", "--live")), 3, repr(error))
            self.assertEqual(self.lines, ["stopped | POST /rest/api/2/issue -> no answer" + CHECK_JIRA])
            self.assertEqual(self.folder_names(), [])

    def test_a_reply_with_a_text_status_exits_three(self) -> None:
        self.site.error = None
        self.site.request = lambda method, url, **kw: {"status": "x", "body": "{}"}
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 3)
        self.assertEqual(self.lines, ["stopped | POST /rest/api/2/issue -> unreadable reply" + CHECK_JIRA])
        self.assertEqual(self.folder_names(), [])

    def test_a_folder_that_exists_stops_and_keeps_the_issue_named(self) -> None:
        self.make_ticket_dir("HL", "HL-5")
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(self.lines, ["stopped | folder for HL-5 exists" + KEPT_NEXT])
        self.assertEqual(load_ledger(ledger_path(self.state / "tracker", "HL-5")).description_sha, None)
        self.assertEqual(len(self.site.writes()), 1)
        self.assertEqual(list((self.tickets / "HL" / "HL-5").iterdir()), [])

    def test_a_title_over_255_or_a_bad_prefix_or_bad_word_stops_before_any_call(self) -> None:
        long_argv = create_argv("HL", "--live")
        long_argv[long_argv.index("--title") + 1] = "x" * 256
        bad_priority = create_argv("HL", "--live")
        bad_priority[bad_priority.index("--priority") + 1] = "P2 x"
        for argv in (long_argv, bad_priority):
            self.assertEqual(self.run_cli(argv), 2)
            self.assertTrue(self.lines[0].startswith("stopped | "))
        self.assertEqual(self.site.calls, [])

    def test_a_jira_error_exits_three_through_the_real_catch(self) -> None:
        self.site.error = urllib.error.HTTPError(ISSUE, 500, "x", {}, None)
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 3)
        self.assertEqual(self.lines, ["stopped | POST /rest/api/2/issue -> 500"])
        self.assertEqual(self.folder_names(), [])

    def test_a_host_refusal_exits_three(self) -> None:
        self.site.error = registry.HostRefused("jira: this host is not on the allowed list")
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 3)
        self.assertIn("refused", self.lines[0])

    def test_output_holds_keys_and_labels_only_never_ticket_text(self) -> None:
        argv = create_argv("HL", "--live")
        marker = "TITLEMARK" + uuid.uuid4().hex[:8]
        argv[argv.index("--title") + 1] = marker
        self.run_cli(argv)
        self.assertNotIn(marker, "\n".join(self.lines))


class TestNotLiveAndScan(JiraCreateCase):
    def test_ac06_without_live_no_write_call_and_no_folder(self) -> None:
        with assert_no_network():
            self.assertEqual(self.run_cli(create_argv("HL")), 0)
        self.assertEqual(self.lines, ["dry-run | would create one issue in HL, then its folder"])
        self.assertEqual(self.site.calls, [])
        self.assertEqual(self.folder_names(), [])
        self.assertEqual(self.ledger_files(), [])

    def scan_stop(self, title: str, scope: str) -> int:
        argv = create_argv("HL", "--live")
        argv[argv.index("--title") + 1] = title
        argv[argv.index("--scope") + 1] = scope
        return self.run_cli(argv)

    def test_ac06_a_secret_in_the_title_stops_with_a_label_only(self) -> None:
        credential = "pass" + "word=" + "Zz9Yy8Xx7Ww6Vv5Uu4"
        self.assertEqual(self.scan_stop("Rotate " + credential, "scripts"), 2)
        self.assertEqual(self.lines, ["stopped | secret:CREDENTIAL in title or scope; nothing sent"])
        self.assertEqual(self.site.calls, [])
        self.assertEqual(self.folder_names(), [])

    def test_ac06_phi_in_the_scope_stops(self) -> None:
        self.assertEqual(self.scan_stop("Fine title", "patient SSN 123" + "-45-" + "6789"), 2)
        self.assertTrue(self.lines[0].startswith("stopped | phi:SSN"), self.lines)
        self.assertTrue(self.lines[0].endswith("in title or scope; nothing sent"))
        self.assertNotIn("6789", self.lines[0])
        self.assertEqual(self.site.calls, [])

    def test_ac06_a_scan_that_cannot_run_fails_closed(self) -> None:
        with mock.patch.object(comms_common.vault_write_scan, "scan_or_none", return_value=None):
            self.assertEqual(self.run_cli(create_argv("HL", "--live")), 2)
        self.assertEqual(self.lines, ["stopped | scan-unavailable; nothing sent"])
        self.assertEqual(self.site.calls, [])
        self.assertEqual(self.folder_names(), [])

    def test_the_scanned_text_is_the_title_and_scope(self) -> None:
        seen: list[str] = []
        with mock.patch.object(jira_create, "scan_outbound", lambda text: seen.append(text)):
            self.run_cli(create_argv("HL"))
        self.assertEqual(seen, ["A new ticket\nscripts"])


class TestNotSetUp(TrackerCase):
    def test_ac08_no_terminal_and_not_set_up_exits_two_with_no_network_call(self) -> None:
        self.run_cli(["route", "add", "HL", "jira"])
        errors = io.StringIO()
        with assert_no_network() as attempts, contextlib.redirect_stderr(errors):
            codes = [self.run_cli(create_argv("HL", "--live")), self.run_cli(create_argv("HL"))]
        self.assertEqual(codes, [2, 2])
        self.assertEqual(attempts, [])
        self.assertIn("jira: not set up", errors.getvalue())
        self.assertIn("connect.py on jira", errors.getvalue())
        self.assertEqual(self.folder_names(), [])
        self.assertFalse((self.state / "tracker").exists())


class TestThroughRegistry(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        self.secret = "tgfake-" + uuid.uuid4().hex
        self.store = FakeSecretStore()
        self.site = Site()
        registry.set_store(self.store)
        registry.set_http_factory(lambda: self.site)
        self.addCleanup(registry.set_store, None)
        self.addCleanup(registry.set_http_factory, None)
        sleeper = mock.patch.object(jira.time, "sleep")
        sleeper.start()
        self.addCleanup(sleeper.stop)

    def turn_on(self) -> None:
        os.environ["TG_TEST_KEY"] = self.secret
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                code = connect.main(["on", "jira", "--address", ADDRESS, "--key-from-env", "TG_TEST_KEY"], env=self.env)
        finally:
            del os.environ["TG_TEST_KEY"]
        self.assertEqual(code, 0)

    def test_a_live_create_runs_through_ensure_with_the_stored_key(self) -> None:
        self.run_cli(["route", "add", "HL", "jira"])
        self.turn_on()
        self.assertEqual(self.run_cli(create_argv("HL", "--live")), 0)
        self.assertEqual(self.lines, ["created | HL-5 | jira; next: sync HL-5 --live"])
        call = self.site.calls[0]
        self.assertEqual(call["url"], ISSUE)
        self.assertEqual(call["kwargs"]["headers"]["Authorization"], "Bearer " + self.secret)
        self.assertIn(("get", "jira"), self.store.requests)

    def test_the_key_is_in_no_output_and_no_file(self) -> None:
        self.run_cli(["route", "add", "HL", "jira"])
        self.turn_on()
        self.run_cli(create_argv("HL", "--live"))
        needle = self.secret.encode()
        self.assertNotIn(self.secret, "\n".join(self.lines))
        for path in self.base.rglob("*"):
            if path.is_file():
                self.assertNotIn(needle, path.read_bytes(), str(path))

    def test_set_up_but_not_live_makes_no_call(self) -> None:
        self.run_cli(["route", "add", "HL", "jira"])
        self.turn_on()
        self.assertEqual(self.run_cli(create_argv("HL")), 0)
        self.assertEqual(self.site.calls, [])


if __name__ == "__main__":
    unittest.main()
