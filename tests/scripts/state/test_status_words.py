"""Tests for status_words and the alignment of vault_query, backfill_session_logs and
ticket_state_check with it (TG-21 B-01).

Author: Dipen Patel (dipenpatel-dev)
Date:
Purpose: Prove one resolver translates board words and tracker names, that the three
scripts share one terminal word set, and that a close written state file is accepted by
the state check and read by the arch gate rules. Every input is synthetic and built in a
temp folder; folder names come from core.paths.
Change log:
  - First version.
"""
import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STATE = ROOT / "scripts" / "state"
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "hooks"))
sys.path.insert(0, str(STATE))

from core.paths import folder_name  # noqa: E402
import backfill_session_logs  # noqa: E402
import gate_rules  # noqa: E402
import status_words  # noqa: E402
import ticket_state_check  # noqa: E402
import vault_query  # noqa: E402

BOARD_YAML = """board_id: board-z
prefix_patterns:
  - ZB
on_absent: warn
status_map:
  Done: SHIPPED
  Won't Do: ABANDONED
  Old Cancel: CANCELLED
  Backlog Item: BACKLOG
  Doing: UNRESOLVED
"""
CONFIG_YAML = "local_prefix: ZZ\n"
ROUTES_JSON = {"routes": {"ZB": {"tracker": "local", "statuses": {"SHIPPED": "Released"}},
                          "ZZ": {"tracker": "local", "statuses": {"SHIPPED": "Released"}}}}


def make_tickets(tmp):
    tickets = pathlib.Path(tmp) / folder_name("tickets")
    (tickets / vault_query.BOARD_MAPPINGS_DIRNAME).mkdir(parents=True)
    (tickets / vault_query.VAULT_CONFIG_FILENAME).write_text(CONFIG_YAML)
    (tickets / vault_query.BOARD_MAPPINGS_DIRNAME / "board-z.yaml").write_text(BOARD_YAML)
    return tickets


