# Module:      test_routes.py
# Description: Tests for the routes file (load, save, merge, refusals) and the route commands (AC-02).
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; temp folders, no network
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import json
import stat
import unittest
from unittest import mock
from pathlib import Path

from connectors.tracker import routes
from connectors.tracker.adapters import adapter_names, load_builtin
from connectors.tracker.routes import Route, RouteError
from tracker_test_support import TrackerCase

KNOWN = ("local", "plane", "jira")


def write(path: Path, data: object) -> None:
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


class TestRouteFile(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        self.path = self.base / "routes-file.json"

    def test_a_missing_file_gives_no_routes(self) -> None:
        self.assertEqual(routes.load_routes(self.path, KNOWN), {})

    def test_save_then_load_round_trips_and_the_file_is_private(self) -> None:
        saved = {"HL": Route("HL", "jira", {"BACKLOG": "Backlog"}, {"fix": "Bug"}, 3)}
        routes.save_routes(self.path, saved)
        self.assertEqual(routes.load_routes(self.path, KNOWN), saved)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual([p.name for p in self.path.parent.iterdir() if p.name.endswith(".tmp")], [])

    def test_a_failed_write_leaves_no_temp_file_and_keeps_the_old_file(self) -> None:
        routes.save_routes(self.path, {"HL": Route("HL", "local", {}, {}, 1)})
        before = self.path.read_text(encoding="utf-8")
        with mock.patch.object(routes.os, "replace", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                routes.save_routes(self.path, {"TG": Route("TG", "local", {}, {}, 1)})
        self.assertEqual(self.path.read_text(encoding="utf-8"), before)
        self.assertEqual([p.name for p in self.path.parent.iterdir() if p.name.endswith(".tmp")], [])

    def test_save_makes_the_missing_folder(self) -> None:
        deep = self.base / "a" / "b" / "routes-file.json"
        routes.save_routes(deep, {})
        self.assertTrue(deep.is_file())

    def test_defaults_when_only_the_tracker_is_given(self) -> None:
        write(self.path, {"routes": {"HL": {"tracker": "jira"}}})
        self.assertEqual(routes.load_routes(self.path, KNOWN)["HL"], Route("HL", "jira", {}, {}, 1))

    def test_every_refusal_raises_and_never_echoes_file_content(self) -> None:
        secret_word = "zz" + "qq" + "marker"
        bad = [
            "{not json " + secret_word,
            [secret_word],
            {"routes": [secret_word]},
            {secret_word: {}},
            {"routes": {"hl": {"tracker": "local"}}},
            {"routes": {"H1": {"tracker": "local"}}},
            {"routes": {"HL": {}}},
            {"routes": {"HL": {"tracker": "nowhere"}}},
            {"routes": {"HL": {"tracker": "local", secret_word: 1}}},
            {"routes": {"HL": {"tracker": "local", "statuses": {"A": 1}}}},
            {"routes": {"HL": {"tracker": "local", "statuses": [secret_word]}}},
            {"routes": {"HL": {"tracker": "local", "issue_types": {"epic": "Epic"}}}},
            {"routes": {"HL": {"tracker": "local", "number_width": 0}}},
            {"routes": {"HL": {"tracker": "local", "number_width": 7}}},
            {"routes": {"HL": {"tracker": "local", "number_width": True}}},
            {"routes": {"HL": {"tracker": "local", "number_width": "2"}}},
        ]
        for data in bad:
            write(self.path, data)
            with self.assertRaises(RouteError, msg=str(data)) as caught:
                routes.load_routes(self.path, KNOWN)
            self.assertIn(self.path.name, str(caught.exception))
            self.assertNotIn(secret_word, str(caught.exception))


class TestResolveAndMerge(unittest.TestCase):
    def test_resolve_upper_cases_and_falls_back_to_local(self) -> None:
        table = {"HL": Route("HL", "jira", {}, {}, 2)}
        self.assertEqual(routes.resolve(table, "hl").tracker, "jira")
        fallback = routes.resolve(table, "tg")
        self.assertEqual((fallback.prefix, fallback.tracker, fallback.number_width), ("TG", "local", 1))

    def test_parse_pairs_folds_the_key_and_keeps_the_value(self) -> None:
        self.assertEqual(routes.parse_pairs(["done=In Review"], "--status", str.upper), {"DONE": "In Review"})
        self.assertEqual(routes.parse_pairs(["a=b=c"], "--status", str.upper), {"A": "b=c"})

    def test_parse_pairs_refuses_a_missing_side(self) -> None:
        for item in ("nothing", "=x", "x=", " = "):
            with self.assertRaises(RouteError):
                routes.parse_pairs([item], "--status", str.upper)

    def test_merge_keeps_old_pairs_and_new_pairs_win(self) -> None:
        old = Route("HL", "jira", {"A": "1", "B": "2"}, {"fix": "Bug"}, 3)
        merged = routes.merge_route(old, "HL", "plane", {"B": "9"}, {"feature": "Task"}, None)
        self.assertEqual(merged, Route("HL", "plane", {"A": "1", "B": "9"}, {"fix": "Bug", "feature": "Task"}, 3))
        self.assertEqual(routes.merge_route(old, "HL", "jira", {}, {}, 5).number_width, 5)
        self.assertEqual(routes.merge_route(None, "HL", "jira", {}, {}, None).number_width, 1)


class TestRouteCommands(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        load_builtin()

    def test_list_with_no_file_says_every_prefix_is_local(self) -> None:
        self.assertEqual(self.run_cli(["route", "list"]), 0)
        self.assertEqual(self.lines, ["no routes: every prefix is local"])

    def test_add_upper_cases_the_prefix_and_status_words(self) -> None:
        self.assertEqual(self.run_cli(["route", "add", "hl", "plane", "--status", "backlog=Open",
                                       "--issue-type", "FIX=Bug"]), 0)
        self.assertEqual(self.lines[0], "route | HL | plane")
        saved = json.loads(routes.routes_path(self.env).read_text(encoding="utf-8"))["routes"]
        self.assertEqual(saved["HL"]["statuses"], {"BACKLOG": "Open"})
        self.assertEqual(saved["HL"]["issue_types"], {"fix": "Bug"})

    def test_a_second_add_keeps_what_it_did_not_name(self) -> None:
        self.run_cli(["route", "add", "HL", "plane", "--status", "A=one", "--number-width", "3"])
        self.run_cli(["route", "add", "HL", "plane", "--status", "B=two"])
        route = routes.load_routes(routes.routes_path(self.env), adapter_names())["HL"]
        self.assertEqual(dict(route.statuses), {"A": "one", "B": "two"})
        self.assertEqual(route.number_width, 3)

    def test_plane_add_prints_the_setup_notes(self) -> None:
        self.run_cli(["route", "add", "HL", "plane"])
        self.assertTrue(any(line.startswith("note | plane needs its own setup: python3 $TOLLGATE_HOME") for line in self.lines))
        self.assertIn("note | add the prefix to the Plane settings file", self.lines)

    def test_local_add_prints_no_setup_note(self) -> None:
        self.run_cli(["route", "add", "HL", "local"])
        self.assertEqual(self.lines, ["route | HL | local"])

    def test_list_shows_counts_and_remove_works(self) -> None:
        self.run_cli(["route", "add", "HL", "plane", "--status", "A=one", "--status", "B=two"])
        self.run_cli(["route", "list"])
        self.assertEqual(self.lines, ["HL | plane | statuses=2 issue_types=0"])
        self.assertEqual(self.run_cli(["route", "remove", "hl"]), 0)
        self.assertEqual(self.lines, ["route | HL | removed"])
        self.run_cli(["route", "remove", "HL"])
        self.assertEqual(self.lines, ["route | HL | not listed"])
        self.run_cli(["route", "list"])
        self.assertEqual(self.lines, ["no routes: every prefix is local"])

    def test_add_refuses_an_unknown_tracker_a_bad_prefix_and_writes_nothing(self) -> None:
        for argv in (["route", "add", "HL", "nowhere"], ["route", "add", "H1", "local"],
                     ["route", "add", "HL", "local", "--status", "novalue"],
                     ["route", "add", "HL", "local", "--number-width", "9"]):
            self.assertEqual(self.run_cli(argv), 1, argv)
            self.assertTrue(self.lines[0].startswith("stopped | "))
        self.assertFalse(routes.routes_path(self.env).exists())

    def test_a_corrupt_file_stops_every_command_with_exit_one(self) -> None:
        path = routes.routes_path(self.env)
        path.parent.mkdir(parents=True)
        path.write_text("{broken", encoding="utf-8")
        self.assertEqual(self.run_cli(["route", "list"]), 1)
        self.assertEqual(self.run_cli(["route", "add", "HL", "local"]), 1)
        self.assertEqual(self.run_cli(["sync", "HL-1"]), 1)
        self.assertEqual(path.read_text(encoding="utf-8"), "{broken")
        self.assertEqual(self.folder_names(), [])


if __name__ == "__main__":
    unittest.main()
