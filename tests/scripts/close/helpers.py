"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: fake vault and state folder in a scratch folder, and a runner for the close scripts
Ticket: TG-21 (B-03)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
CLOSE_DIR = os.path.join(REPO, "scripts", "close")
DISPATCHER = os.path.join(CLOSE_DIR, "tg-close-tool")
sys.path.insert(0, os.path.join(REPO, "scripts"))


class FakeEnv:
    """A scratch vault, state folder and paths file. Nothing here is the real vault."""

    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self._tmp.name)
        self.vault = os.path.join(self.top, "vault")
        self.state = os.path.join(self.top, "state")
        self.paths_file = os.path.join(self.top, "paths.txt")
        self.roots = os.path.join(self.top, "roots")
        for folder in (self.vault, self.state, self.roots):
            os.makedirs(folder)
        with open(self.paths_file, "w", encoding="utf-8") as handle:
            handle.write("# fake paths file\n")
        self.env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": self.top,
            "PYTHONDONTWRITEBYTECODE": "1",
            "TOLLGATE_KNOWLEDGE": self.vault,
            "TOLLGATE_STATE_DIR": self.state,
            "TOLLGATE_PATHS": self.paths_file,
        }

    def close(self) -> None:
        self._tmp.cleanup()

    def rules_file(self) -> str:
        return os.path.join(self.state, "config", "close-rules.json")

    def script(self, name: str, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        """Run scripts/close/<name>.py directly."""
        return subprocess.run([sys.executable, os.path.join(CLOSE_DIR, name + ".py"), *args],
                              capture_output=True, text=True, env=env or self.env)

    def dispatch(self, *args: str, env: dict | None = None) -> subprocess.CompletedProcess:
        """Run the dispatcher."""
        return subprocess.run([DISPATCHER, *args], capture_output=True, text=True, env=env or self.env)
