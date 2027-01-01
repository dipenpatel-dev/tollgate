# Module:      test_command_shape.py
# Description: Shape checks for commands/tg-close.md (TG-21, B-13): at most 120 lines, every numbered step
#              calls a close tool or is marked judgment, and the forbidden strings stay out.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# ChangeLog:
#   Created (TG-21, B-13).
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts"))

from core import paths  # noqa: E402

COMMAND = ROOT / "commands" / "tg-close.md"
MAX_LINES = 120
STEP = re.compile(r"^\d+\. ")
CALL = "tg-close-tool"
JUDGMENT = "(judgment)"
FORBIDDEN = ("No script required", "git -C {dotfiles}", "git add -A", "--no-verify", "--force", "\u2014")


def step_lines(text: str) -> list[str]:
    """The numbered step lines of a command text."""
    return [line for line in text.splitlines() if STEP.match(line)]


def check_command(text: str) -> list[str]:
    """Return problems: too many lines, or a step with no tool call and no judgment marker."""
    problems = []
    if len(text.splitlines()) > MAX_LINES:
        problems.append("too long: %d lines" % len(text.splitlines()))
    for line in step_lines(text):
        if CALL not in line and JUDGMENT not in line:
            problems.append("step names no script and is not marked judgment: " + line[:60])
    return problems


class TestCommandShape(unittest.TestCase):
    def setUp(self) -> None:
        self.text = COMMAND.read_text(encoding="utf-8")

    def test_command_is_at_most_120_lines_and_steps_are_marked(self) -> None:
        self.assertEqual(check_command(self.text), [])
        self.assertTrue(step_lines(self.text))

    def test_fails_at_121_lines(self) -> None:
        padded = "\n".join(["x"] * 121)
        self.assertTrue(any("too long" in p for p in check_command(padded)))
        self.assertEqual(check_command("\n".join(["x"] * 120)), [])

    def test_fails_when_a_step_has_no_script_and_no_marker(self) -> None:
        bad = "1. Do a thing by hand.\n2. Call `tg-close-tool cost_line`.\n3. Write notes (judgment)."
        problems = check_command(bad)
        self.assertEqual(len(problems), 1)
        self.assertIn("Do a thing", problems[0])

    def test_forbidden_strings_are_absent(self) -> None:
        for bad in FORBIDDEN:
            self.assertNotIn(bad, self.text, bad)

    def test_no_mode_flag(self) -> None:
        self.assertNotRegex(self.text, r"/tg-close (session|ticket|weekly)\b")

    def test_kept_phrases_survive(self) -> None:
        for phrase in ("each file written this run", "Promotion gate", "20 entries at most", "session close only"):
            self.assertIn(phrase, self.text, phrase)

    def test_starter_prompt_only_on_a_session_close(self) -> None:
        self.assertIn("Next-session starter prompt (session close only)", self.text)
        self.assertIn("/tg-start", self.text)
        tail = self.text.split("## Confirm")[1]
        self.assertLess(tail.index("On a ticket close print no starter prompt"), tail.index("Next-session starter prompt"))

    def test_dotfiles_note_is_session_close_only_and_runs_no_git(self) -> None:
        line = next(s for s in step_lines(self.text) if "Dotfiles note" in s)
        self.assertIn("session close only", line)
        self.assertNotIn("git", line.replace("Run no git", ""))

    def test_tracker_runs_before_retirement(self) -> None:
        lines = step_lines(self.text)
        tracker = next(i for i, s in enumerate(lines) if "tracker_close" in s)
        retire = next(i for i, s in enumerate(lines) if "tg-close-tool retire " in s)
        self.assertLess(tracker, retire)

    def test_only_one_commit_step_and_no_direct_vault_git(self) -> None:
        self.assertEqual(self.text.count("tg-close-tool vault_commit"), 1)
        self.assertNotRegex(self.text, r"git\s+-C\s+\{vault\}")

    def test_shipped_record_is_a_judgment_step_in_the_ticket_folder(self) -> None:
        line = next(s for s in step_lines(self.text) if "Shipped record" in s)
        self.assertIn("(judgment)", line)
        self.assertIn("shipped/<KEY>-shipped.md", line)

    def test_no_literal_vault_folder_names(self) -> None:
        names = [paths.folder_name(key) for key in paths.LAYOUT]
        found = [n for n in names if n and re.search(r"\d", n) and n in self.text]
        self.assertEqual(found, [])


if __name__ == "__main__":
    unittest.main()
