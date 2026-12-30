# Module:      test_dispatch.py
# Description: Tests for the dispatcher: local fallback with no network (AC-01), a fake adapter (AC-03), bad tokens, per key drift.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; temp folders, the network is blocked
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import unittest

from connector_helpers import assert_no_network
from connectors.tracker import adapters, args, routes
from connectors.tracker.adapters import Adapter, RunContext, register_adapter
from connectors.tracker.routes import Route, RouteError
from tracker_test_support import TrackerCase, create_argv


class TestLocalFallback(TrackerCase):
    def test_no_route_means_local_and_no_network_call(self) -> None:
        with assert_no_network():
            self.assertEqual(self.run_cli(create_argv("TG")), 0)
            self.assertEqual(self.run_cli(["sync", "TG-1"]), 0)
            self.assertEqual(self.run_cli(["drift", "TG-1"]), 0)
        self.assertEqual(self.lines, ["local | TG-1 | nothing to sync"])

    def test_create_output_names_the_tracker_so_a_typo_prefix_is_visible(self) -> None:
        self.assertEqual(self.run_cli(create_argv("HLL")), 0)
        self.assertEqual(self.lines, ["created | HLL-1 | local"])

    def test_a_local_route_behaves_the_same(self) -> None:
        self.run_cli(["route", "add", "TG", "local"])
        with assert_no_network():
            self.assertEqual(self.run_cli(create_argv("tg")), 0)
        self.assertEqual(self.lines, ["created | TG-1 | local"])

    def test_the_live_flag_is_accepted_and_ignored_by_local(self) -> None:
        with assert_no_network():
            self.assertEqual(self.run_cli(create_argv("TG", "--live")), 0)
            self.assertEqual(self.run_cli(["sync", "tg-1", "--live"]), 0)
        self.assertEqual(self.lines, ["local | TG-1 | nothing to sync"])


class TestBadInput(TrackerCase):
    def test_an_unknown_verb_stops_with_exit_two(self) -> None:
        for argv in ([], ["fly"], ["--help-me"]):
            self.assertEqual(self.run_cli(argv), 2)
            self.assertEqual(self.lines, ["stopped | verb must be one of create, sync, drift, route"])

    def test_a_token_that_is_not_a_key_stops_without_a_crash(self) -> None:
        for argv in (["sync", "nonsense"], ["sync", "--live"], ["drift", "12"], ["create", "--title", "x"], ["drift"]):
            self.assertEqual(self.run_cli(argv), 2, argv)
            self.assertEqual(self.lines, ["stopped | not a ticket id or missing --prefix"], argv)

    def test_prefix_equals_form_is_read(self) -> None:
        argv = ["create", "--prefix=tg", *create_argv("x")[3:]]
        self.assertEqual(self.run_cli(argv), 0)
        self.assertEqual(self.lines, ["created | TG-1 | local"])

    def test_an_argparse_error_returns_its_code(self) -> None:
        self.assertEqual(self.run_cli(["create", "--prefix", "TG"]), 2)
        self.assertEqual(self.folder_names(), [])


class TestPrefixMustMatchTheRoute(TrackerCase):
    def test_an_abbreviated_option_cannot_change_the_prefix(self) -> None:
        argv = ["create", "--prefix", "TG", "--pre", "HL", *create_argv("x")[3:]]
        self.assertEqual(self.run_cli(argv), 2)
        self.assertEqual(self.folder_names(), [])

    def test_each_parser_refuses_abbreviations(self) -> None:
        for parser, argv in ((args.build_create_parser("t"), ["--pre", "A"]),
                             (args.build_sync_parser("t"), ["TG-1", "--ext", "spec"]),
                             (args.build_sync_parser("t"), ["TG-1", "--from", "x"])):
            with self.assertRaises(SystemExit):
                parser.parse_args(argv)

    def test_local_adapter_stops_when_the_parsed_prefix_is_not_the_route(self) -> None:
        route = routes.Route("TG", "local", {}, {}, 1)
        cases = (("create", create_argv("HL")[1:]), ("sync", ["HL-1"]), ("drift", ["TG-1", "HL-2"]))
        for verb, argv in cases:
            lines: list[str] = []
            ctx = RunContext(tuple(argv), route, self.env, lines.append, self.tickets, self.state)
            self.assertEqual(adapters.get_adapter("local").verbs[verb](ctx), 2, verb)
            self.assertEqual(lines, ["stopped | prefix does not match the route"])
        self.assertEqual(self.folder_names(), [])

    def test_a_key_followed_by_a_newline_is_not_a_key(self) -> None:
        self.assertEqual(self.run_cli(["sync", "TG-1\n"]), 2)
        self.assertEqual(self.lines, ["stopped | not a ticket id or missing --prefix"])


