# Module:      test_jira_sync.py
# Description: Tests for Jira sync: first sync, new text, no change (AC-05), offsets, extras, status words, scan stops (AC-06), key checks.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; the Jira site is a fake that keeps state, so no network call is made
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import json
import unittest
import uuid
from unittest import mock

from connectors.comms import comms_common
from connectors.tracker import jira_sync
from connectors.tracker.adapters import RunContext
from connectors.tracker.jira_fields import comment_key
from connectors.tracker.outbound_scan import scan_outbound
from connectors.tracker.routes import Route
from connectors.tracker.sync_ledger import SyncLedger, ledger_path, save_ledger
from jira_test_support import JiraSyncCase

SYNC = ["sync", "HL-5", "--live"]
FIRST_LINE = "synced | HL-5 | description=updated status=moved comment=none cut=no first_sync=yes"
SAME_LINE = "synced | HL-5 | description=same status=same comment=none cut=no first_sync=no"
FAKE_CREDENTIAL = "pass" + "word=" + "Zz9Yy8Xx7Ww6Vv5Uu4"


class TestFirstSyncThenChanges(JiraSyncCase):
    def test_ac05_first_sync_then_new_session_text_then_no_change(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.write_session("one", "Old history line.\n")
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertEqual(self.lines, [FIRST_LINE])
        self.assertEqual(self.site.issue["status"], "In Progress")
        self.assertEqual(self.site.comments, [])
        self.assertEqual(self.site.issue["summary"], "A new ticket")
        self.assertIn("state-sha: ", self.site.issue["description"])
        self.write_session("one", "Fresh work today.\n", append=True)
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertEqual(self.lines, ["synced | HL-5 | description=same status=same comment=posted cut=no first_sync=no"])
        self.assertEqual(len(self.site.comments), 1)
        self.assertIn("Fresh work today.", self.site.comments[0])
        self.assertNotIn("Old history line.", self.site.comments[0])
        before = len(self.site.writes())
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertEqual(self.lines, [SAME_LINE])
        self.assertEqual(len(self.site.writes()), before)

    def test_a_second_sync_makes_zero_write_calls(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.write_session("one", "History.\n")
        self.run_cli(SYNC)
        self.site.calls.clear()
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertEqual(self.site.writes(), [])
        self.assertEqual([c["method"] for c in self.site.calls], ["GET"])

    def test_the_description_is_resent_only_when_the_state_file_changes(self) -> None:
        path = self.make_ticket(status="IN_DEV")
        self.run_cli(SYNC)
        path.write_text(path.read_text(encoding="utf-8") + "\nA new note.\n", encoding="utf-8")
        self.site.calls.clear()
        self.run_cli(SYNC)
        self.assertEqual(self.lines, [SAME_LINE.replace("description=same", "description=updated")])
        self.assertEqual([c["method"] for c in self.site.writes()], ["PUT"])

    def test_first_sync_with_the_same_jira_status_makes_no_move_and_no_comment(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.site.issue["status"] = "In Progress"
        self.run_cli(SYNC)
        self.assertEqual(self.lines, [FIRST_LINE.replace("status=moved", "status=same")])
        self.assertEqual(self.site.writes_to("POST"), [])

    def test_first_sync_with_a_different_jira_status_moves_without_a_comment(self) -> None:
        self.make_ticket(status="CLOSED")
        self.run_cli(SYNC)
        self.assertEqual(self.site.issue["status"], "Done")
        self.assertEqual(self.site.comments, [])
        self.assertEqual(len(self.site.writes_to("POST", "/transitions")), 1)

    def test_the_sync_output_never_holds_the_title_or_text(self) -> None:
        marker = "TITLEMARK" + uuid.uuid4().hex[:8]
        self.make_ticket(title=marker, status="IN_DEV")
        self.write_session("one", "Text.\n")
        for argv in (SYNC, ["sync", "HL-5"], SYNC):
            self.run_cli(argv)
            self.assertNotIn(marker, "\n".join(self.lines))
        self.write_session("one", "SESSIONMARK more.\n", append=True)
        self.run_cli(SYNC)
        self.assertNotIn("SESSIONMARK", "\n".join(self.lines))

    def test_a_lower_case_key_is_routed_and_synced(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.assertEqual(self.run_cli(["sync", "hl-5", "--live"]), 0)
        self.assertEqual(self.lines, [FIRST_LINE])


class TestOffsetsAndFromStart(JiraSyncCase):
    def test_the_first_sync_records_the_length_of_each_session_log(self) -> None:
        self.make_ticket()
        self.write_session("a", "12345")
        self.write_session("b", "abc")
        self.run_cli(SYNC)
        self.assertEqual(self.ledger().session_offsets, {"HL-5-session-a.md": 5, "HL-5-session-b.md": 3})

    def test_a_new_log_file_is_sent_whole_and_the_offset_moves_on(self) -> None:
        self.make_ticket()
        self.write_session("a", "12345")
        self.run_cli(SYNC)
        self.write_session("b", "Brand new log.\n")
        self.run_cli(SYNC)
        self.assertEqual(len(self.site.comments), 1)
        self.assertIn("h3. HL-5-session-b.md", self.site.comments[0])
        self.assertEqual(self.ledger().session_offsets["HL-5-session-b.md"], len("Brand new log.\n"))

    def test_from_start_sends_the_whole_history_when_there_is_no_ledger(self) -> None:
        self.make_ticket()
        self.write_session("a", "All of the history.\n")
        self.assertEqual(self.run_cli(SYNC + ["--from-start"]), 0)
        self.assertIn("All of the history.", self.site.comments[0])
        self.assertTrue(self.lines[0].endswith("comment=posted cut=no first_sync=yes"))

    def test_from_start_with_a_ledger_stops_before_any_call(self) -> None:
        self.make_ticket()
        self.run_cli(SYNC)
        self.site.calls.clear()
        self.assertEqual(self.run_cli(SYNC + ["--from-start"]), 2)
        self.assertEqual(self.lines, ["stopped | --from-start is valid only when the ticket has no ledger"])
        self.assertEqual(self.site.calls, [])


class TestExtras(JiraSyncCase):
    def write_files(self) -> None:
        (self.folder / "HL-5-spec.md").write_text(
            "## Requirements\n\nR1 text.\n\n## Acceptance Criteria\n\nAC1 text.\n", encoding="utf-8")
        (self.folder / "HL-5-design.md").write_text(
            "## Implementation Plan\n\n```mermaid\nflowchart TD\n  A --> B\n```\n", encoding="utf-8")

    def test_spec_extras_post_the_sections_and_the_diagram_once(self) -> None:
        self.make_ticket()
        self.write_files()
        self.run_cli(SYNC + ["--extras", "spec"])
        comment = self.site.comments[0]
        for text in ("R1 text.", "AC1 text.", "flowchart TD"):
            self.assertIn(text, comment)
        self.run_cli(SYNC + ["--extras", "spec"])
        self.assertEqual(len(self.site.comments), 1)

    def test_a_missing_spec_file_adds_a_note(self) -> None:
        self.make_ticket()
        self.run_cli(SYNC + ["--extras", "spec"])
        self.assertIn("(extras: HL-5-spec.md not found)", self.site.comments[0])
        self.assertIn("(extras: HL-5-design.md not found)", self.site.comments[0])

    def test_dev_extras_read_the_validation_file_and_note_a_missing_one(self) -> None:
        self.make_ticket()
        self.run_cli(SYNC + ["--extras", "dev"])
        self.assertIn("(extras: HL-5-edge-case-validation.md not found)", self.site.comments[0])
        (self.folder / "HL-5-edge-case-validation.md").write_text("---\nx: y\n---\nRow one passed.\n", encoding="utf-8")
        self.run_cli(SYNC + ["--extras", "dev"])
        self.assertIn("Row one passed.", self.site.comments[1])
        self.assertNotIn("x: y", self.site.comments[1])

    def test_a_long_comment_is_cut_and_says_so(self) -> None:
        self.make_ticket()
        self.write_session("a", "start\n")
        self.run_cli(SYNC)
        self.write_session("a", "word " * 8000, append=True)
        self.run_cli(SYNC)
        self.assertTrue(self.lines[0].endswith("comment=posted cut=yes first_sync=no"))
        self.assertLessEqual(len(self.site.comments[0]), 30000)


class TestStatus(JiraSyncCase):
    def test_a_status_change_moves_and_posts_one_generated_comment(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        path.write_text(path.read_text(encoding="utf-8").replace("status: BACKLOG", "status: IN_DEV"), encoding="utf-8")
        self.run_cli(SYNC)
        self.assertEqual(self.site.issue["status"], "In Progress")
        self.assertEqual(self.site.comments, ["Status: BACKLOG to IN_DEV (board: In Progress) (generated)"])
        self.assertEqual(self.lines, ["synced | HL-5 | description=updated status=moved comment=posted cut=no first_sync=no"])

    def test_a_blocked_word_adds_the_current_state_section(self) -> None:
        path = self.make_ticket(status="IN_DEV")
        self.run_cli(SYNC)
        path.write_text(path.read_text(encoding="utf-8").replace("status: IN_DEV", "status: QA_BLOCKED"), encoding="utf-8")
        self.run_cli(SYNC)
        self.assertIn("Current state:", self.site.comments[0])
        self.assertIn("Nothing built.", self.site.comments[0])

    def test_a_status_comment_key_in_posted_keys_is_not_posted_twice(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        path.write_text(path.read_text(encoding="utf-8").replace("status: BACKLOG", "status: IN_DEV"), encoding="utf-8")
        sha = comment_key(path.read_text(encoding="utf-8"))
        ledger = self.ledger()
        ledger.posted_keys.append(comment_key(f"status|BACKLOG|IN_DEV|{sha}"))
        save_ledger(ledger_path(self.state / "tracker", "HL-5"), ledger)
        self.run_cli(SYNC)
        self.assertEqual(self.site.issue["status"], "In Progress")
        self.assertEqual(self.site.comments, [])

    def test_a_failed_comment_after_a_move_does_not_move_again_on_retry(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        path.write_text(path.read_text(encoding="utf-8").replace("status: BACKLOG", "status: IN_DEV"), encoding="utf-8")
        self.site.no_self_transition = True
        self.site.fail_comment = True
        self.assertEqual(self.run_cli(SYNC), 3)
        self.assertEqual(self.site.issue["status"], "In Progress")
        self.assertEqual(self.ledger().status_word, "BACKLOG")
        self.site.fail_comment = False
        self.site.calls.clear()
        self.assertEqual(self.run_cli(SYNC), 0)
        self.assertEqual(self.site.writes_to("POST", "/transitions"), [])
        self.assertEqual(self.site.comments, ["Status: BACKLOG to IN_DEV (board: In Progress) (generated)"])

    def test_a_status_name_that_differs_only_in_case_is_not_moved(self) -> None:
        self.run_cli(["route", "add", "HL", "jira", "--status", "IN_DEV=in progress"])
        self.make_ticket(status="IN_DEV")
        self.site.issue["status"] = "In Progress"
        self.run_cli(SYNC)
        self.assertEqual(self.site.writes_to("POST", "/transitions"), [])
        self.assertIn("status=same", self.lines[0])

    def test_no_transition_to_the_status_exits_three_and_lists_cleaned_names(self) -> None:
        self.run_cli(["route", "add", "HL", "jira", "--status", "IN_DEV=Nowhere"])
        self.make_ticket(status="IN_DEV")
        self.site.transitions["5"] = "Bad\x1b[0mName"
        self.assertEqual(self.run_cli(SYNC), 3)
        self.assertEqual(self.lines, ["stopped | HL-5 has no transition to Nowhere; available: "
                                      "To Do, In Progress, Done, Review, Bad[0mName"])

    def test_an_unknown_word_gives_unknown_exit_two_and_other_steps_still_run(self) -> None:
        self.make_ticket(status="WEIRD_WORD")
        self.write_session("a", "old\n")
        self.run_cli(SYNC)
        self.write_session("a", "new text\n", append=True)
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["synced | HL-5 | description=same status=unknown:WEIRD_WORD comment=posted "
                                      "cut=no first_sync=no"])
        self.assertEqual(self.site.issue["description"].count("state-sha: "), 1)
        self.assertIsNone(self.ledger().status_word)

    def test_a_route_status_override_wins_over_the_defaults(self) -> None:
        self.run_cli(["route", "add", "HL", "jira", "--status", "IN_DEV=Done"])
        self.make_ticket(status="IN_DEV")
        self.run_cli(SYNC)
        self.assertEqual(self.site.issue["status"], "Done")

    def test_the_status_is_read_from_frontmatter_and_from_a_body_status_line(self) -> None:
        self.make_ticket(status="CLOSED")
        self.run_cli(SYNC)
        self.assertEqual(self.site.issue["status"], "Done")
        self.make_ticket(status="DESIGN_COMPLETE", status_line=True)
        self.site.issue["status"] = "To Do"
        self.run_cli(["sync", "HL-5", "--live"])
        self.assertEqual(self.site.issue["status"], "In Progress")
        self.assertEqual(self.ledger().status_word, "DESIGN_COMPLETE")


class TestPriority(JiraSyncCase):
    def sent_fields(self) -> dict:
        return json.loads(self.site.writes_to("PUT")[0]["kwargs"]["data"])["fields"]

    def test_a_mapped_priority_is_sent(self) -> None:
        self.make_ticket(priority="P1")
        self.run_cli(SYNC)
        self.assertEqual(self.sent_fields()["priority"], {"name": "High"})

    def test_an_unmapped_priority_is_skipped(self) -> None:
        self.make_ticket(priority="P9")
        self.run_cli(SYNC)
        self.assertNotIn("priority", self.sent_fields())
        self.assertEqual(sorted(self.sent_fields()), ["description", "summary"])


class TestNotLiveAndScan(JiraSyncCase):
    def scanned(self) -> list[str]:
        seen: list[str] = []
        patcher = mock.patch.object(jira_sync, "scan_outbound", lambda text: (seen.append(text), scan_outbound(text))[1])
        patcher.start()
        self.addCleanup(patcher.stop)
        return seen

    def test_ac06_without_live_no_write_call_and_no_ledger_and_a_plan_is_printed(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.write_session("a", "old\n")
        self.client.live = True
        self.assertEqual(self.run_cli(["sync", "HL-5"]), 0)
        self.assertEqual(self.site.writes(), [])
        self.assertIsNone(self.ledger())
        self.assertEqual(self.lines[0], "dry-run | HL-5 | description=would-update status=would-move comment=none "
                                        "cut=no first_sync=yes")
        self.assertEqual(self.lines[1:], ["  would | update HL-5: description, priority, summary", "  would | move HL-5 to In Progress"])

    def test_ac06_the_scanned_text_is_the_exact_text_sent(self) -> None:
        self.make_ticket(status="BACKLOG", scope="line {brace} and **bold**")
        self.write_session("a", "start\n")
        seen = self.scanned()
        self.run_cli(SYNC)
        fields = json.loads(self.site.writes_to("PUT")[0]["kwargs"]["data"])["fields"]
        self.assertEqual(seen, [fields["summary"] + "\n" + fields["description"]])
        self.write_session("a", "A `code` and {x}\n", append=True)
        self.run_cli(SYNC)
        self.assertEqual(seen[1:], [self.site.comments[0]])
        self.assertIn("{{code}}", self.site.comments[0])

    def test_ac06_the_status_comment_and_the_extras_are_scanned_as_sent(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        seen = self.scanned()
        path.write_text(path.read_text(encoding="utf-8").replace("status: BACKLOG", "status: IN_DEV"), encoding="utf-8")
        (self.folder / "HL-5-spec.md").write_text("## Requirements\n\nR1.\n", encoding="utf-8")
        self.run_cli(SYNC + ["--extras", "spec"])
        self.assertEqual(seen[1], self.site.comments[0])
        self.assertEqual(seen[2], self.site.comments[1])
        self.assertIn("R1.", seen[2])

    def test_ac06_a_secret_in_new_session_text_stops_and_the_comment_step_is_unchanged(self) -> None:
        self.make_ticket(status="IN_DEV")
        self.write_session("a", "old\n")
        self.run_cli(SYNC)
        saved = self.ledger()
        self.write_session("a", "token " + FAKE_CREDENTIAL + "\n", append=True)
        self.site.calls.clear()
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | secret:CREDENTIAL in comment text; nothing sent"])
        self.assertEqual(self.site.writes(), [])
        self.assertEqual(self.ledger(), saved)
        self.assertNotIn(FAKE_CREDENTIAL, "\n".join(self.lines))

    def test_ac06_a_secret_in_the_scope_stops_the_description_and_nothing_is_sent(self) -> None:
        self.make_ticket(scope=FAKE_CREDENTIAL)
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | secret:CREDENTIAL in summary or description; nothing sent"])
        self.assertEqual(self.site.writes(), [])
        self.assertIsNone(self.ledger())

    def test_ac06_phi_in_the_title_stops_with_a_label(self) -> None:
        self.make_ticket(title="Patient SSN 123" + "-45-" + "6789 note")
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertTrue(self.lines[0].startswith("stopped | phi:SSN"), self.lines)
        self.assertNotIn("6789", self.lines[0])

    def test_ac06_a_secret_in_the_status_comment_stops_before_the_move(self) -> None:
        path = self.make_ticket(status="BACKLOG")
        self.run_cli(SYNC)
        text = path.read_text(encoding="utf-8").replace("status: BACKLOG", "status: QA_BLOCKED")
        text = text.replace("Opened 2026-01-02. Nothing built.", FAKE_CREDENTIAL)
        path.write_text(text, encoding="utf-8")
        self.site.calls.clear()
        with mock.patch.object(jira_sync, "scan_outbound",
                               lambda body: "secret:CREDENTIAL" if body.startswith("Status:") else None):
            self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | secret:CREDENTIAL in status comment; nothing sent"])
        self.assertEqual(self.site.writes_to("POST"), [])
        self.assertEqual(self.ledger().status_word, "BACKLOG")

    def test_ac06_a_scan_that_cannot_run_fails_closed(self) -> None:
        self.make_ticket(status="IN_DEV")
        with mock.patch.object(comms_common.vault_write_scan, "scan_or_none", return_value=None):
            self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | scan-unavailable; nothing sent"])
        self.assertEqual(self.site.writes(), [])


class TestStopsAndKeys(JiraSyncCase):
    def context(self, key: str) -> RunContext:
        route = Route("HL", "jira", {}, {}, 1)
        return RunContext((key, "--live"), route, self.env, self.lines.append, self.tickets, self.state / "tracker")

    def test_a_missing_jira_issue_stops_with_the_key(self) -> None:
        self.make_ticket()
        self.site.missing = True
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | no Jira issue HL-5"])
        self.assertEqual(self.site.writes(), [])

    def test_a_key_that_is_not_prefix_dash_ascii_digits_makes_no_call_and_builds_no_path(self) -> None:
        self.make_ticket()
        for bad in ("HL-5/../x", "HL-5?x=1", "HL-" + chr(0x665), "HL-", "ZZ-5", "hl-5", "HL-5 "):
            self.lines.clear()
            self.assertEqual(jira_sync.run_sync(self.context(bad), self.client), 2, bad)
            self.assertEqual(self.lines, ["stopped | not a ticket id for this route"], bad)
        self.assertEqual(self.site.calls, [])
        self.assertFalse((self.state / "tracker").exists())

    def test_a_broken_ledger_exits_two_through_the_cli_with_a_stopped_line(self) -> None:
        self.make_ticket()
        path = ledger_path(self.state / "tracker", "HL-5")
        path.parent.mkdir(parents=True)
        path.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | sync_ledger.json is not valid JSON"])
        self.assertEqual(self.site.writes(), [])

    def test_a_ledger_with_a_wrong_type_exits_two(self) -> None:
        self.make_ticket()
        path = ledger_path(self.state / "tracker", "HL-5")
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"ticket_id": 1}), encoding="utf-8")
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertTrue(self.lines[0].startswith("stopped | sync_ledger.json"))

    def test_no_vault_folder_exits_two(self) -> None:
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | no vault folder for HL-5"])
        self.assertEqual(self.site.calls, [])

    def test_a_bad_state_file_exits_two_with_a_stopped_line(self) -> None:
        path = self.make_ticket()
        path.write_text("no frontmatter here", encoding="utf-8")
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertTrue(self.lines[0].startswith("stopped | "))
        self.assertEqual(self.site.calls, [])

    def test_a_ledger_written_by_create_still_reports_first_sync_yes(self) -> None:
        self.make_ticket(status="IN_DEV")
        save_ledger(ledger_path(self.state / "tracker", "HL-5"),
                    SyncLedger("HL-5", "HL-5", None, None, {}, []))
        self.run_cli(SYNC)
        self.assertEqual(self.lines, [FIRST_LINE])
        self.run_cli(SYNC)
        self.assertEqual(self.lines, [SAME_LINE])
        self.assertEqual(self.run_cli(SYNC + ["--from-start"]), 2)

    def test_a_jira_error_exits_three(self) -> None:
        self.make_ticket()
        self.site.request = lambda method, url, **kw: (_ for _ in ()).throw(OSError("x"))
        self.assertEqual(self.run_cli(SYNC), 3)
        self.assertEqual(self.lines, ["stopped | GET /rest/api/2/issue/HL-5 -> no answer"])


if __name__ == "__main__":
    unittest.main()
