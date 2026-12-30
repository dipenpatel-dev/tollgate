# Module:      test_qa_vault.py
# Description: QA fix round tests: real UTF-8 in state files, symbolic links never followed, bad bytes and missing hooks stop with a line.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; temp folders and a fake Jira site, no network
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import unittest
from pathlib import Path
from unittest import mock

import importlib

from connectors.comms import jira_connector as jira
from connectors.tracker import ticket_files
from connectors.tracker.ticket_files import VaultTicketError, parse_state_text, render_initial_state, safe_text
from jira_test_support import JiraSyncCase, TEMPLATE
from tracker_test_support import TrackerCase, create_argv

SYNC = ["sync", "HL-5", "--live"]
OUTSIDE_MARK = "OUTSIDEMARK"
HIDDEN = [chr(c) for c in (0x200B, 0x200F, 0x2028, 0x2029, 0x202A, 0x202E, 0x2066, 0x2069, 0xFEFF)]
TITLES = ("日本語のタイトル", "emoji " + chr(0x1F600) + " done", 'quote " and \\ slash', "line\nbreak", "sep" + chr(0x2028) + "x",
          "next" + chr(0x85) + "line", "bidi" + chr(0x202E) + "x")


def render(title: str, scope: str = "scripts", repo: str = "demo-repo") -> str:
    return render_initial_state(TEMPLATE.read_text(encoding="utf-8"), key="HL-5", title=title, priority="P2",
                                scope=scope, repo=repo, work_type="feature", today="2026-01-02")


class TestUtf8StateFiles(TrackerCase):
    def test_title_scope_and_repo_are_written_as_real_characters_and_read_back(self) -> None:
        for title in TITLES:
            text = render(title, scope=title, repo=title)
            state = parse_state_text(text, "HL-5-state.md")
            self.assertEqual((state.title, state.front["scope"], state.front["repo"]), (title, title, title))

    def test_cjk_and_emoji_are_not_escaped_and_the_frontmatter_stays_one_line_per_key(self) -> None:
        text = render("日本語 " + chr(0x1F600))
        self.assertIn("日本語 " + chr(0x1F600), text)
        self.assertNotIn("\\ud83d", text)
        self.assertNotIn("\\u65e5", text)
        for title in TITLES:
            lines = render(title).split("\n")
            self.assertEqual(len([ln for ln in lines if ln.startswith("title:")]), 1, repr(title))
            self.assertEqual(len(render(title).splitlines()), len(render("x").splitlines()), repr(title))

    def test_a_lone_surrogate_cannot_be_stored(self) -> None:
        with self.assertRaises(VaultTicketError):
            render("bad " + chr(0xD800))

    def test_create_writes_the_state_file_as_utf8(self) -> None:
        title = "日本語 " + chr(0x1F600) + " sep" + chr(0x2028)
        argv = create_argv("HL")
        argv[argv.index("--title") + 1] = title
        self.assertEqual(self.run_cli(argv), 0)
        path = self.tickets / "HL" / "HL-1" / "HL-1-state.md"
        data = path.read_bytes()
        self.assertIn("日本語".encode("utf-8"), data)
        self.assertNotIn(chr(0x2028).encode("utf-8"), data)
        self.assertEqual(parse_state_text(data.decode("utf-8"), path.name).title, title)


class TestOutputCleaners(unittest.TestCase):
    def test_safe_text_strips_direction_and_line_separator_characters(self) -> None:
        for char in HIDDEN:
            self.assertEqual(safe_text(f"a{char}b"), "ab", hex(ord(char)))


FAMILY = chr(0x1F468) + chr(0x200D) + chr(0x1F469) + chr(0x200D) + chr(0x1F467)
PERSIAN = "می" + chr(0x200C) + "خواهم"
NONCHARACTERS = [chr(c) for c in (0xFFFE, 0xFFFF, 0xFDD0, 0xFDEF, 0x1FFFE, 0x1FFFF, 0x10FFFE, 0x10FFFF)]


