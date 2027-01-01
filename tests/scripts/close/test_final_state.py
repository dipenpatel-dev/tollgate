"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/final_state.py (check, stamp, the bounded chart check)
Ticket: TG-21 (B-11)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, helpers.CLOSE_DIR)
import final_state  # noqa: E402
from core import paths  # noqa: E402

KEY = "ZZ-1"
FENCE = "`" * 3
FRONT = "---\nstatus: SHIPPED\nrepo: zzrepo\n---\n\n# State\n\n## Current state\n\nDone.\n\n"
GOOD_CHART = f"{FENCE}mermaid\nflowchart LR\n    A[start] --> B[end]\n{FENCE}\n"
BAD_CHART = f"{FENCE}mermaid\nflowchart LR\n    A[start] --> B[end]\n    style A fill:#fff\n{FENCE}\n"
FAKE_CHECKER = (
    "import os, sys\n"
    "with open(os.environ['FAKE_LOG'], 'a') as h:\n"
    "    h.write('run\\n')\n"
    "if os.environ.get('FAKE_RC') == '1':\n"
    "    print('state.md\\nchart 1 (line 3): fake finding')\n"
    "sys.exit(int(os.environ.get('FAKE_RC', '0')))\n"
)


class FinalStateBase(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        self.code_dir = os.path.join(self.fake.top, "code")
        os.makedirs(self.code_dir)
        self.fake.env["TOLLGATE_CODE_DIR"] = self.code_dir
        self.fake.env["TG_SESSION_ID"] = "sess1"
        patcher = mock.patch.dict(os.environ, self.fake.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        folder = paths.get_path("tickets") / KEY
        folder.mkdir(parents=True)
        self.state = folder / f"{KEY}-state.md"
        self.log = os.path.join(self.fake.top, "fake.log")
        self.checker = os.path.join(self.fake.top, "fake_chart_check.py")
        with open(self.checker, "w", encoding="utf-8") as handle:
            handle.write(FAKE_CHECKER)

    def write_state(self, body: str) -> None:
        self.state.write_text(FRONT + body, encoding="utf-8")

    def run_tool(self, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        merged = dict(self.fake.env, **(env or {}))
        return self.fake.script("final_state", KEY, *args, env=merged)

    def fake_env(self, rc: str) -> dict:
        return {"TOLLGATE_CHART_CHECK": self.checker, "FAKE_LOG": self.log, "FAKE_RC": rc}

    def check_runs(self) -> int:
        if not os.path.exists(self.log):
            return 0
        with open(self.log, encoding="utf-8") as handle:
            return len(handle.read().split())


class Pure(unittest.TestCase):
    def test_has_final_state(self) -> None:
        self.assertTrue(final_state.has_final_state("a\n## Final state\nx\n"))
        self.assertFalse(final_state.has_final_state("a\n## Final statement\n"))
        self.assertFalse(final_state.has_final_state(f"{FENCE}\n## Final state\n{FENCE}\n"))

    def test_stamp_once_and_inside_section(self) -> None:
        text = "## Final state\n\nbody\n\n## Next\nz\n"
        out = final_state.stamp(text, "abc1234", "zzrepo", "2026-12-31")
        self.assertIn("Written against commit abc1234 of zzrepo on 2026-12-31.", out)
        self.assertLess(out.index("Written against"), out.index("## Next"))
        self.assertEqual(final_state.stamp(out, "ffff", "zzrepo", "2027-01-01"), out)

    def test_no_section_no_change(self) -> None:
        self.assertEqual(final_state.stamp("x\n", "a", "r", "d"), "x\n")
        self.assertEqual(final_state.add_open_findings("x\n", "l"), "x\n")

    def test_labels_hold_no_document_text(self) -> None:
        out = "state.md\nchart 2 (line 9): this chart holds a host address\nAllowed here: flowchart.\n"
        self.assertEqual(final_state.finding_labels(out), "chart 2 (line 9): this chart holds a host address")
        self.assertEqual(final_state.finding_labels(""), "unspecified")


class CheckAndStamp(FinalStateBase):
    def test_check_missing_then_present(self) -> None:
        self.write_state("")
        done = self.run_tool("check")
        self.assertEqual((done.returncode, done.stdout.strip()), (1, "final state: missing"))
        self.write_state("## Final state\n\n" + GOOD_CHART)
        done = self.run_tool("check")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "final state: present"))

    def test_stamp_with_real_sha_once(self) -> None:
        repo = os.path.join(self.code_dir, "zzrepo")
        os.makedirs(repo)
        git = ["git", "-C", repo, "-c", "user.name=t", "-c", "user.email=t@example.com"]
        subprocess.run(["git", "-C", repo, "init", "-q"], check=True, env=self.fake.env)
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "x"], check=True, env=self.fake.env)
        sha = subprocess.run(["git", "-C", repo, "rev-parse", "--short", "HEAD"], capture_output=True,
                             text=True, check=True, env=self.fake.env).stdout.strip()
        self.write_state("## Final state\n\n" + GOOD_CHART)
        self.assertEqual(self.run_tool("stamp", "--date", "2026-12-31").stdout.strip(), "stamped")
        first = self.state.read_text(encoding="utf-8")
        self.assertIn(f"Written against commit {sha} of zzrepo on 2026-12-31.", first)
        self.assertEqual(self.run_tool("stamp", "--date", "2027-01-02").stdout.strip(), "already stamped")
        self.assertEqual(self.state.read_text(encoding="utf-8"), first)
        self.assertTrue(first.startswith(FRONT))

    def test_stamp_unknown_repo(self) -> None:
        self.write_state("## Final state\n\nx\n")
        self.assertEqual(self.run_tool("stamp", "--date", "2026-12-31").returncode, 0)
        self.assertIn("commit unknown of zzrepo", self.state.read_text(encoding="utf-8"))

    def test_stamp_without_section_changes_nothing(self) -> None:
        self.write_state("")
        before = self.state.read_text(encoding="utf-8")
        self.assertEqual(self.run_tool("stamp").returncode, 1)
        self.assertEqual(self.state.read_text(encoding="utf-8"), before)

    def test_missing_state_and_bad_arguments(self) -> None:
        self.assertEqual(self.run_tool("check").returncode, 2)
        self.assertIn("no state file", self.run_tool("check").stdout)
        self.assertEqual(self.run_tool("nope").returncode, 2)
        self.assertEqual(self.fake.script("final_state", "bad key", "check").returncode, 2)


