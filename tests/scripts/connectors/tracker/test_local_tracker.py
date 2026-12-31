# Module:      test_local_tracker.py
# Description: Tests for the local tracker and the vault ticket helpers: numbering, folder rules, create-only, status reading.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; temp folders, no network
# Version:     1.0
# ChangeLog:
#   - First version.

import tracker_test_support  # noqa: F401  (puts the scripts folder on the module path)
import unittest

from connectors.tracker import ticket_files
from connectors.tracker.ticket_files import VaultFolderExistsError, VaultTicketError
from tracker_test_support import TrackerCase, create_argv

TEMPLATE = ticket_files.Path(ticket_files.__file__).with_name("ticket_state_template.md").read_text(encoding="utf-8")
RENDER = dict(priority="P2", scope="scripts", repo="demo-repo", work_type="feature", today="2026-01-02")


class TestLocalCreate(TrackerCase):
    def test_the_first_ticket_of_a_new_prefix_goes_under_a_prefix_folder(self) -> None:
        self.assertEqual(self.run_cli(create_argv("tg")), 0)
        self.assertEqual(self.lines, ["created | TG-1 | local"])
        state = self.tickets / "TG" / "TG-1" / "TG-1-state.md"
        parsed = ticket_files.parse_state_text(state.read_text(encoding="utf-8"), state.name)
        self.assertEqual((parsed.title, parsed.status_word, parsed.ticket_id), ("A new ticket", "BACKLOG", "TG-1"))

    def test_the_next_number_is_the_highest_plus_one_for_that_prefix_only(self) -> None:
        self.make_ticket_dir("TG", "TG-4")
        self.make_ticket_dir("TG", "TG-2")
        self.make_ticket_dir("HL", "HL-9")
        self.assertEqual(self.run_cli(create_argv("TG")), 0)
        self.assertEqual(self.lines, ["created | TG-5 | local"])
        self.assertTrue((self.tickets / "TG" / "TG-5").is_dir())

    def test_a_prefix_folder_is_matched_without_regard_to_case(self) -> None:
        self.make_ticket_dir("tg", "TG-1")
        self.assertEqual(self.run_cli(create_argv("TG")), 0)
        self.assertTrue((self.tickets / "tg" / "TG-2").is_dir())

    def test_flat_tickets_get_a_flat_folder(self) -> None:
        self.make_ticket_dir("TG-3")
        self.assertEqual(self.run_cli(create_argv("TG")), 0)
        self.assertTrue((self.tickets / "TG-4").is_dir())
        self.assertFalse((self.tickets / "TG").exists())

    def test_a_different_prefix_does_not_borrow_the_flat_rule(self) -> None:
        self.make_ticket_dir("HL-3")
        self.run_cli(create_argv("TG"))
        self.assertTrue((self.tickets / "TG" / "TG-1").is_dir())

    def test_the_prefix_folder_rule_wins_over_the_flat_rule(self) -> None:
        self.make_ticket_dir("TG-3")
        self.make_ticket_dir("TG", "TG-1")
        self.run_cli(create_argv("TG"))
        self.assertTrue((self.tickets / "TG" / "TG-4").is_dir())

    def test_a_missing_tickets_folder_is_made_under_the_prefix(self) -> None:
        self.assertFalse(self.tickets.exists())
        self.assertEqual(self.run_cli(create_argv("TG")), 0)
        self.assertTrue((self.tickets / "TG" / "TG-1").is_dir())

    def test_number_width_comes_from_the_route(self) -> None:
        self.run_cli(["route", "add", "TG", "local", "--number-width", "3"])
        self.run_cli(create_argv("TG"))
        self.assertEqual(self.lines, ["created | TG-001 | local"])
        self.run_cli(create_argv("TG"))
        self.assertEqual(self.lines, ["created | TG-002 | local"])

    def test_an_existing_target_stops_and_nothing_is_overwritten(self) -> None:
        self.make_ticket_dir("TG-2")
        (self.tickets / "TG-3").write_text("a file in the way", encoding="utf-8")
        self.assertEqual(self.run_cli(create_argv("TG")), 2)
        self.assertEqual(self.lines, ["stopped | folder for TG-3 exists"])
        self.assertEqual((self.tickets / "TG-3").read_text(encoding="utf-8"), "a file in the way")

    def test_a_long_title_or_bad_prefix_stops_with_exit_two(self) -> None:
        long_argv = create_argv("TG")
        long_argv[long_argv.index("--title") + 1] = "x" * 256
        self.assertEqual(self.run_cli(long_argv), 2)
        self.assertEqual(self.run_cli(create_argv("T1")), 2)
        self.assertEqual(self.folder_names(), [])

    def test_a_bad_work_word_is_refused_and_writes_nothing(self) -> None:
        argv = create_argv("TG")
        argv[argv.index("--priority") + 1] = "P2 x"
        self.assertEqual(self.run_cli(argv), 2)
        self.assertTrue(self.lines[0].startswith("stopped | "))
        self.assertEqual(self.folder_names(), [])

    def test_a_title_with_quotes_and_colons_reads_back_exactly(self) -> None:
        title = 'Fix "quoted": colon # hash'
        argv = create_argv("TG")
        argv[argv.index("--title") + 1] = title
        self.run_cli(argv)
        state = self.tickets / "TG" / "TG-1" / "TG-1-state.md"
        self.assertEqual(ticket_files.parse_state_text(state.read_text(encoding="utf-8"), "x").title, title)


