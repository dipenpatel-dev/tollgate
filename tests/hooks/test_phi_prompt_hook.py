"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for pre-submit-scan-phi.py: stop levels, silent pass, message safety, fail closed, speed, wiring
Ticket: TG-8
ChangeLog:
  - Created. Every value is joined from parts at run time, so no PHI shaped literal sits in this file.

Run: python3 -m unittest discover -s tests/hooks -p 'test_*.py'
"""

from __future__ import annotations

import copy
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
HOOKS = os.path.join(REPO, "hooks")
sys.path.insert(0, HERE)
sys.path.insert(0, HOOKS)

import check_hook_inventory  # noqa: E402
import clean_corpus  # noqa: E402
import fake_phi  # noqa: E402

HOOK = "pre-submit-scan-phi.py"
HOOK_PATH = os.path.join(HOOKS, HOOK)
EVENT = "UserPromptSubmit"
FOOTER = ("Remove the patient details and send it again. "
          "The blocked text can remain in the local transcript and prompt history.")
SLICE = 8
ONE_MB = 1024 * 1024
SPEED_BUDGET_SECONDS = 5.0
PROCESS_LIMIT_SECONDS = 60
TIMEOUT_SECONDS = 10


def hook_env() -> dict[str, str]:
    return {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""), "CLAUDE_DOTFILES": REPO}


def run(raw: str, hook_path: str = HOOK_PATH) -> subprocess.CompletedProcess:
    return subprocess.run([hook_path], input=raw, capture_output=True, text=True, env=hook_env(),
                          timeout=PROCESS_LIMIT_SECONDS)


def run_prompt(prompt: object) -> subprocess.CompletedProcess:
    return run(json.dumps({"hook_event_name": EVENT, "prompt": prompt}))


def deny_text() -> str:
    return " ".join((fake_phi.fake_name_label(), fake_phi.fake_mrn(), fake_phi.fake_dob()))


def ask_texts() -> dict[str, str]:
    return {"shorthand": fake_phi.shorthand_name() + " c/o cough", "only case": fake_phi.only_case_phrase()}


def prompt_entries(settings: dict) -> list[dict]:
    return [h for g in settings.get("hooks", {}).get(EVENT, []) for h in g.get("hooks", [])
            if HOOK in h.get("command", "")]


def load_settings() -> dict:
    with open(os.path.join(REPO, "settings.json"), encoding="utf8") as handle:
        return json.load(handle)


class StopLevels(unittest.TestCase):
    def assert_blocked(self, proc: subprocess.CompletedProcess) -> None:
        self.assertEqual(proc.returncode, 2)
        out = json.loads(proc.stdout)
        self.assertEqual(out["decision"], "block")
        self.assertEqual(out["reason"], proc.stderr.strip())
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], EVENT)
        self.assertIs(out["hookSpecificOutput"]["suppressOriginalPrompt"], True)

    def test_deny_text_blocks(self) -> None:
        self.assert_blocked(run_prompt(deny_text()))

    def test_ask_texts_block(self) -> None:
        for kind, text in ask_texts().items():
            with self.subTest(kind=kind):
                self.assert_blocked(run_prompt(text))


class SilentPass(unittest.TestCase):
    def test_passes_with_no_output(self) -> None:
        cases = {
            "clean": "Please refactor the loader so it retries three times.",
            "warn only titled name": fake_phi.fake_titled_name(),
            "empty": "",
            "blank": "  \n\t ",
        }
        for kind, text in cases.items():
            with self.subTest(kind=kind):
                proc = run_prompt(text)
                self.assertEqual(proc.returncode, 0)
                self.assertEqual(proc.stdout, "")
                self.assertEqual(proc.stderr, "")


class MessageSafety(unittest.TestCase):
    def test_no_prompt_text_in_output(self) -> None:
        texts = [deny_text(), *ask_texts().values()]
        for text in texts:
            with self.subTest(text_kind=text[:4]):
                proc = run_prompt(text)
                combined = proc.stdout + proc.stderr
                reason = json.loads(proc.stdout)["reason"]
                for i in range(len(text) - SLICE + 1):
                    piece = text[i:i + SLICE]
                    self.assertNotIn(piece, combined.replace(FOOTER, ""), f"slice at {i}")
                self.assertRegex(reason, r"[A-Z_]+ \((deny|ask)\)")
                self.assertTrue(reason.endswith(FOOTER))


class FailClosed(unittest.TestCase):
    def test_bad_payloads_block(self) -> None:
        cases = {
            "not json": "not json at all",
            "empty stdin": "",
            "list": json.dumps([1, 2]),
            "string": json.dumps("hello"),
            "no prompt": json.dumps({"hook_event_name": EVENT}),
            "number prompt": json.dumps({"prompt": 7}),
            "null prompt": json.dumps({"prompt": None}),
        }
        for kind, raw in cases.items():
            with self.subTest(kind=kind):
                proc = run(raw)
                self.assertEqual(proc.returncode, 2)
                self.assertIn("could not read the prompt", proc.stderr)
                self.assertEqual(json.loads(proc.stdout)["decision"], "block")

    def hook_copy(self, folder: str, patterns_source: str | None) -> str:
        target = os.path.join(folder, HOOK)
        shutil.copy2(HOOK_PATH, target)
        if patterns_source is not None:
            with open(os.path.join(folder, "phi_patterns.py"), "w", encoding="utf8") as handle:
                handle.write(patterns_source)
        return target

    def test_missing_or_broken_patterns_block(self) -> None:
        cases = {
            "missing": (None, "ModuleNotFoundError"),
            "raises on import": ("raise RuntimeError('broken')\n", "RuntimeError"),
        }
        for kind, (source, error_type) in cases.items():
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as folder:
                proc = run(json.dumps({"prompt": "hello"}), self.hook_copy(folder, source))
                self.assertEqual(proc.returncode, 2)
                self.assertIn(f"({error_type})", proc.stderr)
                self.assertNotIn("broken", proc.stderr + proc.stdout)


class Speed(unittest.TestCase):
    def test_one_megabyte_clean_prompt(self) -> None:
        unit = "\n".join(clean_corpus.CLEAN_CORPUS) + "\n"
        text = (unit * (ONE_MB // len(unit) + 1))[:ONE_MB]
        start = time.perf_counter()
        proc = run_prompt(text)
        elapsed = time.perf_counter() - start
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertLess(elapsed, SPEED_BUDGET_SECONDS)


class Wiring(unittest.TestCase):
    def test_settings_entry(self) -> None:
        entries = prompt_entries(load_settings())
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["timeout"], TIMEOUT_SECONDS)
        self.assertEqual(entries[0]["onFailure"], "block")
        self.assertNotIn(" ", entries[0]["command"].replace("$CLAUDE_DOTFILES/hooks/" + HOOK, ""))

    def test_inventory_clean(self) -> None:
        self.assertEqual(check_hook_inventory.find_problems(), [])

    def test_inventory_reports_drift(self) -> None:
        for field in ("onFailure", "timeout"):
            with self.subTest(removed=field):
                settings = copy.deepcopy(load_settings())
                for entry in prompt_entries(settings):
                    entry.pop(field)
                problems = (check_hook_inventory.hooks_not_blocking(settings)
                            + check_hook_inventory.prompt_hook_timeout_problems(settings))
                self.assertTrue(any(HOOK in p for p in problems), problems)

    def test_inventory_rejects_long_timeout(self) -> None:
        settings = copy.deepcopy(load_settings())
        for entry in prompt_entries(settings):
            entry["timeout"] = TIMEOUT_SECONDS + 1
        self.assertTrue(check_hook_inventory.prompt_hook_timeout_problems(settings))

    def test_executable(self) -> None:
        self.assertTrue(os.stat(HOOK_PATH).st_mode & stat.S_IXUSR)


if __name__ == "__main__":
    unittest.main()