class FakeTracker:
    """A test tracker added with one registration call; it records what the dispatcher hands it."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, RunContext]] = []

    def verb(self, name: str, code: int = 0):
        def run(ctx: RunContext) -> int:
            self.calls.append((name, ctx))
            ctx.out(f"fake | {name} | {','.join(ctx.argv)}")
            return code
        return run


class TestAnotherTracker(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        self.fake = FakeTracker()
        self.addCleanup(adapters._ADAPTERS.pop, "fake", None)
        register_adapter(Adapter("fake", {"create": self.fake.verb("create"), "sync": self.fake.verb("sync"),
                                          "drift": self.fake.verb("drift", 2)}))

    def test_one_registration_call_receives_routed_create_sync_and_drift(self) -> None:
        self.assertEqual(self.run_cli(["route", "add", "ab", "fake", "--status", "X=y", "--number-width", "2"]), 0)
        self.assertEqual(self.run_cli(create_argv("AB")), 0)
        self.assertEqual(self.run_cli(["sync", "ab-7", "--live"]), 0)
        self.assertEqual(self.run_cli(["drift", "AB-1"]), 2)
        self.assertEqual([name for name, _ in self.fake.calls], ["create", "sync", "drift"])
        ctx = self.fake.calls[1][1]
        self.assertEqual(ctx.argv, ("AB-7", "--live"))
        self.assertEqual((ctx.route.prefix, ctx.route.number_width, dict(ctx.route.statuses)), ("AB", 2, {"X": "y"}))
        self.assertEqual(ctx.state_root, self.state / "tracker")
        self.assertEqual(ctx.tickets_root, self.tickets)

    def test_drift_sends_each_key_to_its_own_adapter(self) -> None:
        self.run_cli(["route", "add", "AB", "fake"])
        self.assertEqual(self.run_cli(["drift", "AB-1", "tg-2", "AB-3"]), 2)
        self.assertEqual(self.lines, ["fake | drift | AB-1", "local | TG-2 | nothing to sync", "fake | drift | AB-3"])

    def test_a_tracker_without_the_verb_stops(self) -> None:
        register_adapter(Adapter("fake", {"create": self.fake.verb("create")}))
        self.run_cli(["route", "add", "AB", "fake"])
        self.assertEqual(self.run_cli(["sync", "AB-1"]), 2)
        self.assertEqual(self.lines, ["stopped | fake does not support sync"])

    def test_a_route_to_a_name_that_is_not_registered_stops_with_exit_one(self) -> None:
        routes.save_routes(routes.routes_path(self.env), {"AB": Route("AB", "fake", {}, {}, 1)})
        del adapters._ADAPTERS["fake"]
        self.assertEqual(self.run_cli(["sync", "AB-1"]), 1)
        self.assertTrue(self.lines[0].startswith("stopped | "))

    def test_get_adapter_refuses_an_unknown_name_and_names_are_sorted(self) -> None:
        with self.assertRaises(RouteError):
            adapters.get_adapter("never-registered")
        self.assertEqual(adapters.adapter_names(), sorted(adapters.adapter_names()))
        self.assertIn("local", adapters.adapter_names())


if __name__ == "__main__":
    unittest.main()
