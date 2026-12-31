# Module:      test_qa_routes.py
# Description: QA fix round tests: route add refuses what the loader would refuse, unreadable routes files stop, write errors stop, CI lists the suite.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; temp folders, no network
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import os
import stat
import unittest

from connectors.tracker import routes
from connectors.tracker.adapters import adapter_names
from tracker_test_support import ROOT, TrackerCase, create_argv

BIDI = chr(0x202E)


class RoutesFileCase(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        self.path = routes.routes_path(self.env)

    def write_bytes(self, data: bytes) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_bytes(data)

    def assert_every_command_stops(self) -> None:
        for argv in (["route", "list"], ["route", "remove", "HL"], create_argv("HL", "--live")):
            self.assertEqual(self.run_cli(argv), 1, argv)
            self.assertTrue(self.lines[0].startswith("stopped | "), self.lines)
        self.assertEqual(self.folder_names(), [])


class TestRouteAddRefusals(RoutesFileCase):
    def test_a_bad_issue_type_key_is_refused_and_nothing_is_written(self) -> None:
        self.assertEqual(self.run_cli(["route", "add", "HL", "jira", "--issue-type", "bug=Defect"]), 1)
        self.assertTrue(self.lines[0].startswith("stopped | "), self.lines)
        self.assertFalse(self.path.exists())

    def test_a_refused_add_leaves_an_existing_file_untouched_and_loadable(self) -> None:
        self.run_cli(["route", "add", "HL", "jira", "--status", "BACKLOG=Backlog"])
        before = self.path.read_bytes()
        self.assertEqual(self.run_cli(["route", "add", "HL", "jira", "--issue-type", "bug=Defect"]), 1)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.run_cli(["route", "list"]), 0)
        self.assertEqual(self.lines, ["HL | jira | statuses=1 issue_types=0"])

    def test_empty_sides_and_hidden_characters_are_refused(self) -> None:
        bad = (["--status", "=Backlog"], ["--status", "BACKLOG="], ["--status", "BACKLOG=  "],
               ["--issue-type", "fix=Bu\x07g"], ["--issue-type", "fix=Bu\ng"],
               ["--status", f"A=B{BIDI}C"], ["--status", f"A{BIDI}=B"])
        for extra in bad:
            self.assertEqual(self.run_cli(["route", "add", "HL", "jira", *extra]), 1, extra)
            self.assertTrue(self.lines[0].startswith("stopped | "), (extra, self.lines))
            self.assertFalse(self.path.exists(), extra)

    def test_a_value_with_an_equals_sign_keeps_everything_after_the_first(self) -> None:
        self.assertEqual(self.run_cli(["route", "add", "HL", "jira", "--status", "A=B=C"]), 0)
        loaded = routes.load_routes(self.path, adapter_names())
        self.assertEqual(dict(loaded["HL"].statuses), {"A": "B=C"})

    def test_what_route_add_writes_can_always_be_loaded_again(self) -> None:
        argv = ["route", "add", "HL", "jira", "--status", "dev_complete=In Review", "--issue-type", "FIX=Bug",
                "--number-width", "3"]
        self.assertEqual(self.run_cli(argv), 0)
        loaded = routes.load_routes(self.path, adapter_names())
        self.assertEqual(loaded["HL"].issue_types, {"fix": "Bug"})
        self.assertEqual(loaded["HL"].statuses, {"DEV_COMPLETE": "In Review"})
        for step in (["route", "list"], ["route", "add", "TG", "local"], ["route", "remove", "TG"]):
            self.assertEqual(self.run_cli(step), 0, step)

    def test_the_loader_refuses_an_empty_or_hidden_name_too(self) -> None:
        for body in ('{"routes": {"HL": {"tracker": "jira", "statuses": {"A": ""}}}}',
                     '{"routes": {"HL": {"tracker": "jira", "issue_types": {"fix": "x\\u202e"}}}}'):
            self.write_bytes(body.encode("utf-8"))
            self.assertEqual(self.run_cli(["route", "list"]), 1)


class TestUnreadableRoutesFile(RoutesFileCase):
    def test_an_empty_file_stops_every_command(self) -> None:
        self.write_bytes(b"")
        self.assert_every_command_stops()

    def test_a_file_that_is_not_utf8_stops_every_command(self) -> None:
        self.write_bytes(b"\xff\xfe{\x80")
        self.assert_every_command_stops()

    def test_a_file_that_cannot_be_read_stops_every_command_and_is_not_treated_as_no_routes(self) -> None:
        self.write_bytes(b'{"routes": {}}')
        self.path.chmod(0)
        self.addCleanup(self.path.chmod, stat.S_IRUSR | stat.S_IWUSR)
        if os.access(self.path, os.R_OK):
            self.skipTest("this account can read a file with no permissions")
        self.assert_every_command_stops()

    def test_a_folder_in_place_of_the_file_stops_every_command(self) -> None:
        self.path.mkdir(parents=True)
        self.assert_every_command_stops()


class TestRouteWriteErrors(RoutesFileCase):
    def lock(self, folder) -> None:
        folder.chmod(stat.S_IRUSR | stat.S_IXUSR)
        self.addCleanup(folder.chmod, stat.S_IRWXU)
        if os.access(folder, os.W_OK):
            self.skipTest("this account can write into a read only folder")

    def test_route_add_that_cannot_write_stops_with_exit_one_and_no_traceback(self) -> None:
        self.lock(self.state)
        self.assertEqual(self.run_cli(["route", "add", "HL", "jira"]), 1)
        self.assertEqual(self.lines, ["stopped | tracker-routes.json: cannot be written"])

    def test_route_remove_that_cannot_write_stops_with_exit_one(self) -> None:
        self.run_cli(["route", "add", "HL", "jira"])
        before = self.path.read_bytes()
        self.lock(self.path.parent)
        self.assertEqual(self.run_cli(["route", "remove", "HL"]), 1)
        self.assertEqual(self.lines, ["stopped | tracker-routes.json: cannot be written"])
        self.assertEqual(self.path.read_bytes(), before)


class TestSuiteIsListedInCi(unittest.TestCase):
    STEP = "bash tests/scripts/connectors/tracker/run.sh"

    def test_both_workflows_run_the_tracker_suite(self) -> None:
        for name in ("tests.yml", "tests-macos.yml"):
            text = (ROOT / ".github" / "workflows" / name).read_text(encoding="utf-8")
            self.assertIn("name: Tracker connector tests", text, name)
            self.assertIn(f"run: {self.STEP}", text, name)

    def test_the_system_run_lists_the_tracker_area(self) -> None:
        text = (ROOT / "tests" / "system" / "run.sh").read_text(encoding="utf-8")
        self.assertIn("connectors/data connectors/tracker;", text)


if __name__ == "__main__":
    unittest.main()
