"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: builds the six worktree fixtures of VS-14 in a scratch folder: a real git repo, a bare
       origin, a fake gh and a fake git wrapper that records its arguments.
Ticket: TG-21 (B-08)
ChangeLog:
  - Created.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
SWEEP = os.path.join(REPO, "scripts", "close", "worktree_sweep.sh")
REAL_GIT = shutil.which("git") or "git"

MERGED_CLEAN = "merged-clean"
MERGED_DIRTY = "merged-dirty"
UNMERGED = "unmerged"
DETACHED = "detached"
NOT_PUSHED = "merged-not-pushed"
FRESH = "fresh"
ALL_NAMES = (MERGED_CLEAN, MERGED_DIRTY, UNMERGED, DETACHED, NOT_PUSHED, FRESH)

FAKE_GH = """#!/bin/sh
# fake gh: pr list --state merged --head BRANCH ... answers from $FAKE_GH_MERGED (one branch per line)
if [ "${FAKE_GH_FAIL:-0}" = "1" ]; then exit 1; fi
head=""
while [ $# -gt 0 ]; do
  if [ "$1" = "--head" ]; then head="$2"; fi
  shift
done
if grep -qx "$head" "$FAKE_GH_MERGED" 2>/dev/null; then echo '[{"number":7}]'; else echo '[]'; fi
"""

FAKE_GIT = """#!/bin/sh
printf '%s\\n' "$*" >> "$FAKE_GIT_LOG"
exec "$REAL_GIT_BIN" "$@"
"""


class SweepFixture:
    """Scratch layout: root/bare.git, root/code/repo, root/wt/<six folders>, root/bin."""

    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.top = os.path.realpath(self._tmp.name)
        self.bare = os.path.join(self.top, "bare.git")
        self.code = os.path.join(self.top, "code")
        self.repo = os.path.join(self.code, "repo")
        self.wt = os.path.join(self.top, "wt")
        self.bin = os.path.join(self.top, "bin")
        self.merged_file = os.path.join(self.top, "merged.txt")
        self.git_log = os.path.join(self.top, "git.log")
        self.env = self._env()
        self._build()

    def close(self) -> None:
        self._tmp.cleanup()

    def _env(self) -> dict:
        env = dict(os.environ)
        env.update({
            "PATH": self.bin + os.pathsep + os.environ.get("PATH", ""),
            "FAKE_GH_MERGED": self.merged_file, "FAKE_GIT_LOG": self.git_log,
            "REAL_GIT_BIN": REAL_GIT, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull,
            "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid",
        })
        env.pop("TOLLGATE_PROTECTED_BRANCHES", None)
        return env

    def git(self, *args: str, cwd: str | None = None) -> str:
        done = subprocess.run([REAL_GIT, *args], cwd=cwd or self.repo, env=self.env,
                              capture_output=True, text=True, check=True)
        return done.stdout

    def _script(self, name: str, body: str) -> None:
        path = os.path.join(self.bin, name)
        with open(path, "w") as handle:
            handle.write(body)
        os.chmod(path, 0o755)

    def _commit(self, cwd: str, filename: str) -> None:
        with open(os.path.join(cwd, filename), "w") as handle:
            handle.write(filename)
        self.git("add", filename, cwd=cwd)
        self.git("commit", "-q", "-m", filename, cwd=cwd)

    def _worktree(self, name: str, *extra: str) -> str:
        path = os.path.join(self.wt, name)
        self.git("worktree", "add", "-q", *extra, path, "origin/main")
        return path

    def _build(self) -> None:
        for folder in (self.bin, self.code, self.wt):
            os.makedirs(folder)
        self._script("gh", FAKE_GH)
        self._script("git", FAKE_GIT)
        self.git("init", "-q", "--bare", "-b", "main", self.bare, cwd=self.top)
        self.git("init", "-q", "-b", "main", self.repo, cwd=self.top)
        self._commit(self.repo, "base.txt")
        self.git("remote", "add", "origin", self.bare)
        self.git("push", "-q", "origin", "main")
        self.git("fetch", "-q", "origin")
        merged = []
        for name in (MERGED_CLEAN, MERGED_DIRTY):
            path = self._worktree(name, "-b", name)
            self._commit(path, name + ".txt")
            self.git("push", "-q", "origin", f"{name}:main", cwd=path)
            self.git("fetch", "-q", "origin")
            merged.append(name)
        with open(os.path.join(self.wt, MERGED_DIRTY, "extra.txt"), "w") as handle:
            handle.write("untracked")
        path = self._worktree(UNMERGED, "-b", UNMERGED)
        self._commit(path, "u.txt")
        self._worktree(DETACHED, "--detach")
        path = self._worktree(NOT_PUSHED, "-b", NOT_PUSHED)
        self._commit(path, "n.txt")
        merged.append(NOT_PUSHED)
        self._worktree(FRESH, "-b", FRESH)
        with open(self.merged_file, "w") as handle:
            handle.write("\n".join(merged) + "\n")

    def add_merged(self, name: str) -> str:
        """Add a seventh merged, pushed, clean worktree (after the six); returns its path."""
        path = self._worktree(name, "-b", name)
        self._commit(path, name + ".txt")
        self.git("push", "-q", "origin", f"{name}:main", cwd=path)
        self.git("fetch", "-q", "origin")
        with open(self.merged_file, "a") as handle:
            handle.write(name + "\n")
        return path

    def run_sweep(self, *args: str, env: dict | None = None,
                  cwd: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", SWEEP, "--root", self.wt, *args], capture_output=True,
                              text=True, env=env or self.env, cwd=cwd)

    def worktree_list(self) -> str:
        return self.git("worktree", "list", "--porcelain")
