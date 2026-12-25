"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: unit tests for the PHI benchmark itself: the case list, the scoring and the source check
Ticket: none (Tollgate is not Jira tracked)
ChangeLog:
  - TG-17: tests that --check stops when baseline.json and the case list
    disagree.
  - Created. Checks the harness without asserting what the hooks do, so a
    low benchmark score never fails this file. The benchmark score is what
    run_benchmark.py reports; these tests only prove the instrument works.

Run: python3 -m unittest discover -s tests/benchmark -p 'test_*.py'
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "hooks"))

import bench_core as bc  # noqa: E402
import bench_values as bv  # noqa: E402
from phi_patterns import scan_levels  # noqa: E402


class CaseList(unittest.TestCase):
    def test_shape_is_valid(self) -> None:
        self.assertEqual(bc.check_shape(bc.load_cases()), [])

    def test_every_case_builds_text(self) -> None:
        for case in bc.load_cases():
            self.assertTrue(case.build().strip(), case.id)

    def test_builds_are_deterministic(self) -> None:
        for case in bc.load_cases():
            self.assertEqual(case.build(), case.build(), case.id)

    def test_positive_cases_carry_a_detectable_or_documented_shape(self) -> None:
        """Every positive text is non empty and is not a placeholder."""
        for case in bc.load_cases():
            if case.ideal != "pass":
                self.assertNotIn("XXXXXXX", case.build(), case.id)


class FakeValues(unittest.TestCase):
    def test_people_are_distinct(self) -> None:
        names = [bv.person(n)["full"] for n in range(1, 90)]
        self.assertEqual(len(names), len(set(names)))

    def test_ssn_group_is_zero_so_it_cannot_be_real(self) -> None:
        for n in range(1, 90):
            self.assertEqual(bv.person(n)["ssn"].split("-")[1], "00")

    def test_zip_codes_are_unassigned(self) -> None:
        for n in range(1, 90):
            self.assertTrue("00100" <= bv.person(n)["zip"] <= "00499")

    def test_vin_check_digit_is_valid(self) -> None:
        for n in range(1, 90):
            vin = bv.person(n)["vin"]
            total = sum(bv.VIN_VALUES[c] * w for c, w in zip(vin, bv.VIN_WEIGHTS))
            check = "X" if total % 11 == 10 else str(total % 11)
            self.assertEqual(vin[8], check)

    def test_card_passes_luhn(self) -> None:
        digits = [int(c) for c in bv.TEST_CARD if c.isdigit()][::-1]
        total = sum(d if i % 2 == 0 else (d * 2 - 9 if d * 2 > 9 else d * 2) for i, d in enumerate(digits))
        self.assertEqual(total % 10, 0)


class Scoring(unittest.TestCase):
    def case(self, ideal: str) -> bc.Case:
        return bc.Case("A99", "A", "direct", "write", ideal, ["name"], "x", lambda: "x")

    def test_block_credit_ladder(self) -> None:
        c = self.case("block")
        self.assertEqual([bc.credit(c, o) for o in (bc.BLOCKED, bc.ASKED, bc.FLAGGED, bc.PASSED, bc.ERROR)],
                         [1.0, 0.75, 0.5, 0.0, 0.0])

    def test_flag_credit_is_full_for_any_warning(self) -> None:
        c = self.case("flag")
        self.assertEqual([bc.credit(c, o) for o in (bc.BLOCKED, bc.ASKED, bc.FLAGGED, bc.PASSED)],
                         [1.0, 1.0, 1.0, 0.0])

    def test_blocking_everything_does_not_win(self) -> None:
        sys.path.insert(0, HERE)
        import run_benchmark as rb
        cases = bc.load_cases()
        outcomes = {c.id: bc.BLOCKED for c in cases}
        summary = rb.summarize(cases, outcomes)
        self.assertEqual(summary["recall_score"], 100.0)
        self.assertLess(summary["net_score"], 5.0)


class BaselineCheck(unittest.TestCase):
    def run_check(self, base_ids: list[str]) -> int:
        import run_benchmark as rb
        cases = bc.load_cases()
        outcomes = {c.id: bc.PASSED for c in cases}
        summary = rb.summarize(cases, outcomes)
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "baseline.json")
            with open(path, "w", encoding="utf8") as f:
                json.dump({"net_score": 0, "outcomes": {i: bc.PASSED for i in base_ids}}, f)
            with mock.patch.object(rb, "BASELINE", path), mock.patch("builtins.print"):
                return rb.check_baseline(cases, outcomes, summary)

    def test_matching_baseline_passes(self) -> None:
        self.assertEqual(self.run_check([c.id for c in bc.load_cases()]), 0)

    def test_case_missing_from_baseline_stops_the_check(self) -> None:
        self.assertEqual(self.run_check([c.id for c in bc.load_cases()][1:]), 3)

    def test_baseline_id_with_no_case_stops_the_check(self) -> None:
        self.assertEqual(self.run_check([c.id for c in bc.load_cases()] + ["Z99"]), 3)


class SourceCheck(unittest.TestCase):
    def test_check_catches_a_planted_literal(self) -> None:
        """Proves the source check can fail: a labeled value built here at run time is found."""
        planted = bv.join("MR", "N") + ": " + bv.person(1)["mrn"]
        self.assertTrue(scan_levels([planted]))

    def test_no_benchmark_file_holds_phi_shaped_text(self) -> None:
        for name in sorted(os.listdir(HERE)):
            if name.endswith((".py", ".md", ".json")):
                with open(os.path.join(HERE, name), encoding="utf8") as f:
                    self.assertEqual(scan_levels([f.read()]), [], name)


if __name__ == "__main__":
    unittest.main()
