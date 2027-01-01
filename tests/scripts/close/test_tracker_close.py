"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/tracker_close.py (AC-06, REQ-06 tracker part, REQ-17; VS-03 to VS-06)
Ticket: TG-21 (B-10)
ChangeLog:
  - Created.

Every case runs in process against a fake vault in scratch. A fake tracker adapter counts its calls.
Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.REPO, "scripts"))
sys.path.insert(0, helpers.CLOSE_DIR)

import tracker_close  # noqa: E402
from connectors.tracker import adapters  # noqa: E402
from core.paths import folder_name  # noqa: E402

KEY = "ZZ-1"
PREFIX = "ZZ"
FAKE = "fakez"
OUTCOME = "Merged and verified."
OK, USAGE = 0, 2
EXIT_TRACKER = 3
STATE_TEXT = (
    "---\nticket: ZZ-1\ntitle: \"Fake ticket\"\nstatus: SHIPPED\nterminal_status: SHIPPED 2026-12-31\n---\n"
    "Status: SHIPPED\n\n## Current state\nAll work is merged.\nNothing is open.\n\n## Next\nNone\n"
)


class FakeTracker:
    """A fake adapter. It counts sync calls and returns the exit code it is told to."""

    def __init__(self, code: int = OK, raises: bool = False) -> None:
        self.calls = 0
        self.code = code
        self.raises = raises

    def sync(self, ctx: adapters.RunContext) -> int:
        self.calls += 1
        if self.raises:
            raise RuntimeError("boom")
        name = ctx.route.statuses.get("SHIPPED", "Done")
        ctx.out("synced | %s | status=%s comment=posted" % (ctx.argv[0], name))
        return self.code


