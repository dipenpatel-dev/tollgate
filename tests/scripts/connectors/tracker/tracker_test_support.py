# Module:      tracker_test_support.py
# Description: Shared helpers for the tracker connector tests: module path, a temp environment, a command runner.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       tests only; nothing here touches the network or a real vault
# Version:     1.0
# ChangeLog:
#   - First version.

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SCRIPTS = ROOT / "scripts"
for entry in (str(HERE), str(SCRIPTS), str(ROOT / "tests" / "harness")):
    if entry not in sys.path:
        sys.path.insert(0, entry)

from connectors.tracker import cli  # noqa: E402
from core.paths import folder_name  # noqa: E402

CREATE_ARGS = ["--title", "A new ticket", "--priority", "P2", "--scope", "scripts",
               "--repo", "demo-repo", "--type", "feature"]


def create_argv(prefix: str, *extra: str) -> list[str]:
    return ["create", "--prefix", prefix, *CREATE_ARGS, *extra]


class TrackerCase(unittest.TestCase):
    """A temp folder with a state folder, a tickets folder, an environment and a runner that collects output."""

    def setUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.state = self.base / "state-dir"
        self.vault = self.base / "vault-dir"
        self.state.mkdir()
        self.vault.mkdir()
        self.env = {
            "TOLLGATE_STATE_DIR": str(self.state),
            "TOLLGATE_KNOWLEDGE": str(self.vault),
            "TOLLGATE_CONNECTORS": str(self.state / "connectors-file"),
            "TOLLGATE_NONINTERACTIVE": "1",
        }
        self.tickets = self.vault / folder_name("tickets", self.env)
        self.lines: list[str] = []

    def run_cli(self, argv: list[str], **kwargs: object) -> int:
        self.lines.clear()
        return cli.main(argv, env=self.env, out=self.lines.append, **kwargs)  # type: ignore[arg-type]

    def make_ticket_dir(self, *parts: str) -> Path:
        path = self.tickets.joinpath(*parts)
        path.mkdir(parents=True)
        return path

    def folder_names(self) -> list[str]:
        found = [p.relative_to(self.tickets).as_posix() for p in self.tickets.rglob("*") if p.is_dir()]
        return sorted(found)
