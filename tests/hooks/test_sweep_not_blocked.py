"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: the close's sweep command is not blocked by guard_worktree_remove.sh or by the code folder
       guard, and the sweep still runs with those hooks wired
Ticket: TG-21 (B-08)
ChangeLog:
  - Created.

Run: python3 -m unittest discover -s tests/hooks -p test_sweep_not_blocked.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "scripts", "close"))
import sweep_fixture as fx  # noqa: E402

HOOKS = os.path.join(fx.REPO, "hooks")
REMOVE_GUARD = "guard_worktree_remove.sh"
CODE_GUARD = "pre-tool-bash-guard-code-dir.py"


def hook(script: str, command: str, env: dict, cwd: str) -> subprocess.CompletedProcess:
    body = json.dumps({"tool_name": "Bash", "cwd": cwd, "tool_input": {"command": command}})
    return subprocess.run([os.path.join(HOOKS, script)], input=body, capture_output=True, text=True, env=env)


class SweepNotBlocked(unittest.TestCase):
    def setUp(self) -> None:
        self.fx = fx.SweepFixture()
        self.addCleanup(self.fx.close)
        self.env = {**self.fx.env, "TOLLGATE_CODE_DIR": self.fx.code}
        self.commands = (
            f"bash {fx.SWEEP} --apply",
            "tg-close-tool worktree_sweep --apply",
            f"bash {fx.SWEEP} --root {self.fx.wt} --apply",
        )

    def test_no_deny_from_either_hook(self) -> None:
        for command in self.commands:
            for script in (REMOVE_GUARD, CODE_GUARD):
                done = hook(script, command, self.env, self.fx.repo)
                self.assertEqual(done.returncode, 0, (script, command, done.stderr))
                self.assertNotIn("deny", done.stdout, (script, command))

    def test_sweep_runs_with_the_hooks_wired(self) -> None:
        for script in (REMOVE_GUARD, CODE_GUARD):
            done = hook(script, self.commands[2], self.env, self.fx.repo)
            self.assertEqual((done.returncode, done.stdout), (0, ""), script)
        result = self.fx.run_sweep("--apply", env=self.env)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("REMOVED", result.stdout)
        self.assertFalse(os.path.exists(os.path.join(self.fx.wt, fx.MERGED_CLEAN)))


if __name__ == "__main__":
    unittest.main()