class TestJoinersAreKept(unittest.TestCase):
    def test_the_cleaners_keep_zero_width_joiners(self) -> None:
        for text in (FAMILY, PERSIAN):
            self.assertEqual(safe_text(text), text)
            self.assertEqual(jira._clean(text), text)

    def test_the_cleaners_still_strip_the_other_hidden_characters(self) -> None:
        for code in (0x200B, 0x200E, 0x200F, 0x2028, 0x202E, 0x2066, 0x2069, 0xFEFF):
            self.assertEqual(safe_text(f"a{chr(code)}b"), "ab", hex(code))
            self.assertEqual(jira._clean(f"a{chr(code)}b"), "ab", hex(code))

    def test_a_title_with_joiners_round_trips_through_the_state_file(self) -> None:
        for title in (FAMILY, PERSIAN, FAMILY + " " + PERSIAN):
            text = render(title)
            self.assertEqual(parse_state_text(text, "HL-5-state.md").title, title)
            self.assertNotIn(chr(0x200D), text)
            self.assertNotIn(chr(0x200C), text)

    def test_route_names_with_joiners_stay_refused(self) -> None:
        from connectors.tracker.routes import Route, RouteError, check_route
        for name in (FAMILY, PERSIAN):
            with self.assertRaises(RouteError):
                check_route(Route("HL", "local", {"A": name}, {}, 1), ["local"], "x")


class TestNoncharacters(unittest.TestCase):
    def test_noncharacters_are_escaped_and_read_back_exactly(self) -> None:
        for char in NONCHARACTERS:
            title = "a" + char + "b"
            text = render(title, scope=title, repo=title)
            self.assertNotIn(char, text, hex(ord(char)))
            state = parse_state_text(text, "HL-5-state.md")
            self.assertEqual((state.title, state.front["scope"], state.front["repo"]), (title, title, title))

    def test_every_noncharacter_in_one_title_round_trips(self) -> None:
        title = "".join(NONCHARACTERS)
        self.assertEqual(parse_state_text(render(title), "HL-5-state.md").title, title)

    def test_the_frontmatter_parses_with_a_strict_yaml_reader_when_one_is_installed(self) -> None:
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML is not installed")
        for char in NONCHARACTERS + [chr(0x200D), chr(0x200C)]:
            front = render("a" + char + "b").split("---\n")[1]
            parsed = yaml.safe_load(front)
            self.assertIsInstance(parsed["title"], str)
            if ord(char) <= 0xFFFF:
                self.assertEqual(parsed["title"], "a" + char + "b", hex(ord(char)))


class OutsideCase(JiraSyncCase):
    def setUp(self) -> None:
        super().setUp()
        self.outside = self.base / "outside-dir"
        self.outside.mkdir()

    def outside_file(self, name: str, text: str) -> Path:
        path = self.outside / name
        path.write_text(text, encoding="utf-8")
        return path

    def link(self, name: str, target: Path) -> None:
        (self.folder / name).symlink_to(target)


class TestSymbolicLinksAreNotFollowed(OutsideCase):
    def test_a_session_log_that_is_a_link_is_not_read_or_sent(self) -> None:
        self.make_ticket()
        self.link("HL-5-session-link.md", self.outside_file("a.md", OUTSIDE_MARK + " text\n"))
        self.write_session("real", "Real work.\n")
        self.assertEqual(self.run_cli(SYNC + ["--from-start"]), 0)
        self.assertEqual(len(self.site.comments), 1)
        self.assertNotIn(OUTSIDE_MARK, self.site.comments[0])
        self.assertNotIn("HL-5-session-link.md", self.ledger().session_offsets)

    def test_a_link_to_a_file_inside_the_folder_is_skipped_too(self) -> None:
        self.make_ticket()
        real = self.write_session("real", "Real work.\n")
        self.link("HL-5-session-copy.md", real)
        self.run_cli(SYNC + ["--from-start"])
        self.assertEqual(list(self.ledger().session_offsets), ["HL-5-session-real.md"])

    def test_extras_files_that_are_links_are_not_sent(self) -> None:
        self.make_ticket()
        for extra, names in (("spec", ("spec", "design")), ("dev", ("edge-case-validation",))):
            for name in names:
                self.link(f"HL-5-{name}.md", self.outside_file(f"{name}.md", f"## Requirements\n{OUTSIDE_MARK}\n"))
            self.assertEqual(self.run_cli(SYNC + ["--extras", extra]), 0, extra)
        self.assertTrue(self.site.comments)
        for comment in self.site.comments:
            self.assertNotIn(OUTSIDE_MARK, comment)

    def test_a_state_file_that_is_a_link_stops_with_no_call(self) -> None:
        real = self.make_ticket()
        moved = self.outside_file("state.md", real.read_text(encoding="utf-8"))
        real.unlink()
        real.symlink_to(moved)
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | state file HL-5-state.md cannot be read"])
        self.assertEqual(self.site.calls, [])

    def test_a_ticket_folder_that_is_a_link_stops(self) -> None:
        self.make_ticket()
        target = self.base / "moved-folder"
        self.folder.rename(target)
        self.folder.symlink_to(target)
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertTrue(self.lines[0].startswith("stopped | "), self.lines)
        self.assertEqual(self.site.calls, [])