class TestTicketFiles(TrackerCase):
    def test_write_new_ticket_folder_is_create_only(self) -> None:
        folder = self.tickets / "TG" / "TG-1"
        path = ticket_files.write_new_ticket_folder(folder, "first", "TG-1")
        with self.assertRaises(VaultFolderExistsError):
            ticket_files.write_new_ticket_folder(folder, "second", "TG-1")
        self.assertEqual(path.read_text(encoding="utf-8"), "first")

    def test_a_write_error_removes_the_partial_folder(self) -> None:
        folder = self.tickets / "TG" / "TG-1"
        (self.tickets / "TG").mkdir(parents=True)
        original = type(folder).open
        type(folder).open = lambda *a, **k: (_ for _ in ()).throw(OSError("disk"))
        try:
            with self.assertRaises(VaultTicketError):
                ticket_files.write_new_ticket_folder(folder, "text", "TG-1")
        finally:
            type(folder).open = original
        self.assertFalse(folder.exists())

    def test_a_failed_state_write_removes_a_parent_folder_it_made_but_not_an_old_one(self) -> None:
        original = type(self.tickets).open
        type(self.tickets).open = lambda *a, **k: (_ for _ in ()).throw(OSError("disk"))
        try:
            with self.assertRaises(VaultTicketError):
                ticket_files.write_new_ticket_folder(self.tickets / "TG" / "TG-1", "text", "TG-1")
            self.assertFalse((self.tickets / "TG").exists())
            self.make_ticket_dir("HL")
            with self.assertRaises(VaultTicketError):
                ticket_files.write_new_ticket_folder(self.tickets / "HL" / "HL-1", "text", "HL-1")
        finally:
            type(self.tickets).open = original
        self.assertEqual(self.folder_names(), ["HL"])

    def test_render_refuses_an_unknown_placeholder_and_unsafe_words(self) -> None:
        with self.assertRaises(VaultTicketError):
            ticket_files.render_initial_state("{nope}", key="TG-1", title="t", **RENDER)
        with self.assertRaises(VaultTicketError):
            ticket_files.render_initial_state(TEMPLATE, key="TG-1", title="t", **{**RENDER, "priority": "a b"})

    def test_parse_ticket_id_and_normalize_and_safe_text(self) -> None:
        self.assertEqual(ticket_files.parse_ticket_id("tg-12"), ("tg", 12))
        for bad in ("TG12", "TG-1x", "-1", "TG-1 ", "T G-1"):
            self.assertIsNone(ticket_files.parse_ticket_id(bad))
        self.assertEqual(ticket_files.normalize_status_word("in progress (day 2)"), "IN_PROGRESS")
        self.assertEqual(ticket_files.normalize_status_word("qa-approved - ok"), "QA_APPROVED")
        self.assertEqual(ticket_files.safe_text("a\x1b[31mb\nc" + "z" * 100, 10), "a[31mbczzz")
        self.assertEqual(ticket_files.format_key("TG", 7, 3), "TG-007")

    def test_front_values_follow_the_plane_reader_rules(self) -> None:
        text = ("---\ntitle: 'It''s'\nstatus: SPEC_APPROVED\nrelease: null\npriority: 2\nopened: 2026-01-02\n"
                "tags: []\n# comment\n  nested: x\n- item\nblocks: ~\n---\nbody\n")
        state = ticket_files.parse_state_text(text, "t.md")
        self.assertEqual(state.title, "It's")
        self.assertEqual(state.front["release"], None)
        self.assertEqual(state.front["priority"], None)
        self.assertEqual(state.front["opened"], "2026-01-02")
        self.assertEqual(state.front["blocks"], None)
        self.assertNotIn("nested", state.front)

    def test_a_bad_frontmatter_line_or_missing_title_is_refused(self) -> None:
        for text in ("---\nnot a key line\n---\n", "no fence", "---\nstatus: X\n---\n", "---\ntitle: 5\nstatus: X\n---\n",
                     '---\ntitle: "unterminated\nstatus: X\n---\n'):
            with self.assertRaises(VaultTicketError, msg=text):
                ticket_files.parse_state_text(text, "t.md")

    def test_status_comes_from_the_frontmatter_else_a_status_line(self) -> None:
        body_status = "---\ntitle: T\nstatus: null\n---\n\nStatus: DESIGN_COMPLETE\n"
        self.assertEqual(ticket_files.parse_state_text(body_status, "t.md").status_word, "DESIGN_COMPLETE")
        fenced = "---\ntitle: T\n---\n```\nStatus: IN_DEV\n```\n"
        with self.assertRaises(VaultTicketError):
            ticket_files.parse_state_text(fenced, "t.md")
        two = "---\ntitle: T\n---\nStatus: A\nStatus: B\n"
        with self.assertRaises(VaultTicketError):
            ticket_files.parse_state_text(two, "t.md")

    def test_find_folder_read_state_and_session_logs(self) -> None:
        folder = self.make_ticket_dir("TG", "TG-1")
        (folder / "TG-1-state.md").write_text("---\ntitle: T\nstatus: BACKLOG\n---\n", encoding="utf-8")
        for name in ("TG-1-session-2026-01-03.md", "TG-1-session-2026-01-02.md", "TG-1-spec.md"):
            (folder / name).write_text("x", encoding="utf-8")
        self.assertEqual(ticket_files.find_folder("TG-1", self.tickets), folder)
        self.assertIsNone(ticket_files.find_folder("TG-2", self.tickets))
        self.assertEqual(ticket_files.read_state(folder, "TG-1").state_path, folder / "TG-1-state.md")
        self.assertEqual([p.name for p in ticket_files.session_log_files(folder, "TG-1")],
                         ["TG-1-session-2026-01-02.md", "TG-1-session-2026-01-03.md"])
        with self.assertRaises(VaultTicketError):
            ticket_files.read_state(folder, "TG-9")


if __name__ == "__main__":
    unittest.main()
