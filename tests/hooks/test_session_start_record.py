"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for hooks/session-start-record.py and scripts/close/health_baseline.py
Ticket: TG-21 (B-04)
ChangeLog:
  - Created.

Run: python3 -B -m unittest discover -s tests/hooks -p 'test_session_start_record.py'
Every test uses a fake vault and a fake state folder in a scratch folder, never the real vault.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
HOOK = os.path.join(REPO, "hooks", "session-start-record.py")
CLOSE_DIR = os.path.join(REPO, "scripts", "close")
sys.path.insert(0, os.path.join(REPO, "scripts"))
sys.path.insert(0, CLOSE_DIR)
import health_baseline  # noqa: E402
import session_record  # noqa: E402

DEAD_LINK_TARGETS = 5
WALL_TIME_CEILING_SECONDS = 5.0
CHILD_WAIT_SECONDS = 15.0
SEARCH_MODEL_MODULES = ("torch", "sentence_transformers", "transformers")


class Fake:
    """A scratch vault with dead links, a state folder, an output folder and a paths file."""

    def __init__(self, dead_links: int = DEAD_LINK_TARGETS) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self._tmp.name)
        self.vault = os.path.join(self.top, "vault")
        self.state = os.path.join(self.top, "state")
        self.output = os.path.join(self.top, "out")
        self.work = os.path.join(self.top, "work")
        self.env_file = os.path.join(self.top, "env-file")
        self.paths_file = os.path.join(self.top, "paths.txt")
        for folder in (self.vault, self.state, self.output, self.work):
            os.makedirs(folder)
        with open(self.paths_file, "w", encoding="utf-8") as handle:
            handle.write("output: %s\n" % self.output)
        self.set_dead_links(dead_links)
        self.env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": self.top,
            "PYTHONDONTWRITEBYTECODE": "1",
            "TOLLGATE_KNOWLEDGE": self.vault,
            "TOLLGATE_STATE_DIR": self.state,
            "TOLLGATE_PATHS": self.paths_file,
            "CLAUDE_ENV_FILE": self.env_file,
        }

    def set_dead_links(self, count: int) -> None:
        body = "".join("[[no-such-note-%d]]\n" % number for number in range(count))
        with open(os.path.join(self.vault, "note.md"), "w", encoding="utf-8") as handle:
            handle.write(body)

    def close(self) -> None:
        self._tmp.cleanup()

    def payload(self, session_id: str = "abc-123", cwd: str | None = None) -> str:
        return json.dumps({"session_id": session_id, "cwd": cwd or self.work, "source": "startup"})

    def hook(self, stdin: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", HOOK, *args], input=stdin, capture_output=True,
                              text=True, env=env or self.env, cwd=self.work)

    def record_path(self, session_id: str) -> str:
        return os.path.join(self.state, "close", "sessions", session_id + ".json")

    def record(self, session_id: str) -> dict:
        with open(self.record_path(session_id), encoding="utf-8") as handle:
            return json.load(handle)

    def ledger(self) -> list:
        path = os.path.join(self.output, "session-costs.jsonl")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as handle:
            return [json.loads(line) for line in handle if line.strip()]


class HookTestCase(unittest.TestCase):
    dead_links = DEAD_LINK_TARGETS

    def setUp(self) -> None:
        self.fake = Fake(self.dead_links)
        self.addCleanup(self.fake.close)

    def assertSilent(self, result: subprocess.CompletedProcess) -> None:
        self.assertEqual(result.returncode, 0)
        self.assertEqual(result.stdout, "")
        self.assertEqual(result.stderr, "")


