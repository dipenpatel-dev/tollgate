"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/capture_turns.py
Ticket: TG-21 (B-06)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

DAY = "2026-12-31"


class CaptureTurns(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        sys.path.insert(0, os.path.join(helpers.REPO, "scripts"))
        from core import paths
        folder = paths.folder_name("conversations", self.fake.env)
        self.folder = os.path.join(self.fake.vault, folder)
        self.mrn = "MRN" + "7766554"
        self.turns = [{"role": "user", "text": "turn %d about the patient flow" % n} for n in range(8)]
        self.turns += [{"role": "user", "text": "lookup %s now" % self.mrn},
                       {"role": "assistant", "text": "see %s" % self.mrn}]

    def _run(self, stdin: str, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, os.path.join(helpers.CLOSE_DIR, "capture_turns.py"),
                               "--day", DAY, *extra], input=stdin, capture_output=True, text=True,
                              env=self.fake.env)

    def _day_file(self) -> str:
        return os.path.join(self.folder, DAY + ".jsonl")

    def test_ten_turns_two_phi(self) -> None:
        os.makedirs(self.folder)
        done = self._run(json.dumps(self.turns))
        self.assertEqual(done.returncode, 0, done.stderr)
        rel = os.path.relpath(self._day_file(), self.fake.vault)
        self.assertEqual(done.stdout.splitlines(), ["kept=8 dropped=2", "wrote " + rel])
        with open(self._day_file(), encoding="utf-8") as handle:
            body = handle.read()
        self.assertEqual(len(body.splitlines()), 8)
        self.assertNotIn(self.mrn, body)
        self.assertNotIn("patient flow", done.stdout + done.stderr)
        self.assertNotIn(self.mrn, done.stdout + done.stderr)

    def test_rerun_adds_nothing(self) -> None:
        os.makedirs(self.folder)
        self._run(json.dumps(self.turns))
        done = self._run(json.dumps(self.turns))
        self.assertIn("kept=0 dropped=2", done.stdout)
        self.assertIn("duplicate=8", done.stdout)
        self.assertNotIn("wrote", done.stdout)
        with open(self._day_file(), encoding="utf-8") as handle:
            self.assertEqual(len(handle.read().splitlines()), 8)
        counter = os.path.join(self.fake.state, "close", "capture-counter.json")
        with open(counter, encoding="utf-8") as handle:
            self.assertEqual(json.load(handle), {"kept": 8, "dropped": 4})

    def test_folder_absent_exit_zero_and_nothing_created(self) -> None:
        done = self._run(json.dumps(self.turns))
        self.assertEqual(done.returncode, 0)
        self.assertIn("capture folder missing, nothing written", done.stdout)
        self.assertFalse(os.path.exists(self.folder))

    def test_empty_and_non_list_input(self) -> None:
        os.makedirs(self.folder)
        for text in ("", "   \n", '{"a": 1}', "5"):
            done = self._run(text)
            self.assertEqual((done.returncode, done.stdout.strip()), (0, "kept=0 dropped=0"), text)

    def test_turn_without_text_is_dropped_and_counted(self) -> None:
        os.makedirs(self.folder)
        done = self._run(json.dumps([{"role": "user"}, {"role": "user", "text": 5}, "x",
                                     {"role": "user", "text": "fine"}]))
        self.assertEqual(done.stdout.splitlines()[0], "kept=1 dropped=3")

    def test_bad_json_no_echo(self) -> None:
        os.makedirs(self.folder)
        done = self._run("[{secret-looking " + self.mrn)
        self.assertEqual(done.returncode, 1)
        self.assertEqual(done.stdout.strip(), "bad turns json")
        self.assertNotIn(self.mrn, done.stdout + done.stderr)

    def test_bad_day_argument(self) -> None:
        os.makedirs(self.folder)
        self.assertEqual(self._run("[]", "--bogus", "x").returncode, 2)


if __name__ == "__main__":
    unittest.main()
