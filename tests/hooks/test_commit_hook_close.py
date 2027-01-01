"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: proves the commit guard hook needs no change for the close: rows 1 to 9 of the bypass table
       (design Check 2) run the real hooks/git_commit_guard.sh. Rows 10 to 12 are script tests in
       tests/scripts/close/test_vault_commit.py. The hook is only run, never changed.
Ticket: TG-21 (B-07)
ChangeLog:
  - Created.

Run: python3 -B -m unittest tests/hooks/test_commit_hook_close.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
GUARD = os.path.join(REPO, "hooks", "git_commit_guard.sh")
TOOL = "$TOLLGATE_HOME/scripts/close/tg-close-tool"
CLOSE_COMMIT = TOOL + " vault_commit --key ZZ-1 TICKET/ZZ-1/note.md"
DESIGN_FORM = TOOL + " commit --key ZZ-1 TICKET/ZZ-1/note.md"
SETTINGS = os.path.join(REPO, "settings.json")


def ask_for(command: str, cwd: str) -> subprocess.CompletedProcess:
    payload = json.dumps({"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": command}})
    base = {k: v for k, v in os.environ.items() if not k.startswith("TOLLGATE_")}
    return subprocess.run([GUARD], input=payload, capture_output=True, text=True, env=base, cwd=cwd)


class CommitGuardBypassRows(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cwd = self.tmp.name  # a plain scratch folder, not a repo

    def assert_asked(self, command: str) -> None:
        done = ask_for(command, self.cwd)
        self.assertEqual(done.returncode, 0, (command, done.stderr))
        out = json.loads(done.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "ask", command)

    def assert_silent(self, command: str) -> None:
        done = ask_for(command, self.cwd)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""), command)

    def test_row_01_close_commit_command_is_not_asked(self) -> None:
        self.assert_silent(CLOSE_COMMIT)
        self.assert_silent(DESIGN_FORM)
        self.assert_silent(TOOL + " vault_commit --key ZZ-1 --sweep")

    def test_row_02_plain_git_commit_is_asked(self) -> None:
        self.assert_asked("git commit -m x")

    def test_row_03_chained_after_the_close_command_is_asked(self) -> None:
        for joiner in ("&&", ";", "||", "|", "\n"):
            self.assert_asked(CLOSE_COMMIT + (" %s " % joiner if joiner != "\n" else "\n") + "git commit -m x")

    def test_row_04_prefixed_commits_are_asked(self) -> None:
        for command in ("TG_CLOSE=1 git commit -m x", "env X=1 git commit -m x", "GIT_AUTHOR_NAME=a git commit"):
            self.assert_asked(command)

    def test_row_05_shell_wrapped_commits_are_asked(self) -> None:
        for command in ("bash -c 'git commit -m x'", 'sh -c "git commit"', 'eval "git commit -m x"'):
            self.assert_asked(command)

    def test_row_06_look_alike_text_does_not_hide_a_commit(self) -> None:
        self.assert_asked("echo tg-close-tool commit; git commit -m x")
        self.assert_asked('git commit -m "tg-close-tool commit"')

    def test_row_07_git_option_forms_are_asked(self) -> None:
        for command in ("git -C /some/vault commit -m x", "git -c user.name=a commit -m x", "/usr/bin/git commit"):
            self.assert_asked(command)

    def test_row_08_substitution_forms_are_asked(self) -> None:
        self.assert_asked("echo $(git commit -m x)")
        self.assert_asked("echo `git commit -m x`")
        self.assert_asked("$(git commit -m x)")

    def test_row_09_look_alike_path_and_the_allow_rule(self) -> None:
        self.assert_asked("/tmp/x/tg-close-tool commit --key ZZ-1 a.md && git commit -m x")
        with open(SETTINGS, encoding="utf-8") as handle:
            allow = json.load(handle)["permissions"]["allow"]
        rules = [r for r in allow if "tg-close-tool" in r]
        self.assertTrue(rules)
        for rule in rules:
            self.assertRegex(rule, r"^Bash\(\$+TOLLGATE_HOME/scripts/close/tg-close-tool:\*\)$")
        self.assertFalse([r for r in allow if re.search(r"git\s+commit", r)])


if __name__ == "__main__":
    unittest.main()