class HookRuns(HookTestCase):
    def test_a_foreground_run_is_silent_and_records_everything(self) -> None:
        started = time.time()
        result = self.fake.hook(self.fake.payload(), "--foreground")
        elapsed = time.time() - started
        self.assertSilent(result)
        record = self.fake.record("abc-123")
        self.assertEqual(record["dead_links"], DEAD_LINK_TARGETS)
        self.assertEqual(record["cwd"], self.fake.work)
        self.assertIsInstance(record["start_epoch"], int)
        self.assertTrue(record["start_iso"])
        self.assertTrue(record["dead_links_date"])
        stubs = [entry for entry in self.fake.ledger() if entry["sessionId"] == "abc-123"]
        self.assertEqual(len(stubs), 1)
        self.assertEqual(stubs[0]["status"], "open")
        self.assertLess(elapsed, WALL_TIME_CEILING_SECONDS)
        print("hook wall time on the fixture: %.2f s" % elapsed)

    def test_a_detached_child_fills_in_the_count(self) -> None:
        self.assertSilent(self.fake.hook(self.fake.payload()))
        deadline = time.time() + CHILD_WAIT_SECONDS
        while time.time() < deadline and self.fake.record("abc-123")["dead_links"] is None:
            time.sleep(0.1)
        self.assertEqual(self.fake.record("abc-123")["dead_links"], DEAD_LINK_TARGETS)

    def test_b_broken_vault_path_exits_zero_and_prints_nothing(self) -> None:
        env = dict(self.fake.env, TOLLGATE_KNOWLEDGE=os.path.join(self.fake.top, "missing"))
        self.assertSilent(self.fake.hook(self.fake.payload(), "--foreground", env=env))
        self.assertIsNone(self.fake.record("abc-123")["dead_links"])

    def test_b_missing_state_folder_exits_zero_and_prints_nothing(self) -> None:
        env = {key: value for key, value in self.fake.env.items() if key != "TOLLGATE_STATE_DIR"}
        self.assertSilent(self.fake.hook(self.fake.payload(), "--foreground", env=env))
        self.assertFalse(os.path.exists(os.path.join(self.fake.state, "close")))

    def test_c_garbage_and_empty_stdin_exit_zero_and_print_nothing(self) -> None:
        for text in ("", "not json", "[1, 2]", "{", "null", "\x00\x01"):
            self.assertSilent(self.fake.hook(text, "--foreground"))
        self.assertFalse(os.path.exists(os.path.join(self.fake.state, "close")))
        self.assertFalse(os.path.exists(self.fake.env_file))

    def test_c_bad_child_arguments_are_silent(self) -> None:
        self.assertSilent(self.fake.hook("", "--count"))
        self.assertSilent(self.fake.hook("", "--count", "a;b"))

    def test_d_two_sessions_keep_two_baselines(self) -> None:
        self.assertSilent(self.fake.hook(self.fake.payload("first"), "--foreground"))
        self.fake.set_dead_links(7)
        self.assertSilent(self.fake.hook(self.fake.payload("second"), "--foreground"))
        self.assertEqual(self.fake.record("first")["dead_links"], 5)
        self.assertEqual(self.fake.record("second")["dead_links"], 7)

    def test_e_the_same_id_twice_keeps_the_first_baseline(self) -> None:
        self.assertSilent(self.fake.hook(self.fake.payload(), "--foreground"))
        first = self.fake.record("abc-123")
        self.fake.set_dead_links(9)
        self.assertSilent(self.fake.hook(self.fake.payload(), "--foreground"))
        again = self.fake.record("abc-123")
        self.assertEqual(again["start_epoch"], first["start_epoch"])
        self.assertEqual(again["dead_links"], 5)
        self.assertEqual(first["dead_links"], 5)

    def test_f_an_unsafe_id_writes_nothing(self) -> None:
        for bad in ("a;b", "../x", "a/b", "x" * 65, "", "a b", "$(id)"):
            self.assertSilent(self.fake.hook(self.fake.payload(bad), "--foreground"))
        self.assertFalse(os.path.exists(os.path.join(self.fake.state, "close")))
        self.assertFalse(os.path.exists(self.fake.env_file))
        self.assertEqual(self.fake.ledger(), [])

    def test_g_the_env_file_gets_exactly_one_export_line(self) -> None:
        self.assertSilent(self.fake.hook(self.fake.payload(), "--foreground"))
        with open(self.fake.env_file, encoding="utf-8") as handle:
            self.assertEqual(handle.read(), "export TG_SESSION_ID='abc-123'\n")

    def test_no_env_file_variable_means_no_env_write(self) -> None:
        env = {key: value for key, value in self.fake.env.items() if key != "CLAUDE_ENV_FILE"}
        self.assertSilent(self.fake.hook(self.fake.payload(), "--foreground", env=env))
        self.assertFalse(os.path.exists(self.fake.env_file))
        self.assertEqual(self.fake.record("abc-123")["dead_links"], DEAD_LINK_TARGETS)

    def test_a_missing_payload_folder_still_records(self) -> None:
        missing = os.path.join(self.fake.top, "gone")
        self.assertSilent(self.fake.hook(self.fake.payload(cwd=missing), "--foreground"))
        self.assertEqual(self.fake.record("abc-123")["cwd"], missing)

    def test_old_records_are_pruned_and_other_files_are_kept(self) -> None:
        folder = os.path.join(self.fake.state, "close", "sessions")
        os.makedirs(folder)
        old, keep_name = os.path.join(folder, "old-one.json"), os.path.join(folder, "notes.txt")
        for path in (old, keep_name):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{}")
            long_ago = time.time() - (session_record.RETENTION_DAYS + 1) * session_record.SECONDS_PER_DAY
            os.utime(path, (long_ago, long_ago))
        self.assertSilent(self.fake.hook(self.fake.payload(), "--foreground"))
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(keep_name))
        self.assertTrue(os.path.exists(self.fake.record_path("abc-123")))


