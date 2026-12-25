"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for the three false alarm fixes: placeholder MRN values, one line date before an event word, office addresses
Ticket: TG-10
ChangeLog:
  - Review fixes: the office word counts only as a unit after the street suffix (word
    then a unit id, or an ordinal then Floor), so a stray word in the street name, the
    city or before the number keeps the deny. A placeholder followed by a dash or a dot
    and a digit is not a placeholder.
  - Created. Every value is joined from parts at run time, so no PHI shaped literal sits in this file.

Run: python3 -m unittest discover -s tests/hooks -p 'test_*.py'
"""

from __future__ import annotations

import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "hooks"))

import fake_phi  # noqa: E402
from phi_patterns import Level, scan_levels  # noqa: E402
from test_phi_hook_levels import BASH_HOOK, WRITE_HOOK, bash_payload, run_hook  # noqa: E402

MRN_WORD = fake_phi.fake_label("MR", "N")
TC04_FIXTURE = os.path.join(HERE, "fixtures", "post-tool-result-scan-phi", "tc-04-skip-write-tool.json")
OFFICE_WORDS = ("suite", "floor", "building")
EVENT_WORD = "adm" + "ission"
EVENT_WORD_PAST = "adm" + "itted"
HEADING_PREFIX = "## 2.4.0 - "


def labels(text: str) -> set[str]:
    return {f.label for f in scan_levels([text])}


def level_of(text: str, label: str) -> Level | None:
    for finding in scan_levels([text]):
        if finding.label == label:
            return finding.level
    return None


def office_address(word: str) -> str:
    """A street address with the office word right after the street suffix."""
    return (fake_phi.fake_street() + " " + word + " 300, " + fake_phi.FAKE_CITY + ", "
            + fake_phi.FAKE_STATE + " " + fake_phi.FAKE_ZIP)


class MrnPlaceholder(unittest.TestCase):
    def test_repeated_digit_is_skipped(self) -> None:
        texts = (
            MRN_WORD + ": " + "0" * 7,
            MRN_WORD + "#" + "9" * 5,
            MRN_WORD + "=" + "1" * 10,
            MRN_WORD + ': "' + "0" * 7 + '"',
            "1. Find the row by `" + MRN_WORD + ": XXXXXXX` and replace it.\n"
            "3. Expected format: `" + MRN_WORD + ": " + "0" * 7 + "` for seven digit ids.\n",
        )
        for text in texts:
            with self.subTest(text_kind=text[:12]):
                self.assertNotIn("MRN", labels(text))
                self.assertEqual(labels(text), set())

    def test_placeholder_with_suffix_denies(self) -> None:
        for suffix in ("-" + "12" + "34", "." + "5"):
            text = MRN_WORD + ": " + "0" * 7 + suffix
            with self.subTest(suffix=suffix[0]):
                self.assertEqual(level_of(text, "MRN"), Level.DENY)

    def test_placeholder_at_sentence_end_is_skipped(self) -> None:
        self.assertEqual(labels("Use " + MRN_WORD + ": " + "0" * 7 + "."), set())

    def test_real_ids_still_deny(self) -> None:
        values = ("0" * 6 + "1", "1" + "0" * 6, "9" * 6 + "8", "".join(map(str, range(1, 8))), "98" + "76543")
        for value in values:
            text = MRN_WORD + ": " + value
            with self.subTest(value_len=len(value), first=value[:2]):
                self.assertIn("MRN", labels(text))
                self.assertEqual(level_of(text, "MRN"), Level.DENY)


class SameLineDate(unittest.TestCase):
    def test_heading_date_then_next_line_event_is_quiet(self) -> None:
        text = HEADING_PREFIX + fake_phi.fake_us_date() + "\n- Added: " + EVENT_WORD + " builder"
        self.assertEqual(labels(text), set())

    def test_same_line_date_then_event_warns(self) -> None:
        text = "on " + fake_phi.fake_us_date() + " " + EVENT_WORD + " builder"
        self.assertEqual(level_of(text, "CONTEXT_CLUE"), Level.WARN)

    def test_event_then_next_line_date_warns(self) -> None:
        text = EVENT_WORD_PAST + ":\n" + fake_phi.fake_us_date()
        self.assertEqual(level_of(text, "CONTEXT_CLUE"), Level.WARN)


class OfficeAddress(unittest.TestCase):
    def test_office_words_warn(self) -> None:
        for word in OFFICE_WORDS:
            for form in (word, word.title(), word.upper()):
                text = office_address(form)
                with self.subTest(word=form):
                    self.assertEqual(level_of(text, "ADDRESS_OFFICE"), Level.WARN)
                    self.assertNotIn("ADDRESS", labels(text))

    def test_unit_forms_warn(self) -> None:
        for unit in ("3rd Floor", "Building B", "Floor 2"):
            text = fake_phi.fake_street() + ", " + unit + ", " + fake_phi.FAKE_CITY + ", " + fake_phi.FAKE_STATE + " " + fake_phi.FAKE_ZIP
            with self.subTest(unit=unit):
                self.assertEqual(labels(text), {"ADDRESS_OFFICE"})

    def test_stray_office_words_deny(self) -> None:
        texts = (
            fake_phi.FAKE_STREET_NUMBER + " Main Floor Road, " + fake_phi.FAKE_CITY + ", " + fake_phi.FAKE_STATE + " " + fake_phi.FAKE_ZIP,
            fake_phi.fake_street() + ", Building Spring" + "field, " + fake_phi.FAKE_STATE + " " + fake_phi.FAKE_ZIP,
            fake_phi.fake_street() + ", Towers Building, " + fake_phi.FAKE_STATE + " " + fake_phi.FAKE_ZIP,
            "Call 2 Building " + fake_phi.fake_address(),
        )
        for text in texts:
            with self.subTest(text_kind=text[:12]):
                self.assertEqual(level_of(text, "ADDRESS"), Level.DENY)
                self.assertNotIn("ADDRESS_OFFICE", labels(text))

    def test_home_and_near_miss_addresses_deny(self) -> None:
        texts = (
            fake_phi.fake_address(),
            fake_phi.fake_street() + ", Suites" + "ville, " + fake_phi.FAKE_STATE + " " + fake_phi.FAKE_ZIP,
            "Suite 300, " + fake_phi.fake_address(),
        )
        for text in texts:
            with self.subTest(text_kind=text[:10]):
                self.assertEqual(level_of(text, "ADDRESS"), Level.DENY)
                self.assertNotIn("ADDRESS_OFFICE", labels(text))

    def test_office_and_home_together(self) -> None:
        text = office_address("Suite") + "\n" + fake_phi.fake_address()
        self.assertEqual(labels(text), {"ADDRESS", "ADDRESS_OFFICE"})
        self.assertEqual(level_of(text, "ADDRESS"), Level.DENY)
        self.assertEqual(level_of(text, "ADDRESS_OFFICE"), Level.WARN)

    def test_hooks_warn_not_deny(self) -> None:
        text = office_address("Suite")
        payloads = {
            WRITE_HOOK: {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": text}},
            BASH_HOOK: bash_payload("echo '" + text + "'"),
        }
        for hook, payload in payloads.items():
            with self.subTest(hook=hook):
                out = run_hook(hook, payload)
                self.assertIsNotNone(out)
                self.assertNotIn("permissionDecision", json.dumps(out))
                self.assertIn("ADDRESS_OFFICE", out["systemMessage"])


class FixtureValue(unittest.TestCase):
    def test_tc04_still_carries_mrn(self) -> None:
        with open(TC04_FIXTURE, encoding="utf-8") as handle:
            payload = json.load(handle)
        text = payload["tool_response"]["output"]
        self.assertIn("MRN", labels(text))
        self.assertEqual(level_of(text, "MRN"), Level.DENY)


if __name__ == "__main__":
    unittest.main()