class TestCreateRefusesLinks(TrackerCase):
    def setUp(self) -> None:
        super().setUp()
        self.outside = self.base / "outside-dir"
        self.outside.mkdir()

    def test_a_prefix_folder_that_is_a_link_stops_and_writes_nothing_outside(self) -> None:
        self.tickets.mkdir()
        (self.tickets / "HL").symlink_to(self.outside)
        self.assertEqual(self.run_cli(create_argv("HL")), 2)
        self.assertEqual(self.lines, ["stopped | the HL folder is a symbolic link"])
        self.assertEqual(list(self.outside.iterdir()), [])

    def test_a_tickets_folder_that_is_a_link_stops_and_writes_nothing_outside(self) -> None:
        self.tickets.symlink_to(self.outside)
        self.assertEqual(self.run_cli(create_argv("HL")), 2)
        self.assertEqual(self.lines, ["stopped | the tickets folder is a symbolic link"])
        self.assertEqual(list(self.outside.iterdir()), [])


class TestBadBytesAndMissingHooks(OutsideCase):
    def bad(self, path: Path) -> None:
        path.write_bytes(b"\xff\xfe broken \x80")

    def test_a_state_file_with_bad_bytes_stops_sync_with_exit_two(self) -> None:
        self.bad(self.make_ticket())
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | state file HL-5-state.md cannot be read"])

    def test_a_session_log_with_bad_bytes_stops_sync_with_exit_two(self) -> None:
        self.make_ticket()
        self.bad(self.write_session("bad", ""))
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | HL-5-session-bad.md cannot be read"])
        self.assertEqual(self.site.writes(), [])

    def test_a_session_log_that_turns_bad_after_the_first_sync_stops_with_exit_two(self) -> None:
        self.make_ticket()
        path = self.write_session("one", "Fine.\n")
        self.run_cli(SYNC)
        self.bad(path)
        self.assertEqual(self.run_cli(SYNC), 2)
        self.assertEqual(self.lines, ["stopped | HL-5-session-one.md cannot be read"])

    def test_extras_files_with_bad_bytes_stop_with_exit_two(self) -> None:
        self.make_ticket()
        for extra, name in (("spec", "spec"), ("spec", "design"), ("dev", "edge-case-validation")):
            self.bad(self.folder / f"HL-5-{name}.md")
            self.assertEqual(self.run_cli(SYNC + ["--extras", extra]), 2, name)
            self.assertEqual(self.lines, [f"stopped | HL-5-{name}.md cannot be read"])
            (self.folder / f"HL-5-{name}.md").unlink()

    def test_drift_with_one_bad_state_file_still_checks_the_other_keys(self) -> None:
        self.make_ticket()
        other = self.tickets / "HL" / "HL-6"
        other.mkdir()
        self.bad(other / "HL-6-state.md")
        self.assertEqual(self.run_cli(["drift", "HL-6", "HL-5"]), 2)
        self.assertEqual(self.lines[0], "stopped | state file HL-6-state.md cannot be read")
        self.assertTrue(any(line.startswith("wrong_name | HL-5") for line in self.lines), self.lines)

    def test_missing_hooks_stop_with_a_line_and_send_nothing(self) -> None:
        real = importlib.import_module

        def fail(name: str, *args: object) -> object:
            if name in ("gate_rules", "vault_write_scan"):
                raise ModuleNotFoundError(name)
            return real(name, *args)

        path = self.make_ticket()
        path.write_text(path.read_text(encoding="utf-8").replace("status: BACKLOG", "status: null"), encoding="utf-8")
        with mock.patch.object(ticket_files.importlib, "import_module", fail):
            self.assertEqual(self.run_cli(SYNC), 2)
            self.assertEqual(self.lines, ["stopped | hooks not found; set TOLLGATE_HOME"])
            self.assertEqual(self.run_cli(["drift", "HL-5"]), 2)
            self.assertEqual(self.lines, ["stopped | hooks not found; set TOLLGATE_HOME"])
        self.assertEqual(self.site.calls, [])


if __name__ == "__main__":
    unittest.main()
