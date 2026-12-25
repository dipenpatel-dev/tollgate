"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for the SSN rules: label separators, dashed shape with a word window, name and nine digits
Ticket: TG-9
ChangeLog:
  - Added tests for a dash before the shape (word dash shape, digit dash shape), the
    window edge cut by a letter ("ssnx" at either end), and a single quoted key.
  - Created. Every value is joined from parts at run time, so no PHI shaped literal sits in this file.

Run: python3 -m unittest discover -s tests/hooks -p 'test_*.py'
"""

from __future__ import annotations

import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "hooks"))

import fake_phi  # noqa: E402
import clean_corpus  # noqa: E402
from phi_patterns import Level, scan_levels  # noqa: E402
from test_phi_hook_levels import BASH_HOOK, WRITE_HOOK, bash_payload, run_hook  # noqa: E402

SSN_WORD = fake_phi.fake_label("ss", "n")
GROUPS = ("0" * 3, "0" * 2, "0" * 4)
SHAPE = "-".join(GROUPS)
NINE_DIGITS = "0" * 9
FILL_CHAR = " "
SSN_WORD_WINDOW = 200


def labels(text: str) -> set[str]:
    return {f.label for f in scan_levels([text])}


def level_of(text: str, label: str) -> Level | None:
    for finding in scan_levels([text]):
        if finding.label == label:
            return finding.level
    return None


def padded(before: str, gap: int, after: str) -> str:
    return before + FILL_CHAR * gap + after


class LabeledSsnSeparators(unittest.TestCase):
    def test_quoted_key_and_equals_deny(self) -> None:
        quoted = '{"' + SSN_WORD + '": "' + SHAPE + '"}'
        equals = SSN_WORD + "=" + SHAPE
        single = "{'" + SSN_WORD + "': '" + SHAPE + "'}"
        for text in (quoted, equals, single):
            with self.subTest(text_kind=text[:2]):
                self.assertIn("SSN", labels(text))
                self.assertEqual(level_of(text, "SSN"), Level.DENY)

    def test_decoded_query_string_denies(self) -> None:
        query = "&".join((
            "name=x",
            fake_phi.fake_label("do", "b") + "=" + fake_phi.fake_iso_date(),
            fake_phi.fake_label("patient", "_", "id") + "=" + "1" * 6,
            SSN_WORD + "=" + SHAPE,
        ))
        self.assertTrue({"SSN", "DOB", "PATIENT_ID"} <= labels(query))

    def test_hooks_deny(self) -> None:
        text = '{"' + SSN_WORD + '": "' + SHAPE + '"}'
        payloads = {
            WRITE_HOOK: {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": text}},
            BASH_HOOK: bash_payload("echo '" + text + "'"),
        }
        for hook, payload in payloads.items():
            with self.subTest(hook=hook):
                out = run_hook(hook, payload)
                self.assertIsNotNone(out)
                spec = out["hookSpecificOutput"]
                self.assertEqual(spec["permissionDecision"], "deny")
                self.assertIn("SSN", spec["permissionDecisionReason"])


class ShapeWindow(unittest.TestCase):
    def test_word_before_and_after_deny(self) -> None:
        for text in (SSN_WORD + " on file " + SHAPE, SHAPE + " is the " + SSN_WORD):
            with self.subTest(text_kind=text[:3]):
                self.assertEqual(labels(text), {"SSN"})
                self.assertEqual(level_of(text, "SSN"), Level.DENY)

    def test_member_prefix_counts(self) -> None:
        text = "member_" + SSN_WORD + " " + SHAPE
        self.assertEqual(labels(text), {"SSN"})

    def test_edge_200_and_201(self) -> None:
        gap_at_edge = SSN_WORD_WINDOW - len(SSN_WORD)
        after_200 = padded(SHAPE, gap_at_edge, SSN_WORD)
        after_201 = padded(SHAPE, gap_at_edge + 1, SSN_WORD)
        before_200 = padded(SSN_WORD, gap_at_edge, SHAPE)
        before_201 = padded(SSN_WORD, gap_at_edge + 1, SHAPE)
        self.assertEqual(labels(after_200), {"SSN"})
        self.assertEqual(labels(before_200), {"SSN"})
        for text in (after_201, before_201):
            self.assertEqual(labels(text), {"SSN_UNLABELED"})
            self.assertEqual(level_of(text, "SSN_UNLABELED"), Level.ASK)

    def test_letters_around_the_word_do_not_count(self) -> None:
        text = "class" + "name " + SHAPE
        self.assertEqual(labels(text), {"SSN_UNLABELED"})

    def test_dash_before_shape_with_word_denies(self) -> None:
        text = SSN_WORD + "-" + SHAPE
        self.assertEqual(labels(text), {"SSN"})
        self.assertEqual(level_of(text, "SSN"), Level.DENY)

    def test_dash_before_shape_with_other_prefix_asks(self) -> None:
        text = "id-" + SHAPE
        self.assertEqual(labels(text), {"SSN_UNLABELED"})
        self.assertEqual(level_of(text, "SSN_UNLABELED"), Level.ASK)

    def test_digit_dash_before_or_digits_after_do_not_match(self) -> None:
        for text in ("1-" + SHAPE, "1123-" + "-".join(GROUPS[1:]), SHAPE + "0"):
            with self.subTest(text_kind=text[:3]):
                self.assertEqual(labels(text), set())

    def test_word_cut_by_trailing_letter_at_edge_asks(self) -> None:
        gap = SSN_WORD_WINDOW - len(SSN_WORD)
        text = padded(SHAPE, gap, SSN_WORD + "x")
        self.assertEqual(labels(text), {"SSN_UNLABELED"})

    def test_word_cut_by_leading_letter_at_edge_asks(self) -> None:
        gap = SSN_WORD_WINDOW - len(SSN_WORD)
        text = "x" + padded(SSN_WORD, gap, SHAPE)
        self.assertEqual(labels(text), {"SSN_UNLABELED"})

    def test_two_shapes_report_both_labels(self) -> None:
        far = FILL_CHAR * (SSN_WORD_WINDOW + 1)
        text = SSN_WORD + " " + SHAPE + far + SHAPE
        self.assertEqual(labels(text), {"SSN", "SSN_UNLABELED"})

    def test_alone_asks(self) -> None:
        self.assertEqual(labels(SHAPE), {"SSN_UNLABELED"})
        self.assertEqual(level_of(SHAPE, "SSN_UNLABELED"), Level.ASK)


class NameDigits(unittest.TestCase):
    def test_name_then_nine_digits_warns(self) -> None:
        for sep in (" ", ", ", "  "):
            with self.subTest(sep=repr(sep)):
                text = fake_phi.fake_name() + sep + NINE_DIGITS
                self.assertEqual(labels(text), {"NAME_DIGITS"})
                self.assertEqual(level_of(text, "NAME_DIGITS"), Level.WARN)

    def test_non_matches(self) -> None:
        name = fake_phi.fake_name()
        cases = {
            "stop list first word": "Summary" + " Report " + NINE_DIGITS,
            "one word": fake_phi.FAKE_LAST_NAME + " " + NINE_DIGITS,
            "lowercase words": name.lower() + " " + NINE_DIGITS,
            "eight digits": name + " " + "0" * 8,
            "ten digits": name + " " + "0" * 10,
            "digits then dash": name + " " + NINE_DIGITS + "-1",
        }
        for kind, text in cases.items():
            with self.subTest(case=kind):
                self.assertNotIn("NAME_DIGITS", labels(text))


class NearMisses(unittest.TestCase):
    def test_quiet(self) -> None:
        self.assertEqual(len(clean_corpus.SSN_NEAR_MISSES), 6)
        for text in clean_corpus.SSN_NEAR_MISSES:
            with self.subTest(text_kind=text[:5]):
                self.assertEqual(scan_levels([text]), [])
                self.assertIn(text, clean_corpus.CLEAN_CORPUS)


if __name__ == "__main__":
    unittest.main()