NOISY_WRAPPER = """
import os, runpy, sys
sys.path[:0] = [%(close)r, %(scripts)r]
import core.session_cost as session_cost
def noisy(session_id):
    os.write(1, b"RAW-OUT\\n"); os.write(2, b"RAW-ERR\\n")
    print("py-out"); sys.stderr.write("py-err\\n"); sys.stdout.flush(); sys.stderr.flush()
session_cost.run_start = noisy
sys.argv = [%(hook)r, "--foreground"]
runpy.run_path(%(hook)r, run_name="__main__")
"""
DUP2_LINES = ("os.dup2(_NULL_FD, 1)", "os.dup2(_NULL_FD, 2)")


class Silence(HookTestCase):
    """A library that writes to stdout or stderr must still leave the hook output empty."""

    def run_noisy(self, hook_path: str, scripts: str) -> subprocess.CompletedProcess:
        code = NOISY_WRAPPER % {"close": os.path.join(scripts, "close"), "scripts": scripts, "hook": hook_path}
        return subprocess.run([sys.executable, "-B", "-c", code], input=self.fake.payload(), capture_output=True,
                              text=True, env=self.fake.env, cwd=self.fake.work)

    def test_a_noisy_library_call_leaves_the_output_empty(self) -> None:
        self.assertSilent(self.run_noisy(HOOK, os.path.join(REPO, "scripts")))

    def test_removing_either_dup2_line_makes_the_noise_audible(self) -> None:
        with open(HOOK, encoding="utf-8") as handle:
            source = handle.read()
        for line in DUP2_LINES:
            self.assertEqual(source.count(line), 1, line)
            top = os.path.join(self.fake.top, "mutant-" + line[-2])
            os.makedirs(os.path.join(top, "hooks"))
            os.symlink(os.path.join(REPO, "scripts"), os.path.join(top, "scripts"))
            mutant = os.path.join(top, "hooks", "session-start-record.py")
            with open(mutant, "w", encoding="utf-8") as handle:
                handle.write(source.replace(line, "pass"))
            result = self.run_noisy(mutant, os.path.join(top, "scripts"))
            self.assertNotEqual(result.stdout + result.stderr, "", line)


class EnvFileFailure(HookTestCase):
    def test_a_failing_env_write_still_records_cost_start_and_dead_links(self) -> None:
        env = dict(self.fake.env, CLAUDE_ENV_FILE=self.fake.work)  # a folder: opening it for append fails
        self.assertSilent(self.fake.hook(self.fake.payload(), "--foreground", env=env))
        self.assertEqual(self.fake.record("abc-123")["dead_links"], DEAD_LINK_TARGETS)
        stubs = [entry for entry in self.fake.ledger() if entry["sessionId"] == "abc-123"]
        self.assertEqual(len(stubs), 1)

    def test_record_start_returns_the_id_when_the_env_write_fails(self) -> None:
        env = dict(self.fake.env, CLAUDE_ENV_FILE=self.fake.work)
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(session_record.record_start({"session_id": "abc-123", "cwd": self.fake.work}), "abc-123")
        self.assertTrue(os.path.exists(self.fake.record_path("abc-123")))


