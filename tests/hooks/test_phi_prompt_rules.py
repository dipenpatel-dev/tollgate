"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for the two prompt rules in the shared PHI scan: pt shorthand name and only case phrase
Ticket: TG-8
ChangeLog:
  - Review fix: a font size with three spaces before pt stays quiet.
  - Created. Every value is joined from parts at run time, so no PHI shaped literal sits in this file.

Run: python3 -m unittest discover -s tests/hooks -p 'test_*.py'
"""

from __future__ import annotations

import os
import sys
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "hooks"))

import clean_corpus  # noqa: E402
import fake_phi  # noqa: E402
from phi_patterns import Level, scan_levels  # noqa: E402
from test_phi_hook_levels import BASH_HOOK, WRITE_HOOK, bash_payload, run_hook  # noqa: E402

PT = "p" + "t"
ONLY = "on" + "ly"
CASE = "ca" + "se"
ADVERSARIAL_SIZE = 256 * 1024
ADVERSARIAL_BUDGET_SECONDS = 3.0
ONLY_CASE_VERBS = ("diagnosed", "known", "reported", "documented", "confirmed", "recorded", "")
ONLY_CASE_PLACES = ("county", "town", "city", "village", "hospital", "clinic", "ward", "district",
                    "region", "province", "country", "island", "school")


def level_of(text: str, label: str) -> Level | None:
    for finding in scan_levels([text]):
        if finding.label == label:
            return finding.level
    return None


def fill(unit: str, size: int) -> str:
    return (unit * (size // len(unit) + 1))[:size]


class ShorthandNameRule(unittest.TestCase):
    def test_lower_and_capital_pt_ask(self) -> None:
        for prefix in (PT, PT.capitalize()):
            with self.subTest(prefix=prefix):
                text = fake_phi.shorthand_name(prefix=prefix)
                self.assertEqual(level_of(text, "NAME"), Level.ASK)

    def test_comma_between_words_matches(self) -> None:
        text = f"{PT} {fake_phi.FAKE_LAST_NAME}, {fake_phi.FAKE_FIRST_NAME}"
        self.assertEqual(level_of(text, "NAME"), Level.ASK)

    def test_inside_longer_text_matches(self) -> None:
        text = "Triage note: " + fake_phi.shorthand_name() + " c/o cough x3 days, build the resource."
        self.assertEqual(level_of(text, "NAME"), Level.ASK)

    def test_labeled_name_still_denies(self) -> None:
        text = fake_phi.fake_name_label() + " and " + fake_phi.shorthand_name()
        self.assertEqual(level_of(text, "NAME"), Level.DENY)


class ShorthandLookAlikes(unittest.TestCase):
    def test_no_finding(self) -> None:
        cases = {
            "font size": f"12 {PT} Times New Roman",
            "font size two spaces": f"12  {PT} Times New Roman",
            "font size three spaces": f"12   {PT} Times New Roman",
            "glued font size": f"10{PT} Helvetica Neue Bold",
            "locale": f"{PT}-BR",
            "lowercase name": f"{PT} {fake_phi.FAKE_FIRST_NAME.lower()} {fake_phi.FAKE_LAST_NAME.lower()}",
            "capital PT": f"{PT.upper()} {fake_phi.FAKE_FIRST_NAME} {fake_phi.FAKE_LAST_NAME}",
            "heading word first": f"{PT} Data Model",
            "form word": f"{PT} Team Lead",
        }
        for kind, text in cases.items():
            with self.subTest(case=kind):
                self.assertIsNone(level_of(text, "NAME"))

    def test_known_false_alarm_language_name_asks(self) -> None:
        """Documented limit: pt plus two capitalized words that are not a name still asks."""
        text = f"{PT} Brazilian Portuguese"
        self.assertEqual(level_of(text, "NAME"), Level.ASK)


class OnlyCaseRule(unittest.TestCase):
    def test_each_verb_with_case_and_patient(self) -> None:
        for verb in ONLY_CASE_VERBS:
            for noun in (CASE, "patient"):
                with self.subTest(verb=verb, noun=noun):
                    words = [ONLY] + ([verb] if verb else []) + [noun, "in", "the", "county"]
                    self.assertEqual(level_of("the " + " ".join(words), "ONLY_CASE"), Level.ASK)

    def test_each_place_word(self) -> None:
        for place in ONLY_CASE_PLACES:
            with self.subTest(place=place):
                self.assertEqual(level_of(fake_phi.only_case_phrase(place=place), "ONLY_CASE"), Level.ASK)

    def test_state_of_capitalized_name(self) -> None:
        text = f"the {ONLY} known {CASE} in the state of Vermont"
        self.assertEqual(level_of(text, "ONLY_CASE"), Level.ASK)

    def test_upper_case_and_extra_spaces(self) -> None:
        upper = fake_phi.only_case_phrase().upper()
        spaced = f"the {ONLY}   diagnosed  {CASE}   in  our   county"
        for text in (upper, spaced):
            with self.subTest(text_kind=text[:6]):
                self.assertEqual(level_of(text, "ONLY_CASE"), Level.ASK)


class OnlyCaseLookAlikes(unittest.TestCase):
    def test_no_finding(self) -> None:
        cases = {
            "test suite": f"the {ONLY} {CASE} in the test suite",
            "state machine": f"the {ONLY} {CASE} in the state machine",
            "only one in town": f"the {ONLY} one in town",
            "only case where": f"the {ONLY} {CASE} where the loader fails",
        }
        for kind, text in cases.items():
            with self.subTest(case=kind):
                self.assertIsNone(level_of(text, "ONLY_CASE"))


class NewRulesOnOtherHooks(unittest.TestCase):
    def payloads(self, text: str) -> dict[str, dict]:
        return {
            WRITE_HOOK: {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": text}},
            BASH_HOOK: bash_payload("echo '" + text + "'"),
        }

    def test_hooks_ask(self) -> None:
        for text in (fake_phi.shorthand_name(), fake_phi.only_case_phrase()):
            for hook, payload in self.payloads(text).items():
                with self.subTest(hook=hook, text_kind=text[:4]):
                    out = run_hook(hook, payload)
                    self.assertIsNotNone(out)
                    self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")

    def test_look_alikes_quiet(self) -> None:
        for text in (f"12 {PT} Times New Roman", f"the {ONLY} {CASE} in the test suite"):
            for hook, payload in self.payloads(text).items():
                with self.subTest(hook=hook, text_kind=text[:4]):
                    self.assertIsNone(run_hook(hook, payload))


class NewRulesSpeed(unittest.TestCase):
    def test_adversarial_inputs_inside_budget(self) -> None:
        inputs = {
            "repeated pt name word": f"{PT} Aaaaaaaa ",
            "pt and capitals lines": f"{PT} AAAA BBBB CCCC\n",
            "repeated only": ONLY + " ",
            "repeated only known case": f"{ONLY} known {CASE} in the ",
            "only then spaces": ONLY + " " * ADVERSARIAL_SIZE,
            "pt then spaces": PT + " " * ADVERSARIAL_SIZE,
        }
        for name, unit in inputs.items():
            text = fill(unit, ADVERSARIAL_SIZE)
            with self.subTest(case=name):
                start = time.perf_counter()
                findings = scan_levels([text])
                elapsed = time.perf_counter() - start
                self.assertLess(elapsed, ADVERSARIAL_BUDGET_SECONDS)
                if name.endswith("then spaces"):
                    self.assertEqual(findings, [])


class CorpusStaysQuiet(unittest.TestCase):
    def test_look_alikes_in_clean_corpus(self) -> None:
        for text in (f"12 {PT} Times New Roman", f"10{PT} Helvetica Neue Bold", f"{PT}-BR", f"{PT} Team Lead",
                     f"the {ONLY} {CASE} in the test suite", f"the {ONLY} {CASE} in the state machine"):
            with self.subTest(text_kind=text[:6]):
                self.assertIn(text, clean_corpus.CLEAN_CORPUS)
                self.assertEqual(scan_levels([text]), [])


if __name__ == "__main__":
    unittest.main()