def run_cli(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = status_words.main(argv)
    return code, out.getvalue(), err.getvalue()


def state_text(word, terminal=None, front_status=None):
    lines = ["---", "ticket_id: ZZ-1", "status: " + (front_status or word)]
    if terminal is not None:
        lines.append("terminal_status: " + terminal)
    lines += ["---", "Status: " + word, ""]
    return "\n".join(lines)


class ToWord(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tickets = make_tickets(self._tmp.name)

    def test_done_maps_to_the_shipped_word_and_wont_do_to_the_abandoned_word(self):
        self.assertEqual(status_words.board_to_word("ZB", "Done", self.tickets),
                         status_words.Resolution("terminal", "SHIPPED"))
        self.assertEqual(status_words.board_to_word("ZB", "Won't Do", self.tickets),
                         status_words.Resolution("terminal", "ABANDONED"))

    def test_a_legacy_cancelled_word_maps_to_the_abandoned_word(self):
        result = status_words.board_to_word("ZB", "Old Cancel", self.tickets)
        self.assertEqual(result, status_words.Resolution("terminal", "ABANDONED"))
        self.assertEqual(status_words.canonical("SUPERSEDED"), "CLOSED")

    def test_an_active_word_is_active_and_an_unresolved_one_is_unmapped(self):
        self.assertEqual(status_words.board_to_word("ZB", "Backlog Item", self.tickets).kind, "active")
        self.assertEqual(status_words.board_to_word("ZB", "Doing", self.tickets).kind, "unmapped")
        self.assertEqual(status_words.board_to_word("ZB", "Never Heard Of", self.tickets).kind, "unmapped")

    def test_empty_status_and_unknown_prefix_are_unmapped_with_a_reason(self):
        self.assertEqual(status_words.board_to_word("ZB", "  ", self.tickets).word, "unmapped")
        self.assertEqual(status_words.board_to_word("QQ", "Done", self.tickets),
                         status_words.Resolution("unmapped", "no-mapping"))

    def test_a_malformed_mapping_file_gives_bad_mapping_and_never_raises(self):
        bad = self.tickets / vault_query.BOARD_MAPPINGS_DIRNAME / "board-bad.yaml"
        bad.write_text("this line has no colon\n")
        self.assertEqual(status_words.board_to_word("QQ", "Done", self.tickets),
                         status_words.Resolution("unmapped", "bad-mapping"))

    def test_the_local_prefix_reads_internal_words(self):
        self.assertEqual(status_words.board_to_word("ZZ", "shipped", self.tickets),
                         status_words.Resolution("terminal", "SHIPPED"))
        self.assertEqual(status_words.board_to_word("ZZ", "Done", self.tickets).kind, "unmapped")

    def test_no_tickets_folder_is_not_set_up(self):
        missing = pathlib.Path(self._tmp.name) / "nowhere"
        with self.assertRaises(status_words.NotSetUp):
            status_words.board_to_word("ZB", "Done", missing)

    def test_cli_to_word_prints_and_exits(self):
        base = ["to-word", "ZB", "--tickets-dir", str(self.tickets)]
        self.assertEqual(run_cli([base[0], base[1], "Done"] + base[2:])[:2], (0, "word=SHIPPED\n"))
        self.assertEqual(run_cli([base[0], base[1], "Doing"] + base[2:])[:2], (1, "none reason=unmapped\n"))
        self.assertEqual(run_cli([base[0], base[1], "Backlog Item"] + base[2:])[:2], (1, "none reason=active\n"))
        code, _out, err = run_cli(["to-word", "ZB", "Done", "--tickets-dir", self._tmp.name + "/nowhere"])
        self.assertEqual((code, err), (2, "not set up\n"))
        self.assertEqual(run_cli(["nonsense"])[0], 2)


class ToBoard(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tickets = make_tickets(self._tmp.name)
        self.routes = pathlib.Path(self._tmp.name) / "tracker-routes.json"

    def test_defaults_give_done_and_a_route_name_wins(self):
        self.assertEqual(status_words.word_to_board("ZB", "SHIPPED", self.routes), "Done")
        self.routes.write_text(json.dumps(ROUTES_JSON))
        self.assertEqual(status_words.word_to_board("ZB", "SHIPPED", self.routes), "Released")
        self.assertEqual(status_words.word_to_board("ZB", "CLOSED", self.routes), "Done")
        self.assertEqual(status_words.word_to_board("OTHER", "SHIPPED", self.routes), "Done")

    def test_an_unknown_word_gives_none(self):
        self.assertIsNone(status_words.word_to_board("ZB", "NOT_A_WORD", self.routes))

    def test_cli_to_board_and_choices(self):
        self.routes.write_text(json.dumps(ROUTES_JSON))
        self.assertEqual(run_cli(["to-board", "ZB", "SHIPPED", "--routes-file", str(self.routes)])[:2],
                         (0, "board=Released\n"))
        self.assertEqual(run_cli(["to-board", "ZB", "NOPE", "--routes-file", str(self.routes)])[:2], (1, "none\n"))
        code, out, _err = run_cli(["choices", "ZB", "--tickets-dir", str(self.tickets),
                                   "--routes-file", str(self.routes)])
        self.assertEqual((code, out.split("\n")[:-1]), (0, ["Done", "Won't Do", "Old Cancel"]))

    def test_choices_fall_back_to_route_names_then_to_the_three_words(self):
        self.routes.write_text(json.dumps(ROUTES_JSON))
        self.assertEqual(status_words.choices("ZZ", self.tickets, self.routes), ["Released"])
        self.assertEqual(status_words.choices("ZZ", self.tickets, self.routes.with_name("none.json")),
                         list(status_words.TERMINAL_WORDS))

    def test_a_broken_routes_file_exits_two_without_its_text(self):
        self.routes.write_text("not json SECRET_TEXT")
        code, out, err = run_cli(["to-board", "ZB", "SHIPPED", "--routes-file", str(self.routes)])
        self.assertEqual(code, 2)
        self.assertNotIn("SECRET_TEXT", out + err)


class SharedWordSet(unittest.TestCase):
    def test_the_three_scripts_use_the_one_set(self):
        self.assertEqual(vault_query.TERMINAL_SET, status_words.ACCEPTED_TERMINAL)
        self.assertEqual(backfill_session_logs.TERMINAL_STATUSES, set(status_words.ACCEPTED_TERMINAL))
        for word in status_words.ACCEPTED_TERMINAL:
            self.assertIn(word, vault_query.INTERNAL_ENUM)
            self.assertIn(word, ticket_state_check.VALID_STATES)
        self.assertEqual(vault_query.ACTIVE_SET & vault_query.TERMINAL_SET, frozenset())

    def test_validate_invariants_accepts_the_new_and_the_legacy_words(self):
        for word in ("CLOSED", "ABANDONED", "SUPERSEDED", "CANCELLED"):
            fields = {"status": word, "terminal_status": word + " 2026-12-31"}
            self.assertEqual(vault_query.validate_invariants("ZZ-1", fields), [])

    def test_board_output_keeps_its_sections_until_a_new_word_is_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            tickets = make_tickets(tmp)
            one = tickets / "ZZ-1"
            one.mkdir()
            (one / "ZZ-1-state.md").write_text(state_text("OPEN"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                vault_query.cmd_board(tickets, tickets.parent, frozenset({"T", "ZZ"}), {})
            text = out.getvalue()
            self.assertNotIn("[CLOSED]", text)
            self.assertNotIn("[ABANDONED]", text)
            self.assertLess(text.index("[SHIPPED]"), text.index("[SUPERSEDED]"))
            (one / "ZZ-1-state.md").write_text(state_text("CLOSED", "CLOSED 2026-12-31"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                vault_query.cmd_board(tickets, tickets.parent, frozenset({"T", "ZZ"}), {})
            self.assertIn("[CLOSED]\n  ZZ-1", out.getvalue())

    def test_backfill_now_retires_a_legacy_terminal_ticket(self):
        with tempfile.TemporaryDirectory() as tmp:
            tickets = make_tickets(tmp)
            folder = tickets / "ZZ-2"
            folder.mkdir()
            (folder / "ZZ-2-state.md").write_text(state_text("CANCELLED", "CANCELLED 2026-12-31"))
            (folder / "ZZ-2-session-2026-12-30.md").write_text("log\n")
            found = backfill_session_logs._build_candidates(tickets, pathlib.Path(tmp) / "specs")
            self.assertEqual([c.key for c in found], ["ZZ-2"])


class TerminalStateCheck(unittest.TestCase):
    def check(self, text):
        with tempfile.TemporaryDirectory() as tmp:
            folder = pathlib.Path(tmp) / "ZZ-1"
            folder.mkdir()
            (folder / "ZZ-1-state.md").write_text(text)
            return ticket_state_check.check_ticket(folder, "ZZ-1"), pathlib.Path(tmp)

    def test_a_clean_terminal_state_passes_without_spec_or_design(self):
        for word in sorted(status_words.ACCEPTED_TERMINAL):
            findings, _ = self.check(state_text(word, word + " 2026-12-31"))
            self.assertEqual(findings, [], word)

    def test_an_empty_or_null_terminal_status_is_missing_terminal(self):
        for value in ("", "null", "~"):
            findings, _ = self.check(state_text("CLOSED", value))
            self.assertEqual([f[1] for f in findings], ["MISSING_TERMINAL"], value)
        findings, _ = self.check("Status: CLOSED\n")
        self.assertEqual([f[1] for f in findings], ["MISSING_TERMINAL"])

    def test_a_terminal_status_for_another_word_is_a_mismatch(self):
        findings, _ = self.check(state_text("CLOSED", "SHIPPED 2026-12-31"))
        self.assertEqual([f[1] for f in findings], ["TERMINAL_MISMATCH"])

    def test_the_cli_returns_zero_for_a_clean_terminal_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            tickets = pathlib.Path(tmp) / folder_name("tickets")
            (tickets / "ZZ-1").mkdir(parents=True)
            (tickets / "ZZ-1" / "ZZ-1-state.md").write_text(state_text("SHIPPED", "SHIPPED 2026-12-31"))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = ticket_state_check.main(["ZZ-1", "--tickets-dir", str(tickets)])
            self.assertEqual((code, out.getvalue()), (0, "ZZ-1: ok\n"))

    def test_the_arch_gate_refuses_a_terminal_state_but_reads_its_status(self):
        text = state_text("SHIPPED", "SHIPPED 2026-12-31")
        read = gate_rules.read_status(text.encode("utf-8"))
        self.assertTrue(read.ok)
        self.assertEqual(read.value, "SHIPPED")
        spec = b"Status: APPROVED\n"
        self.assertFalse(gate_rules.check_arch(spec, text.encode("utf-8")).ok)

    def test_non_terminal_checks_are_unchanged(self):
        findings, _ = self.check("Status: HALF_DONE\n")
        self.assertEqual([f[1] for f in findings], ["UNKNOWN_STATE"])


if __name__ == "__main__":
    unittest.main()
