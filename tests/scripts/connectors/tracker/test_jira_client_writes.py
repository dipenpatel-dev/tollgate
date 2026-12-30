# Module:      test_jira_client_writes.py
# Description: Tests for the Jira client write methods: calls, paths, errors, pacing, bodyless calls, not live.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; the http object is a recorder, so no network call is made
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import json
import unittest
import urllib.error
import uuid
from unittest import mock

from connector_helpers import MockClient
from connectors import registry
from connectors.comms import jira_connector as jira

ADDRESS = "https://api.example.invalid"
ISSUE = ADDRESS + "/rest/api/2/issue"


class Recorder(MockClient):
    """Answers by (method, url); a value that is an exception is raised."""

    def request(self, method, url, **kwargs):
        self.calls.append({"method": method, "url": url, "kwargs": kwargs})
        answer = self.responses.get((method, url), {"status": 200, "body": ""})
        if isinstance(answer, BaseException):
            raise answer
        return answer


def reply(body):
    return {"status": 200, "body": json.dumps(body)}


class ClientCase(unittest.TestCase):
    def setUp(self) -> None:
        self.secret = "tgfake-" + uuid.uuid4().hex
        self.http = Recorder()
        self.client = jira.JiraClient(ADDRESS, self.secret, self.http)
        self.client.live = True
        patcher = mock.patch.object(jira.time, "sleep")
        self.sleep = patcher.start()
        self.addCleanup(patcher.stop)

    def body_of(self, index: int = 0):
        return json.loads(self.http.calls[index]["kwargs"]["data"])


class TestWrites(ClientCase):
    def test_create_issue_posts_the_fields_and_returns_the_key(self) -> None:
        self.http.responses[("POST", ISSUE)] = reply({"key": "HL-5"})
        self.assertEqual(self.client.create_issue("HL", "A title", "Task", "stub", "High"), "HL-5")
        call = self.http.calls[0]
        self.assertEqual((call["method"], call["url"]), ("POST", ISSUE))
        self.assertEqual(self.body_of(), {"fields": {
            "project": {"key": "HL"}, "summary": "A title", "issuetype": {"name": "Task"},
            "description": "stub", "priority": {"name": "High"}}})
        self.assertEqual(call["kwargs"]["timeout"], jira.API_TIMEOUT)
        self.assertEqual(call["kwargs"]["headers"]["Content-Type"], "application/json")

    def test_create_issue_without_a_priority_sends_none(self) -> None:
        self.http.responses[("POST", ISSUE)] = reply({"key": "HL-5"})
        self.client.create_issue("HL", "T", "Task", "d", None)
        self.assertNotIn("priority", self.body_of()["fields"])

    def test_a_reply_without_a_key_is_an_error(self) -> None:
        self.http.responses[("POST", ISSUE)] = reply({"other": 1})
        with self.assertRaises(jira.JiraApiError):
            self.client.create_issue("HL", "T", "Task", "d", None)

    def test_update_issue_puts_the_fields(self) -> None:
        self.client.update_issue("HL-5", {"summary": "New"})
        call = self.http.calls[0]
        self.assertEqual((call["method"], call["url"]), ("PUT", ISSUE + "/HL-5"))
        self.assertEqual(self.body_of(), {"fields": {"summary": "New"}})

    def test_post_comment_posts_the_body(self) -> None:
        self.client.post_comment("HL-5", "hello")
        call = self.http.calls[0]
        self.assertEqual((call["method"], call["url"]), ("POST", ISSUE + "/HL-5/comment"))
        self.assertEqual(self.body_of(), {"body": "hello"})

    def test_move_picks_the_transition_by_target_name_ignoring_case(self) -> None:
        self.http.responses[("GET", ISSUE + "/HL-5/transitions")] = reply({"transitions": [
            {"id": "11", "to": {"name": "To Do"}}, {"id": "21", "to": {"name": "In Progress"}}]})
        self.client.move("HL-5", "in progress")
        self.assertEqual([c["method"] for c in self.http.calls], ["GET", "POST"])
        self.assertEqual(self.http.calls[1]["url"], ISSUE + "/HL-5/transitions")
        self.assertEqual(self.body_of(1), {"transition": {"id": "21"}})

    def test_move_with_no_match_lists_ten_cleaned_names_and_posts_nothing(self) -> None:
        names = ["S" + str(n) for n in range(12)]
        names[0] = "Bad\x1b[31mName" + "x" * 100
        self.http.responses[("GET", ISSUE + "/HL-5/transitions")] = reply({"transitions": [
            {"id": str(n), "to": {"name": name}} for n, name in enumerate(names)]})
        with self.assertRaises(jira.JiraApiError) as caught:
            self.client.move("HL-5", "Done")
        text = str(caught.exception)
        self.assertIn("HL-5 has no transition to Done; available: ", text)
        self.assertNotIn("\x1b", text)
        self.assertIn("S9", text)
        self.assertNotIn("S10", text)
        self.assertEqual(len(self.http.calls), 1)