class NoLockFile(FinalStateBase):
    def lock_files(self) -> list[str]:
        return sorted(p.name for p in self.state.parent.iterdir() if p.name.endswith(".lock"))

    def test_no_lock_file_after_stamp_noop_and_refusal(self) -> None:
        self.write_state("## Final state\n\n" + GOOD_CHART)
        self.assertEqual(self.run_tool("stamp", "--date", "2026-12-31").stdout.strip(), "stamped")
        self.assertEqual(self.lock_files(), [])
        self.assertEqual(self.run_tool("stamp").stdout.strip(), "already stamped")
        self.assertEqual(self.lock_files(), [])
        self.write_state("")  # no Final state section: stamp is refused
        self.assertEqual(self.run_tool("stamp").returncode, 1)
        self.assertEqual(self.lock_files(), [])

    def test_no_lock_file_after_recorded_findings(self) -> None:
        self.write_state("## Final state\n\nx\n")
        env = self.fake_env("1")
        self.run_tool("verify", env=env)
        self.run_tool("verify", env=env)
        self.assertIn("Open chart findings:", self.state.read_text(encoding="utf-8"))
        self.assertEqual(self.lock_files(), [])

    def test_a_pre_existing_lock_file_is_left_alone(self) -> None:
        self.write_state("## Final state\n\n" + GOOD_CHART)
        lock = self.state.parent / f"{KEY}-state.md.lock"
        lock.write_text("", encoding="utf-8")
        self.run_tool("stamp", "--date", "2026-12-31")
        self.assertTrue(lock.is_file())

    def test_a_failed_unlink_does_not_fail_the_stamp(self) -> None:
        self.write_state("## Final state\n\n" + GOOD_CHART)
        with mock.patch.object(final_state.Path, "unlink", side_effect=PermissionError("no")):
            self.assertEqual(final_state.cmd_stamp(self.state, "2026-12-31"), 0)


class Verify(FinalStateBase):
    def test_unfixed_findings_run_twice_then_recorded(self) -> None:
        """VS-16: a fix that does not clear the finding. Real checker, two runs, finding recorded, exit 0."""
        self.write_state("## Final state\n\n" + BAD_CHART)
        first = self.run_tool("verify")
        self.assertEqual(first.returncode, 1, first.stdout + first.stderr)
        self.assertIn("style", first.stdout)
        self.state.write_text(self.state.read_text(encoding="utf-8") + "\nA fix that changed nothing.\n",
                              encoding="utf-8")
        second = self.run_tool("verify")
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        text = self.state.read_text(encoding="utf-8")
        self.assertIn("Open chart findings: chart 1", text)
        self.assertTrue(text.startswith(FRONT))

    def test_third_call_does_not_run_checker(self) -> None:
        self.write_state("## Final state\n\nx\n")
        env = self.fake_env("1")
        codes = [self.run_tool("verify", env=env).returncode for _ in range(3)]
        self.assertEqual(codes, [1, 0, 0])
        self.assertEqual(self.check_runs(), 2)
        self.assertEqual(self.state.read_text(encoding="utf-8").count("Open chart findings:"), 1)

    def test_clean_first_run(self) -> None:
        self.write_state("## Final state\n\n" + GOOD_CHART)
        done = self.run_tool("verify")
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "charts: clean"))

    def test_checker_exit_2_is_reported_and_does_not_stop(self) -> None:
        self.write_state("## Final state\n\nx\n")
        done = self.run_tool("verify", env=self.fake_env("2"))
        self.assertEqual((done.returncode, done.stdout.strip()), (0, "chart check unavailable"))
        self.assertNotIn("Open chart findings", self.state.read_text(encoding="utf-8"))

    def test_missing_checker_program(self) -> None:
        self.write_state("## Final state\n\nx\n")
        missing = os.path.join(self.fake.top, "absent.py")
        done = self.run_tool("verify", env={"TOLLGATE_CHART_CHECK": missing})
        self.assertEqual(done.returncode, 0)
        self.assertEqual(done.stdout.strip(), "chart check unavailable")

    def test_no_section_exits_1_once_then_0(self) -> None:
        self.write_state("")
        first = self.run_tool("verify", env=self.fake_env("0"))
        self.assertEqual(first.returncode, 1)
        second = self.run_tool("verify", env=self.fake_env("0"))
        self.assertEqual((second.returncode, second.stdout.strip()), (0, "no charts written"))
        self.assertEqual(self.check_runs(), 0)

    def test_sessions_count_separately(self) -> None:
        self.write_state("## Final state\n\nx\n")
        env = self.fake_env("1")
        self.run_tool("verify", env=env)
        self.run_tool("verify", env=env)
        other = self.run_tool("verify", env=dict(env, TG_SESSION_ID="sess2"))
        self.assertEqual(other.returncode, 1)
        self.assertEqual(self.check_runs(), 3)


if __name__ == "__main__":
    unittest.main()