class NoSearchModel(HookTestCase):
    def test_i_counting_loads_no_search_model(self) -> None:
        code = ("import sys; sys.path[:0] = [%r, %r]; import health_baseline; "
                "print(health_baseline.count_dead_links()); "
                "print(','.join(m for m in %r if m in sys.modules))"
                % (CLOSE_DIR, os.path.join(REPO, "scripts"), SEARCH_MODEL_MODULES))
        result = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True,
                                env=self.fake.env, cwd=self.fake.work)
        self.assertEqual(result.stdout.split("\n")[:2], [str(DEAD_LINK_TARGETS), ""], result.stderr)


class Check(HookTestCase):
    def setUp(self) -> None:
        super().setUp()
        patcher = mock.patch.dict(os.environ, self.fake.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def start(self, session_id: str = "abc-123") -> None:
        self.assertSilent(self.fake.hook(self.fake.payload(session_id), "--foreground"))

    def test_j_equal_count_passes(self) -> None:
        self.start()
        self.assertEqual(health_baseline.check("abc-123", cwd=self.fake.work), (True, "dead links 5 to 5"))

    def test_j_a_higher_count_fails_with_both_numbers(self) -> None:
        self.start()
        self.fake.set_dead_links(7)
        self.assertEqual(health_baseline.check("abc-123", cwd=self.fake.work),
                         (False, "dead links rose from 5 to 7"))

    def test_j_a_lower_count_passes(self) -> None:
        self.start()
        self.fake.set_dead_links(2)
        self.assertEqual(health_baseline.check("abc-123", cwd=self.fake.work), (True, "dead links 5 to 2"))

    def test_j_a_missing_file_is_no_baseline(self) -> None:
        self.assertEqual(health_baseline.check("never-seen", cwd=self.fake.work), (False, "no baseline"))

    def test_j_a_null_count_is_no_baseline(self) -> None:
        session_record.write_new("abc-123", self.fake.work)
        self.assertEqual(health_baseline.check("abc-123", cwd=self.fake.work), (False, "no baseline"))

    def test_k_a_different_folder_is_treated_as_unknown(self) -> None:
        self.start()
        passed, reason = health_baseline.check("abc-123", cwd=self.fake.top)
        self.assertFalse(passed)
        self.assertTrue(reason.startswith("no baseline"), reason)

    def test_record_sets_the_baseline_and_creates_a_missing_record(self) -> None:
        self.assertEqual(health_baseline.record("fresh"), 0)
        self.assertEqual(session_record.read("fresh")["dead_links"], DEAD_LINK_TARGETS)

    def test_a_vault_that_cannot_be_scanned_is_not_a_pass(self) -> None:
        self.start()
        with mock.patch.dict(os.environ, {"TOLLGATE_KNOWLEDGE": os.path.join(self.fake.top, "missing")}):
            self.assertEqual(health_baseline.check("abc-123", cwd=self.fake.work),
                             (False, "dead link count failed"))

    def test_command_line_exit_codes(self) -> None:
        def run(*args: str, extra: dict | None = None) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, "-B", os.path.join(CLOSE_DIR, "health_baseline.py"), *args],
                                  capture_output=True, text=True, env=dict(self.fake.env, **(extra or {})),
                                  cwd=self.fake.work)
        self.assertEqual(run("record", "--session", "abc-123").returncode, 0)
        ok = run("check", "--session", "abc-123")
        self.assertEqual((ok.returncode, ok.stdout), (0, "ok dead links 5 to 5\n"))
        self.fake.set_dead_links(6)
        failed = run("check", extra={"TG_SESSION_ID": "abc-123"})
        self.assertEqual((failed.returncode, failed.stdout), (1, "fail dead links rose from 5 to 6\n"))
        none = run("check")
        self.assertEqual((none.returncode, none.stdout), (1, "fail no baseline\n"))
        self.assertEqual(run().returncode, 2)
        self.assertEqual(run("record").returncode, 2)
        self.assertEqual(run("check", "--bad").returncode, 2)


if __name__ == "__main__":
    unittest.main()