class TestNotLive(ClientCase):
    def test_every_write_only_records_a_plan(self) -> None:
        self.client.live = False
        self.assertEqual(self.client.create_issue("HL", "T", "Task", "d", "High"), "HL-0")
        self.client.update_issue("HL-5", {"summary": "x", "description": "y"})
        self.client.post_comment("HL-5", "four")
        self.client.move("HL-5", "Done")
        self.assertEqual(self.http.calls, [])
        self.assertEqual(self.client.planned, [
            "create issue in HL", "update HL-5: description, summary", "comment on HL-5: 4 characters",
            "move HL-5 to Done"])

    def test_the_default_is_not_live(self) -> None:
        self.assertFalse(jira.JiraClient(ADDRESS, self.secret, self.http).live)


class TestGetIssue(ClientCase):
    def test_returns_the_four_fields_with_the_status_name(self) -> None:
        url = ISSUE + "/HL-5?fields=summary,status,description"
        self.http.responses[("GET", url)] = reply({"key": "HL-5", "fields": {
            "summary": "S", "status": {"name": "To Do"}, "description": "D"}})
        self.assertEqual(self.client.get_issue("HL-5"),
                         {"key": "HL-5", "summary": "S", "status": "To Do", "description": "D"})

    def test_a_404_returns_none_and_other_errors_raise(self) -> None:
        url = ISSUE + "/HL-5?fields=summary,status,description"
        self.http.responses[("GET", url)] = urllib.error.HTTPError(url, 404, "nf", {}, None)
        self.assertIsNone(self.client.get_issue("HL-5"))
        self.http.responses[("GET", url)] = {"status": 404, "body": ""}
        self.assertIsNone(self.client.get_issue("HL-5"))
        self.http.responses[("GET", url)] = urllib.error.HTTPError(url, 500, "bad", {}, None)
        with self.assertRaises(jira.JiraApiError):
            self.client.get_issue("HL-5")


class TestBodyless(ClientCase):
    def test_a_call_with_no_body_sends_no_body(self) -> None:
        self.http.responses[("GET", ISSUE + "/HL-5?fields=summary,status,description")] = reply({"fields": {}})
        self.client.get_issue("HL-5")
        self.assertIsNone(self.http.calls[0]["kwargs"]["data"])
        self.client.live = True
        self.http.responses[("GET", ISSUE + "/HL-5/transitions")] = reply({"transitions": []})
        with self.assertRaises(jira.JiraApiError):
            self.client.move("HL-5", "Done")
        self.assertIsNone(self.http.calls[1]["kwargs"]["data"])


