# Module:      test_jira_drift.py
# Description: Tests for Jira drift (AC-07): no write call, line shapes, exit codes, no ticket text in output, unmapped word skipped.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; the Jira site is a fake that keeps state, so no network call is made
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import unittest
import uuid

from connectors.tracker import jira_drift
from connectors.tracker.adapters import RunContext
from connectors.tracker.jira_fields import comment_key
from connectors.tracker.routes import Route
from jira_test_support import JiraSyncCase

SYNC = ["sync", "HL-5", "--live"]
DRIFT = ["drift", "HL-5"]


class DriftCase(JiraSyncCase):
    def synced(self, **ticket: str) -> None:
        self.make_ticket(**ticket)
        self.assertEqual(self.run_cli(SYNC), 0)
        self.site.calls.clear()

    def drift(self, *keys: str) -> int:
        code = self.run_cli(["drift", *(keys or ("HL-5",))])
        self.assertEqual(self.site.writes(), [])
        return code


class TestDriftLines(DriftCase):
    def test_ac07_a_synced_ticket_has_no_drift(self) -> None:
        self.synced(status="IN_DEV")
        self.assertEqual(self.drift(), 0)
        self.assertEqual(self.lines, [])

    def test_ac07_a_missing_issue(self) -> None:
        self.make_ticket()
        self.site.missing = True
        self.assertEqual(self.drift(), 2)
        self.assertEqual(self.lines, ["missing_issue | HL-5"])

    def test_ac07_a_wrong_name(self) -> None:
        self.synced()
        self.site.issue["summary"] = "Renamed in Jira"
        self.assertEqual(self.drift(), 2)
        self.assertEqual(self.lines, ["wrong_name | HL-5"])

    def test_ac07_a_wrong_description_shows_both_hashes(self) -> None:
        path = self.make_ticket()
        self.site.issue["summary"] = "A new ticket"
        self.site.issue["description"] = "no hash here"
        self.assertEqual(self.drift(), 2)
        file_sha = comment_key(path.read_text(encoding="utf-8"))
        self.assertEqual(self.lines, [f"wrong_description | HL-5 | jira none file {file_sha}"])

    def test_ac07_the_last_state_sha_in_the_description_is_the_one_compared(self) -> None:
        path = self.make_ticket()
        sha = comment_key(path.read_text(encoding="utf-8"))
        self.site.issue.update(summary="A new ticket", description=f"state-sha: aaaaaaaaaaaa\n\nstate-sha: {sha}")
        self.assertEqual(self.drift(), 0)
        self.assertEqual(self.lines, [])

    def test_ac07_a_wrong_status_shows_both_names(self) -> None:
        self.synced(status="IN_DEV")
        self.site.issue["status"] = "To Do"
        self.assertEqual(self.drift(), 2)
        self.assertEqual(self.lines, ["wrong_status | HL-5 | jira To Do vault In Progress"])

    def test_ac07_jira_names_are_cleaned_before_they_print(self) -> None:
        self.synced(status="IN_DEV")
        self.site.issue["status"] = "Be\x1b[31mad" + "x" * 100
        self.drift()
        self.assertNotIn("\x1b", self.lines[0])
        self.assertLessEqual(len(self.lines[0]), len("wrong_status | HL-5 | jira  vault In Progress") + 60)

    def test_ac07_a_route_override_is_the_vault_name(self) -> None:
        self.run_cli(["route", "add", "HL", "jira", "--status", "IN_DEV=Review"])
        self.synced(status="IN_DEV")
        self.assertEqual(self.drift(), 0)
        self.site.issue["status"] = "In Progress"
        self.assertEqual(self.drift(), 2)
        self.assertEqual(self.lines, ["wrong_status | HL-5 | jira In Progress vault Review"])

    def test_a_non_text_description_counts_as_no_hash(self) -> None:
        path = self.make_ticket()
        self.site.issue.update(summary="A new ticket", description={"type": "doc"})
        self.assertEqual(self.drift(), 2)
        file_sha = comment_key(path.read_text(encoding="utf-8"))
        self.assertEqual(self.lines, [f"wrong_description | HL-5 | jira none file {file_sha}"])

    def test_a_status_name_that_differs_only_in_case_is_no_drift(self) -> None:
        self.run_cli(["route", "add", "HL", "jira", "--status", "IN_DEV=in progress"])
        self.make_ticket(status="IN_DEV")
        self.site.issue["status"] = "In Progress"
        self.run_cli(SYNC)
        self.site.calls.clear()
        self.assertEqual(self.drift(), 0)
        self.assertEqual(self.lines, [])

    def test_drift_of_a_jira_key_and_a_local_key_goes_to_two_adapters(self) -> None:
        self.synced(status="IN_DEV")
        self.site.issue["status"] = "To Do"
        self.assertEqual(self.drift("HL-5", "TG-2"), 2)
        self.assertEqual(self.lines, ["wrong_status | HL-5 | jira To Do vault In Progress",
                                      "local | TG-2 | nothing to sync"])
        self.assertEqual([c["method"] for c in self.site.calls], ["GET"])

    def test_ac07_an_unmapped_word_skips_the_status_check(self) -> None:
        self.make_ticket(status="WEIRD_WORD")
        sha = comment_key((self.folder / "HL-5-state.md").read_text(encoding="utf-8"))
        self.site.issue.update(summary="A new ticket", status="Anything", description=f"state-sha: {sha}")
        self.assertEqual(self.drift(), 0)
        self.assertEqual(self.lines, [])

    def test_ac07_several_differences_print_several_lines_and_exit_two(self) -> None:
        self.synced(status="IN_DEV")
        self.site.issue.update(summary="Other", status="Done", description="x")
        self.assertEqual(self.drift(), 2)
        self.assertEqual([line.split(" | ")[0] for line in self.lines], ["wrong_name", "wrong_description", "wrong_status"])

    def test_ac07_each_key_is_checked_and_a_clean_key_adds_no_line(self) -> None:
        self.synced(status="IN_DEV")
        self.assertEqual(self.drift("HL-5", "HL-6"), 2)
        self.assertEqual(self.lines, ["stopped | no vault folder for HL-6"])

    def test_ac07_the_drift_output_never_holds_the_title(self) -> None:
        marker = "TITLEMARK" + uuid.uuid4().hex[:8]
        self.synced(title=marker)
        self.site.issue.update(summary="Other", description="x", status="Done")
        self.drift()
        self.assertTrue(self.lines)
        self.assertNotIn(marker, "\n".join(self.lines))
        self.assertNotIn("Other", "\n".join(self.lines))

    def test_drift_makes_only_read_calls(self) -> None:
        self.synced()
        self.client.live = True
        self.site.issue.update(summary="Other", description="x", status="Done")
        self.drift()
        self.assertEqual({c["method"] for c in self.site.calls}, {"GET"})


