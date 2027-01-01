"""Tests for close_evidence (TG-21 B-05).

Author: Dipen Patel (dipenpatel-dev)
Date:
Purpose: Prove the evidence order (state, merged pull request, board status, the word ticket,
session close), that unclear evidence never gives a terminal word, and that a failed lookup
never raises and never changes a file. A fake gh sits first on PATH. Scratch folders only.

Run: bash tests/scripts/close/run.sh
"""
from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from helpers import REPO, FakeEnv  # noqa: E402

sys.path.insert(0, os.path.join(REPO, "scripts"))
from core.paths import folder_name  # noqa: E402

KEY = "ZB-1"
BOARD_YAML = """board_id: board-z
prefix_patterns:
  - ZB
on_absent: warn
status_map:
  Done: SHIPPED
  Won't Do: ABANDONED
  Backlog Item: BACKLOG
  Doing: UNRESOLVED
"""
FAKE_GH = """#!/bin/sh
# fake gh: behaviour comes from the file gh-mode next to this script; the base branch from gh-base;
# every call's arguments are appended to gh-args. A branch name starting closed: is a pull request that
# gh lists only when --state is not merged (a closed, unmerged pull request).
HERE="$(cd "$(dirname "$0")" && pwd)"
MODE="$(cat "$HERE/gh-mode")"
BASE="$(cat "$HERE/gh-base")"
echo "$*" >> "$HERE/gh-args"
case "$*" in *"--state merged"*) MERGED=1 ;; *) MERGED=0 ;; esac
case "$MODE" in
  fail) exit 1 ;;
  none) echo '[]' ;;
  garbage) echo 'not json' ;;
  null) echo 'null' ;;
  dict) echo '{"headRefName": "x"}' ;;
  closed:*) if [ "$MERGED" = 0 ]; then echo "[{\\"headRefName\\": \\"${MODE#closed:}\\", \\"baseRefName\\": \\"$BASE\\", \\"number\\": 9}]"; else echo '[]'; fi ;;
  *) echo "[{\\"headRefName\\": \\"$MODE\\", \\"baseRefName\\": \\"$BASE\\", \\"mergedAt\\": \\"2026-12-30T10:00:00Z\\", \\"number\\": 7}]" ;;
esac
"""


def digest_all(folder: Path) -> dict[str, str]:
    return {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(folder.rglob("*")) if p.is_file()}


class EvidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = FakeEnv()
        self.addCleanup(self.fake.close)
        self.tickets = Path(self.fake.vault) / folder_name("tickets")
        (self.tickets / "board-mappings").mkdir(parents=True)
        (self.tickets / "board-mappings" / "board-z.yaml").write_text(BOARD_YAML, encoding="utf-8")
        (self.tickets / "vault-config.yaml").write_text("local_prefix: ZZ\n", encoding="utf-8")
        self.folder = self.tickets / KEY
        self.folder.mkdir()
        self.work = Path(self.fake.top) / "work"
        self.work.mkdir()
        self.bin = Path(self.fake.top) / "bin"
        self.bin.mkdir()
        gh = self.bin / "gh"
        gh.write_text(FAKE_GH, encoding="utf-8")
        gh.chmod(0o755)
        (self.bin / "gh-base").write_text("main", encoding="utf-8")
        self.gh_mode("none")

    def gh_mode(self, mode: str) -> None:
        (self.bin / "gh-mode").write_text(mode, encoding="utf-8")

    def state(self, status: str = "SPEC_APPROVED", terminal: str | None = None) -> None:
        front = f"---\nticket_id: {KEY}\nstatus: {status}\n"
        front += f"terminal_status: {terminal}\n" if terminal else ""
        (self.folder / f"{KEY}-state.md").write_text(front + f"---\nStatus: {status}\n", encoding="utf-8")

    def run_cli(self, *args: str, path: str | None = None):
        env = dict(self.fake.env)
        env["PATH"] = path if path is not None else f"{self.bin}:{env['PATH']}"
        return self.fake.script("close_evidence", *args, "--cwd", str(self.work), env=env)

    def test_no_evidence_is_a_session_close_and_changes_no_file(self) -> None:
        self.state()
        before = digest_all(Path(self.fake.vault))
        done = self.run_cli(KEY)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (
            0, "session reason=no merged pull request, no terminal status, no ticket word\n", ""))
        self.assertEqual(digest_all(Path(self.fake.vault)), before)

    def test_gh_missing_is_a_session_close_with_lookup_failed(self) -> None:
        self.state()
        before = digest_all(Path(self.fake.vault))
        empty = Path(self.fake.top) / "empty-bin"
        empty.mkdir()
        done = self.run_cli(KEY, path=str(empty))
        self.assertEqual(done.stdout,
                         "session reason=no merged pull request, no terminal status, no ticket word lookup=failed\n")
        self.assertEqual(done.returncode, 0)
        self.assertEqual(digest_all(Path(self.fake.vault)), before)

    def test_gh_failure_and_garbage_output_are_lookup_failed(self) -> None:
        self.state()
        for mode in ("fail", "garbage", "null", "dict"):
            self.gh_mode(mode)
            self.assertTrue(self.run_cli(KEY).stdout.endswith("lookup=failed\n"), mode)

    def test_a_merged_pull_request_gives_the_shipped_word(self) -> None:
        self.state()
        self.gh_mode(f"{KEY}/some-work")
        self.assertEqual(self.run_cli(KEY).stdout, f"ticket {KEY} terminal=SHIPPED source=pr pr=7\n")

    def test_gh_is_asked_for_merged_pull_requests_and_the_base_branch(self) -> None:
        self.state()
        self.gh_mode(f"{KEY}/work")
        self.run_cli(KEY)
        args = (self.bin / "gh-args").read_text(encoding="utf-8")
        self.assertIn("--state merged", args)
        self.assertRegex(args, r"--json \S*baseRefName\S*")

    def test_a_closed_unmerged_pull_request_does_not_count(self) -> None:
        self.state()
        self.gh_mode(f"closed:{KEY}/work")
        self.assertTrue(self.run_cli(KEY).stdout.startswith("session reason="))

    def test_a_merge_into_a_feature_branch_does_not_count(self) -> None:
        self.state()
        self.gh_mode(f"{KEY}/work")
        (self.bin / "gh-base").write_text("feature/other", encoding="utf-8")
        self.assertTrue(self.run_cli(KEY).stdout.startswith("session reason="))

    def test_the_protected_branches_variable_changes_the_accepted_bases(self) -> None:
        self.state()
        self.gh_mode(f"{KEY}/work")
        (self.bin / "gh-base").write_text("release", encoding="utf-8")
        env = dict(self.fake.env, PATH=f"{self.bin}:{self.fake.env['PATH']}", TOLLGATE_PROTECTED_BRANCHES="main,release")
        done = self.fake.script("close_evidence", KEY, "--cwd", str(self.work), env=env)
        self.assertEqual(done.stdout, f"ticket {KEY} terminal=SHIPPED source=pr pr=7\n")

    def test_a_legacy_recorded_word_is_replaced_and_an_invalid_one_is_no_evidence(self) -> None:
        self.state(status="CLOSED", terminal="SUPERSEDED 2026-12-01")
        self.assertEqual(self.run_cli(KEY).stdout, f"ticket {KEY} terminal=CLOSED source=state\n")
        self.state(status="Doing", terminal="BANANA 2026-12-01")
        self.assertTrue(self.run_cli(KEY).stdout.startswith("session reason="))

    def test_another_ticket_branch_with_the_same_start_does_not_count(self) -> None:
        self.state()
        self.gh_mode("ZB-10/other-work")
        self.assertTrue(self.run_cli(KEY).stdout.startswith("session reason="))

    def test_a_state_terminal_status_wins_over_everything_and_needs_no_lookup(self) -> None:
        self.state(status="CLOSED", terminal="CLOSED 2026-12-01")
        self.gh_mode("fail")
        self.assertEqual(self.run_cli(KEY).stdout, f"ticket {KEY} terminal=CLOSED source=state\n")

    def test_a_null_terminal_status_is_absent(self) -> None:
        (self.folder / f"{KEY}-state.md").write_text(
            f"---\nstatus: Doing\nterminal_status: null\n---\nStatus: Doing\n", encoding="utf-8")
        self.assertTrue(self.run_cli(KEY).stdout.startswith("session reason="))

    def test_a_terminal_board_status_gives_its_word(self) -> None:
        self.state(status="Done")
        self.assertEqual(self.run_cli(KEY).stdout, f"ticket {KEY} terminal=SHIPPED source=board\n")
        self.state(status="Won't Do")
        self.assertEqual(self.run_cli(KEY).stdout, f"ticket {KEY} terminal=ABANDONED source=board\n")

    def test_an_active_or_unmapped_board_status_is_never_terminal(self) -> None:
        for status in ("Backlog Item", "Doing", "Never Heard Of"):
            self.state(status=status)
            self.assertTrue(self.run_cli(KEY).stdout.startswith("session reason="), status)

    def test_the_word_ticket_with_an_unmapped_status_asks_with_the_board_choices(self) -> None:
        self.state(status="Doing")
        done = self.run_cli(KEY, "--word", "ticket")
        self.assertEqual(done.stdout, f"ticket {KEY} terminal=unreadable choices=Done,Won't Do\n")
        self.assertEqual(done.returncode, 0)

    def test_the_word_ticket_does_not_override_a_readable_status(self) -> None:
        self.state(status="Done")
        self.assertEqual(self.run_cli(KEY, "--word", "ticket").stdout, f"ticket {KEY} terminal=SHIPPED source=board\n")

    def test_a_missing_state_file_still_uses_the_pull_request(self) -> None:
        self.gh_mode(f"{KEY}/x")
        self.assertEqual(self.run_cli(KEY).stdout, f"ticket {KEY} terminal=SHIPPED source=pr pr=7\n")

    def test_the_key_is_inferred_from_the_branch(self) -> None:
        self.state()
        self.gh_mode(f"{KEY}/work")
        env = dict(self.fake.env)
        subprocess.run(["git", "init", "-q", "-b", f"{KEY}/work", str(self.work)], check=True, env=env)
        self.assertEqual(self.run_cli().stdout, f"ticket {KEY} terminal=SHIPPED source=pr pr=7\n")

    def test_no_key_and_no_matching_branch_is_a_session_close(self) -> None:
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.work)], check=True, env=self.fake.env)
        self.assertEqual(self.run_cli().stdout, "session reason=no ticket in this session\n")

    def test_bad_arguments_exit_2(self) -> None:
        self.assertEqual(self.run_cli("../x").returncode, 2)
        self.assertEqual(self.run_cli(KEY, "--word", "maybe").returncode, 2)

    def test_no_tickets_folder_is_not_set_up(self) -> None:
        env = dict(self.fake.env)
        env.pop("TOLLGATE_KNOWLEDGE")
        env["TOLLGATE_PATHS"] = os.path.join(self.fake.top, "missing-paths.txt")
        done = self.fake.script("close_evidence", KEY, env=env)
        self.assertEqual(done.returncode, 2)
        self.assertEqual(done.stderr, "")


if __name__ == "__main__":
    unittest.main()