class TestErrors(ClientCase):
    def fail_with(self, error: BaseException) -> str:
        self.http.responses[("PUT", ISSUE + "/HL-5")] = error
        with self.assertRaises(jira.JiraApiError) as caught:
            self.client.update_issue("HL-5", {"summary": "x"})
        return str(caught.exception)

    def test_http_error_names_method_path_and_status(self) -> None:
        text = self.fail_with(urllib.error.HTTPError(ISSUE, 403, "no", {}, None))
        self.assertEqual(text, "PUT /rest/api/2/issue/HL-5 -> 403")

    def test_a_status_in_a_reply_dict_is_an_error_without_its_body(self) -> None:
        marker = "BODY-" + uuid.uuid4().hex
        self.http.responses[("PUT", ISSUE + "/HL-5")] = {"status": 400, "body": marker}
        with self.assertRaises(jira.JiraApiError) as caught:
            self.client.update_issue("HL-5", {"summary": "x"})
        self.assertEqual(str(caught.exception), "PUT /rest/api/2/issue/HL-5 -> 400")
        self.assertNotIn(marker, str(caught.exception))

    def test_path_in_the_message_drops_the_query(self) -> None:
        url = ISSUE + "/HL-5?fields=summary,status,description"
        self.http.responses[("GET", url)] = urllib.error.HTTPError(url, 500, "x", {}, None)
        with self.assertRaises(jira.JiraApiError) as caught:
            self.client.get_issue("HL-5")
        self.assertEqual(str(caught.exception), "GET /rest/api/2/issue/HL-5 -> 500")

    def test_no_answer_errors(self) -> None:
        for error in (urllib.error.URLError("down"), TimeoutError(), OSError("net")):
            self.assertEqual(self.fail_with(error), "PUT /rest/api/2/issue/HL-5 -> no answer")

    def test_redirect_and_host_refusals_become_jira_api_errors(self) -> None:
        text = self.fail_with(registry.RedirectRefused("HTTP 302: no redirects\x1b[0m"))
        self.assertTrue(text.startswith("PUT /rest/api/2/issue/HL-5 -> refused: HTTP 302"), text)
        self.assertNotIn("\x1b", text)
        text = self.fail_with(registry.HostRefused("jira: this host is not on the allowed list"))
        self.assertIn("-> refused: jira: this host", text)

    def test_a_refusal_message_is_capped(self) -> None:
        text = self.fail_with(registry.HostRefused("h" * 1000))
        self.assertLessEqual(len(text), len("PUT /rest/api/2/issue/HL-5 -> refused: ") + 300)

    def test_the_key_never_appears_in_any_error_text(self) -> None:
        errors = (urllib.error.HTTPError(ISSUE, 500, self.secret, {}, None), urllib.error.URLError(self.secret),
                  registry.RedirectRefused("HTTP 301"), TimeoutError(self.secret))
        for error in errors:
            self.assertNotIn(self.secret, self.fail_with(error))

    def test_an_unreadable_reply_is_an_error_without_the_body(self) -> None:
        marker = "BODY-" + uuid.uuid4().hex
        self.http.responses[("PUT", ISSUE + "/HL-5")] = {"status": 200, "body": marker}
        with self.assertRaises(jira.JiraApiError) as caught:
            self.client.update_issue("HL-5", {"summary": "x"})
        self.assertNotIn(marker, str(caught.exception))


class TestPacing(ClientCase):
    def test_calls_are_spaced_at_least_the_write_pace_apart(self) -> None:
        clock = mock.Mock(side_effect=[100.0, 100.1, 100.4, 100.8, 100.9])
        with mock.patch.object(jira.time, "monotonic", clock):
            self.client.post_comment("HL-5", "a")
            self.sleep.assert_not_called()
            self.client.post_comment("HL-5", "b")
            self.assertAlmostEqual(self.sleep.call_args[0][0], 0.2, places=6)
            self.sleep.reset_mock()
            self.client.post_comment("HL-5", "c")
            self.sleep.assert_not_called()
        self.assertEqual(jira.WRITE_PACE_SECONDS, 0.3)

    def test_auth_is_basic_for_login_and_token_and_bearer_for_a_token(self) -> None:
        self.client.post_comment("HL-5", "a")
        self.assertTrue(self.http.calls[0]["kwargs"]["headers"]["Authorization"].startswith("Bearer "))
        basic = jira.JiraClient(ADDRESS, "login@example.invalid:" + self.secret, self.http)
        basic.live = True
        basic.post_comment("HL-5", "a")
        self.assertTrue(self.http.calls[1]["kwargs"]["headers"]["Authorization"].startswith("Basic "))


if __name__ == "__main__":
    unittest.main()