class TestDriftKeys(DriftCase):
    def test_a_bad_key_makes_no_call(self) -> None:
        route = Route("HL", "jira", {}, {}, 1)
        for bad in ("HL-5/../x", "HL-" + chr(0x665), "ZZ-5", "hl-5"):
            self.lines.clear()
            ctx = RunContext((bad,), route, self.env, self.lines.append, self.tickets, self.state / "tracker")
            self.assertEqual(jira_drift.run_drift(ctx, self.client), 2, bad)
            self.assertEqual(self.lines, ["stopped | not a ticket id for this route"], bad)
        self.assertEqual(self.site.calls, [])

    def test_a_jira_error_exits_three(self) -> None:
        self.make_ticket()
        self.site.request = lambda method, url, **kw: (_ for _ in ()).throw(OSError("x"))
        self.assertEqual(self.run_cli(DRIFT), 3)
        self.assertEqual(self.lines, ["stopped | GET /rest/api/2/issue/HL-5 -> no answer"])

    def test_a_local_prefix_still_goes_to_the_local_adapter(self) -> None:
        self.assertEqual(self.run_cli(["drift", "TG-1"]), 0)
        self.assertEqual(self.lines, ["local | TG-1 | nothing to sync"])
        self.assertEqual(self.site.calls, [])


if __name__ == "__main__":
    unittest.main()
