# Module:      test_plane_forward.py
# Description: Tests for the plane adapter: argument translation, no call without --live, the skip line, not set up (AC-08).
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; the Plane connector is replaced by a recorder or blocked from the network
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import io
import contextlib
import unittest
from unittest import mock

from connector_helpers import assert_no_network
from connectors.tracker import plane_adapter, routes
from connectors.tracker.adapters import RunContext, get_adapter
from tracker_test_support import TrackerCase, create_argv

SKIP = "skip | prefix HL has no Plane project in the settings"


class Recorder:
    def __init__(self, lines: list[str] | None = None, code: int = 0) -> None:
        self.calls: list[tuple[list[str], dict]] = []
        self.lines = lines or []
        self.code = code

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), kwargs))
        for line in self.lines:
            kwargs["out"](line)
        return self.code


class PlaneCase(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        self.run_cli(["route", "add", "HL", "plane"])

    def patched(self, recorder: Recorder):
        return mock.patch.object(plane_adapter.plane_cli, "main", recorder)


class TestTranslation(PlaneCase):
    def test_create_live_drops_live_adds_yes_and_passes_env_and_tickets_root(self) -> None:
        recorder = Recorder(["created | HL-6 | card 6"])
        with self.patched(recorder):
            self.assertEqual(self.run_cli(create_argv("hl", "--live")), 0)
        argv, kwargs = recorder.calls[0]
        self.assertEqual(argv, ["create", "--prefix", "HL", *create_argv("hl")[3:], "--yes"])
        self.assertNotIn("--live", argv)
        self.assertEqual(kwargs["env"], self.env)
        self.assertEqual(kwargs["tickets_root"], self.tickets)
        self.assertNotIn("state_root", kwargs)
        self.assertEqual(self.lines, ["created | HL-6 | card 6"])

    def test_create_upper_cases_the_prefix_in_both_spellings(self) -> None:
        for first in (["--prefix", "hl"], ["--prefix=hl"]):
            recorder = Recorder()
            argv = ["create", *first, *create_argv("x")[3:], "--live"]
            with self.patched(recorder):
                self.assertEqual(self.run_cli(argv), 0)
            sent = recorder.calls[0][0]
            self.assertTrue("HL" in sent or "--prefix=HL" in sent, sent)
            self.assertNotIn("hl", sent)
            self.assertNotIn("--prefix=hl", sent)

    def test_a_prefix_that_does_not_match_the_route_is_stopped_with_no_call(self) -> None:
        recorder = Recorder()
        route = routes.Route("HL", "plane", {}, {}, 1)
        for verb, argv in (("create", create_argv("TG", "--live")[1:]), ("sync", ["TG-1", "--live"]),
                           ("drift", ["HL-1", "TG-2"])):
            lines: list[str] = []
            ctx = RunContext(tuple(argv), route, self.env, lines.append, self.tickets, self.state)
            with self.patched(recorder):
                self.assertEqual(get_adapter("plane").verbs[verb](ctx), 2, verb)
            self.assertEqual(lines, ["stopped | prefix does not match the route"])
        self.assertEqual(recorder.calls, [])

    def test_sync_live_drops_live_and_keeps_the_rest(self) -> None:
        recorder = Recorder(["synced | HL-1"])
        with self.patched(recorder):
            self.assertEqual(self.run_cli(["sync", "hl-1", "--extras", "spec", "--live", "--from-start"]), 0)
        self.assertEqual(recorder.calls[0][0], ["sync", "HL-1", "--extras", "spec", "--from-start"])

    def test_drift_passes_its_arguments_unchanged_and_needs_no_live(self) -> None:
        recorder = Recorder(["wrong_name | HL-1"], code=2)
        with self.patched(recorder):
            self.assertEqual(self.run_cli(["drift", "HL-1"]), 2)
        self.assertEqual(recorder.calls[0][0], ["drift", "HL-1"])
        self.assertEqual(self.lines, ["wrong_name | HL-1"])


class TestNoCallWithoutLive(PlaneCase):
    def test_create_and_sync_without_live_make_no_call(self) -> None:
        recorder = Recorder()
        with self.patched(recorder), assert_no_network():
            self.assertEqual(self.run_cli(create_argv("HL")), 0)
            self.assertEqual(self.lines, ["dry-run | plane has no preview; add --live to send"])
            self.assertEqual(self.run_cli(["sync", "HL-1"]), 0)
            self.assertEqual(self.lines, ["dry-run | plane has no preview; add --live to send"])
        self.assertEqual(recorder.calls, [])
        self.assertEqual(self.folder_names(), [])


class TestSkipLine(PlaneCase):
    def test_the_skip_line_becomes_stopped_with_exit_two(self) -> None:
        for argv in (create_argv("HL", "--live"), ["sync", "HL-1", "--live"], ["drift", "HL-1"]):
            with self.patched(Recorder([SKIP], code=0)):
                self.assertEqual(self.run_cli(argv), 2, argv)
            self.assertEqual(self.lines, ["stopped | prefix HL is routed to plane but has no project in the Plane settings file"])

    def test_other_lines_pass_through_and_the_plane_code_is_kept(self) -> None:
        with self.patched(Recorder(["stopped | settings problem: x"], code=1)):
            self.assertEqual(self.run_cli(["sync", "HL-1", "--live"]), 1)
        self.assertEqual(self.lines, ["stopped | settings problem: x"])


class TestNotSetUp(PlaneCase):
    def test_no_terminal_and_not_set_up_names_the_tracker_and_makes_no_call(self) -> None:
        errors = io.StringIO()
        with assert_no_network() as attempts, contextlib.redirect_stderr(errors):
            codes = [self.run_cli(create_argv("HL", "--live")), self.run_cli(["sync", "HL-1", "--live"]),
                     self.run_cli(["drift", "HL-1"])]
        self.assertEqual(codes, [2, 2, 2])
        self.assertEqual(attempts, [])
        text = errors.getvalue()
        self.assertIn("plane: not set up", text)
        self.assertIn("connect.py on plane", text)
        self.assertEqual(self.folder_names(), [])


if __name__ == "__main__":
    unittest.main()