class TrackerCloseCase(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        patcher = mock.patch.dict(os.environ, self.fake.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        tickets = os.path.join(self.fake.vault, folder_name("tickets", self.fake.env), PREFIX, KEY)
        os.makedirs(tickets)
        with open(os.path.join(tickets, KEY + "-state.md"), "w", encoding="utf-8") as handle:
            handle.write(STATE_TEXT)
        self.addCleanup(adapters._ADAPTERS.pop, FAKE, None)

    def route(self, tracker: str = FAKE, statuses: dict | None = None) -> None:
        path = os.path.join(self.fake.state, "config", "tracker-routes.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        route = {"tracker": tracker, "statuses": statuses or {}}
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"routes": {PREFIX: route}}, handle)

    def rules(self, comment: str | None, status: str | None) -> None:
        for key, value in (("tracker_comment", comment), ("tracker_status", status)):
            if value is not None:
                tracker_close.close_rules.set(PREFIX, key, value)

    def adapter(self, **kwargs: object) -> FakeTracker:
        fake = FakeTracker(**kwargs)  # type: ignore[arg-type]
        adapters.register_adapter(adapters.Adapter(FAKE, {"sync": fake.sync}))
        return fake

    def run_close(self, *extra: str) -> tuple[int, list[str]]:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = tracker_close.main([KEY, "--outcome", OUTCOME, *extra])
        return code, buffer.getvalue().splitlines()

    def assertNoTraceback(self, lines: list[str]) -> None:
        self.assertFalse(any("Traceback" in line for line in lines))

    def draft_printed(self, lines: list[str]) -> bool:
        return any(line.startswith("draft for ZZ-1") for line in lines) and OUTCOME in "\n".join(lines)


class AutoMode(TrackerCloseCase):
    def test_both_auto_makes_one_call_and_one_line(self) -> None:
        self.route()
        self.rules("auto", "auto")
        fake = self.adapter()
        code, lines = self.run_close()
        self.assertEqual((code, fake.calls), (OK, 1))
        self.assertEqual(len(lines), 1)
        self.assertTrue(lines[0].startswith("tracker: posted | ZZ-1 | synced | ZZ-1"), lines)

    def test_posted_line_carries_the_route_status_name(self) -> None:
        self.route(statuses={"SHIPPED": "Shipped Out"})
        self.rules("auto", "auto")
        self.adapter()
        _, lines = self.run_close()
        self.assertIn("status=Shipped Out", lines[0])

    def test_failed_post_gives_the_draft_and_exit_zero(self) -> None:
        self.route()
        self.rules("auto", "auto")
        fake = self.adapter(code=EXIT_TRACKER)
        code, lines = self.run_close()
        self.assertEqual((code, fake.calls), (OK, 1))
        self.assertTrue(self.draft_printed(lines))
        self.assertIn("tracker: draft instead (sync exit 3)", lines)
        self.assertNoTraceback(lines)

    def test_exception_in_the_tracker_gives_the_draft(self) -> None:
        self.route()
        self.rules("auto", "auto")
        self.adapter(raises=True)
        code, lines = self.run_close()
        self.assertEqual(code, OK)
        self.assertTrue(self.draft_printed(lines))
        self.assertIn("tracker: draft instead (tracker error RuntimeError)", lines)

    def test_forced_import_failure_gives_the_draft(self) -> None:
        self.route()
        self.rules("auto", "auto")
        fake = self.adapter()
        with mock.patch.dict(sys.modules, {"connectors.tracker.cli": None}):
            code, lines = self.run_close()
        self.assertEqual((code, fake.calls), (OK, 0))
        self.assertTrue(self.draft_printed(lines))
        self.assertIn("tracker: draft instead (tracker not available)", lines)

    def test_local_route_gives_the_draft_and_no_call(self) -> None:
        self.rules("auto", "auto")
        fake = self.adapter()
        code, lines = self.run_close()
        self.assertEqual((code, fake.calls), (OK, 0))
        self.assertTrue(self.draft_printed(lines))
        self.assertIn("tracker: draft instead (local route)", lines)

    def test_unregistered_tracker_gives_the_draft(self) -> None:
        self.route(tracker="ghost")
        self.rules("auto", "auto")
        code, lines = self.run_close()
        self.assertEqual(code, OK)
        self.assertTrue(self.draft_printed(lines))
        self.assertNoTraceback(lines)

    def test_secret_in_the_outcome_blocks_the_post(self) -> None:
        self.route()
        self.rules("auto", "auto")
        fake = self.adapter()
        secret = "pass" + "word=" + "Zz9Yy8Xx7Ww6Vv5Uu4"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = tracker_close.main([KEY, "--outcome", "done " + secret])
        out = buffer.getvalue()
        self.assertEqual((code, fake.calls), (OK, 0))
        self.assertIn("draft withheld: secret:", out)
        self.assertNotIn("Zz9Yy8", out)


class DraftMode(TrackerCloseCase):
    def test_draft_rules_make_zero_calls_and_print_the_draft(self) -> None:
        self.route(statuses={"SHIPPED": "Shipped Out"})
        self.rules("draft", "draft")
        fake = self.adapter(raises=True)
        code, lines = self.run_close("--old", "QA_APPROVED")
        self.assertEqual((code, fake.calls), (OK, 0))
        self.assertTrue(self.draft_printed(lines))
        text = "\n".join(lines)
        self.assertIn("Status: QA_APPROVED to SHIPPED (board: Shipped Out)", text)
        self.assertIn("All work is merged.", text)
        self.assertNoTraceback(lines)

    def test_mixed_rules_make_zero_calls(self) -> None:
        self.route()
        self.rules("auto", "draft")
        fake = self.adapter()
        _, lines = self.run_close()
        self.assertEqual(fake.calls, 0)
        self.assertTrue(self.draft_printed(lines))
        self.assertEqual(tracker_close.decide_mode(PREFIX), "draft")

    def test_one_rule_missing_prints_the_store_line_for_it(self) -> None:
        self.route()
        self.rules("auto", None)
        fake = self.adapter()
        _, lines = self.run_close()
        self.assertEqual(fake.calls, 0)
        self.assertIn("no rule stored: tg-close-tool close_rules set ZZ tracker_status auto", lines)
        self.assertFalse(any("tracker_comment auto" in line for line in lines))

    def test_no_rules_prints_both_store_lines(self) -> None:
        self.route()
        fake = self.adapter()
        _, lines = self.run_close()
        self.assertEqual(fake.calls, 0)
        self.assertIn("no rule stored: tg-close-tool close_rules set ZZ tracker_comment auto", lines)
        self.assertIn("no rule stored: tg-close-tool close_rules set ZZ tracker_status auto", lines)
        self.assertTrue(self.draft_printed(lines))

    def test_stored_rule_is_not_asked_for_again(self) -> None:
        self.rules("draft", "draft")
        _, lines = self.run_close()
        self.assertFalse(any(line.startswith("no rule stored") for line in lines))

    def test_corrupt_rules_file_gives_the_draft(self) -> None:
        self.route()
        path = os.path.join(self.fake.state, "config", "close-rules.json")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write("{not json")
        fake = self.adapter()
        code, lines = self.run_close()
        self.assertEqual((code, fake.calls), (OK, 0))
        self.assertTrue(self.draft_printed(lines))

    def test_secret_in_the_draft_is_withheld(self) -> None:
        self.rules("draft", "draft")
        secret = "pass" + "word=" + "Zz9Yy8Xx7Ww6Vv5Uu4"
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            code = tracker_close.main([KEY, "--outcome", secret])
        self.assertEqual(code, OK)
        self.assertIn("draft withheld: secret:", buffer.getvalue())
        self.assertNotIn("Zz9Yy8", buffer.getvalue())


class TrackerPackageMissing(TrackerCloseCase):
    """The outbound scan lives in the tracker package. When it cannot import, a local scan decides."""

    BLOCK = {"connectors.tracker.outbound_scan": None}

    def test_draft_prints_when_the_scan_import_fails(self) -> None:
        self.rules("draft", "draft")
        with mock.patch.dict(sys.modules, self.BLOCK):
            code, lines = self.run_close()
        self.assertEqual(code, OK)
        self.assertTrue(self.draft_printed(lines))
        self.assertFalse(any(line.startswith("draft withheld") for line in lines))

    def test_fake_token_is_withheld_with_a_label_only(self) -> None:
        self.rules("draft", "draft")
        token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
        with mock.patch.dict(sys.modules, self.BLOCK):
            code, lines = self.run_close()
            buffer = io.StringIO()
            with contextlib.redirect_stdout(buffer):
                code = tracker_close.main([KEY, "--outcome", "done " + token])
        out = buffer.getvalue()
        self.assertEqual(code, OK)
        self.assertIn("draft withheld: local scan:", out)
        self.assertNotIn("draft for ZZ-1", out)
        self.assertNotIn(token[4:], out)

    def test_no_network_call_is_made(self) -> None:
        self.rules("draft", "draft")
        fake = self.adapter()
        with mock.patch.dict(sys.modules, self.BLOCK):
            self.run_close()
        self.assertEqual(fake.calls, 0)


class Arguments(TrackerCloseCase):
    def test_bad_key_exits_two(self) -> None:
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(tracker_close.main(["not-a-key"]), USAGE)

    def test_dispatcher_run_has_no_traceback(self) -> None:
        result = self.fake.dispatch("tracker_close", KEY, "--outcome", OUTCOME)
        self.assertEqual(result.returncode, OK, result.stderr)
        self.assertNotIn("Traceback", result.stdout + result.stderr)
        self.assertIn("tracker: draft instead", result.stdout)


if __name__ == "__main__":
    unittest.main()
