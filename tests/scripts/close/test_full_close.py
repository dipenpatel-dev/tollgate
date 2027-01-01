"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: scripted full closes (TG-21, B-14). The driver makes the same tool calls, in the same order, as
       commands/tg-close.md, on a fake vault that is its own git repo with a fake bare remote, a fake `gh`
       and a fake tracker adapter. The model written files are stubbed with fixed text. It counts questions
       and prints a timing table. Every folder is a tempfile scratch folder, never a real vault or repo.
Ticket: TG-21 (B-14)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
import unittest
from dataclasses import dataclass, field
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402
from test_evidence import BOARD_YAML  # noqa: E402

sys.path.insert(0, os.path.join(helpers.REPO, "scripts"))
sys.path.insert(0, helpers.CLOSE_DIR)
import tracker_close  # noqa: E402
from connectors.tracker import adapters  # noqa: E402
from core import paths  # noqa: E402

KEY = "ZB-1"
PREFIX = "ZB"
SESSION = "fullclose-1"
FAKE_TRACKER = "fakez"
DAY = "2026-12-31"
OUTCOME = "Merged and verified."
SESSION_LIMIT_SECONDS = 60.0
TICKET_LIMIT_SECONDS = 90.0
CALL_LIMIT_SECONDS = 30.0
COMMAND = Path(helpers.REPO) / "commands" / "tg-close.md"
FAKE_TOKEN = "xoxb-" + "123456789012" + "-" + "abcdefghij"  # built at run time, never printed
FORBIDDEN_GIT = {"--no-verify", "-A", "-a", "--force", "-f", "--force-with-lease", "."}
STATE_TEXT = ("---\nticket_id: %s\nstatus: SPEC_APPROVED\nrepo: zzrepo\n---\n# %s state\n"
              "Status: SPEC_APPROVED\n\n## Current state\nAll work is merged.\n\n## Next\nNone\n" % (KEY, KEY))
FINAL_STATE = "\n## Final state\n\n```mermaid\nflowchart LR\n    A[start] --> B[end]\n```\n"
FAKE_GH = '#!/bin/sh\necho \'[{"headRefName": "%s/close-ticket", "baseRefName": "main", "mergedAt": "2026-12-30T10:00:00Z", "number": 7}]\'\n' % KEY
FAKE_CHECKER = "import sys\nsys.exit(0)\n"
BOARD_WORDS = {"Done": "SHIPPED"}  # the board status the user picks, mapped to the Tollgate word
STARTER = "/tg-start\n\nLast session pending: none.\nOpen tickets to consider: none."
TIMINGS: dict[str, "Transcript"] = {}


class Stopped(Exception):
    """The close stopped on purpose: a scan finding, or a second invalid answer."""


@dataclass
class Call:
    tool: str
    args: tuple
    code: int
    out: str
    seconds: float


@dataclass
class Transcript:
    calls: list = field(default_factory=list)
    asks: list = field(default_factory=list)
    printed: list = field(default_factory=list)
    stopped: str = ""
    wall: float = 0.0
    kind: str = ""
    tracker_calls: int = 0

    def tools(self) -> list:
        return [c.tool for c in self.calls]

    def outputs(self, tool: str) -> list:
        return [c.out for c in self.calls if c.tool == tool]

    def all_text(self) -> str:
        return "\n".join([c.out for c in self.calls] + self.printed)


def command_tools() -> list:
    """The tg-close-tool names on the numbered step lines of the command, in order."""
    found = []
    for line in COMMAND.read_text(encoding="utf-8").splitlines():
        if re.match(r"^\d+\. ", line):
            found += re.findall(r"tg-close-tool (\w+)", line)
    return found


class FakeTracker:
    """A fake adapter that counts sync calls."""

    def __init__(self) -> None:
        self.calls = 0

    def sync(self, ctx: adapters.RunContext) -> int:
        self.calls += 1
        ctx.out("synced | %s | status=Done comment=posted" % ctx.argv[0])
        return 0


class FullClose(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        self.real_git = shutil.which("git")
        top = self.fake.top
        self.bin = os.path.join(top, "bin")
        self.work = os.path.join(top, "work")
        self.git_log = os.path.join(top, "git-argv.log")
        self.bare = os.path.join(top, "origin.git")
        for folder in (self.bin, self.work, os.path.join(top, "worktrees"), os.path.join(top, "scratch"),
                       os.path.join(top, "code")):
            os.makedirs(folder)
        self._script("git", '#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\nexec "%s" "$@"\n' % (self.git_log, self.real_git))
        self._script("gh", FAKE_GH)
        self._script("chart_check.py", FAKE_CHECKER, mode=0o644)
        self.env = dict(self.fake.env, PATH=self.bin + os.pathsep + self.fake.env["PATH"], TG_SESSION_ID=SESSION,
                        TOLLGATE_INITIALS="AB", TOLLGATE_CODE_DIR=os.path.join(top, "code"),
                        TOLLGATE_CHART_CHECK=os.path.join(self.bin, "chart_check.py"))
        self.names = {k: paths.folder_name(k, self.fake.env)
                      for k in ("tickets", "trajectories", "landing", "knowledge", "conversations")}
        self.ticket = Path(self.fake.vault) / self.names["tickets"] / KEY
        self.state_file = self.ticket / (KEY + "-state.md")
        self._word = False
        self._secret = False
        self.fake_tracker = FakeTracker()
        adapters.register_adapter(adapters.Adapter(FAKE_TRACKER, {"sync": self.fake_tracker.sync}))
        self.addCleanup(adapters._ADAPTERS.pop, FAKE_TRACKER, None)
        self._build_vault()
        self._configure()

    # fixture ----------------------------------------------------------------------------------

    def _script(self, name: str, text: str, mode: int = 0o755) -> None:
        path = os.path.join(self.bin, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        os.chmod(path, mode)

    def real(self, *args: str, repo: str | None = None) -> str:
        done = subprocess.run([self.real_git, "-C", repo or self.fake.vault, *args], capture_output=True,
                              text=True, env=self.fake.env)
        return done.stdout.strip()

    def put(self, path: Path | str, text: str) -> str:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return str(path)

    def _build_vault(self) -> None:
        vault = Path(self.fake.vault)
        for name in self.names.values():
            (vault / name).mkdir(parents=True, exist_ok=True)
        tickets = vault / self.names["tickets"]
        self.put(tickets / "board-mappings" / "board-z.yaml", BOARD_YAML)
        self.put(tickets / "vault-config.yaml", "local_prefix: ZZ\n")
        self.put(self.state_file, STATE_TEXT)
        self.put(self.ticket / (KEY + "-session-2026-12-30.md"), "# earlier session\nWork notes.\n")
        self.put(vault / self.names["landing"] / "session-log.md", "# Session log\n")
        self.put(vault / "notes.md", "".join("see missing-target-%d\n" % n for n in range(2)))
        self.put(vault / "README.md", "seed\n")
        self.real("init", "-q", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
            self.real("config", key, value)
        self.real("add", "-A")
        self.real("commit", "-q", "-m", "seed")
        subprocess.run([self.real_git, "init", "-q", "--bare", "-b", "main", self.bare], check=True, capture_output=True)
        self.real("remote", "add", "origin", self.bare)
        self.real("push", "-q", "-u", "origin", "main")
        self.seed_commits = self.commits()

    def _configure(self) -> None:
        with open(self.fake.paths_file, "a", encoding="utf-8") as handle:
            handle.write("vault_git: remote\n")
        route = {"routes": {PREFIX: {"tracker": FAKE_TRACKER, "statuses": {}}}}
        self.put(Path(self.fake.state) / "config" / "tracker-routes.json", json.dumps(route))
        self.tool("close_rules", "root", "set", "worktrees", os.path.join(self.fake.top, "worktrees"))
        self.tool("close_rules", "root", "set", "scratch", os.path.join(self.fake.top, "scratch"))
        self.tool("session_record", "write-new", SESSION, self.work)
        self.tool("health_baseline", "record", "--session", SESSION)

    def set_rules(self, value: str) -> None:
        self.tool("close_rules", "set", PREFIX, "tracker_comment", value)
        self.tool("close_rules", "set", PREFIX, "tracker_status", value)
        self.tool("close_rules", "set-vault", "push", value)

    def tool(self, name: str, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
        return subprocess.run([helpers.DISPATCHER, name, *args], capture_output=True, text=True, env=self.env,
                              cwd=self.work, input=stdin)

    # the driver -------------------------------------------------------------------------------

    def run_close(self, ticket: bool, answers: tuple = (), secret: bool = False) -> Transcript:
        """Make the command's calls in its order. Judgment steps are stubbed with fixed text."""
        tx = Transcript(kind="ticket" if ticket else "session")
        files: list = []
        started = time.perf_counter()

        def call(name: str, *args: str, stdin: str | None = None) -> Call:
            begin = time.perf_counter()
            done = self.tool(name, *args, stdin=stdin)
            item = Call(name, args, done.returncode, done.stdout + done.stderr, time.perf_counter() - begin)
            tx.calls.append(item)
            return item

        def tracker() -> Call:
            begin = time.perf_counter()
            buffer = io.StringIO()
            with mock.patch.dict(os.environ, self.env, clear=True), contextlib.redirect_stdout(buffer):
                code = tracker_close.main([KEY, "--outcome", OUTCOME])
            item = Call("tracker_close", (KEY,), code, buffer.getvalue(), time.perf_counter() - begin)
            tx.calls.append(item)
            return item

        def ask(prompt: str) -> str:
            tx.asks.append(prompt)
            if len(tx.asks) > len(answers):
                self.fail("the close asked a question: " + prompt[:60])
            return answers[len(tx.asks) - 1]

        close_dir = Path(self.fake.state) / "close"
        try:
            self._core(tx, call, files, close_dir, ticket, secret)
            if ticket:
                self._ticket_steps(tx, call, tracker, ask, files, close_dir)
            self._scan_and_commit(tx, call, files, ticket)
        except Stopped as stop:
            tx.stopped = str(stop)
        if not ticket and not tx.stopped:
            tx.printed.append(STARTER)
        tx.wall = time.perf_counter() - started
        return tx

    def _core(self, tx, call, files, close_dir, ticket, secret) -> None:
        vault = Path(self.fake.vault)
        key_args = (KEY,) if ticket else ()
        word = ("--word", "ticket") if self._word else ()
        evidence = call("close_evidence", *key_args, *word, "--cwd", self.work)
        tx.printed.append(evidence.out.strip())
        call("cost_line", "--tasks", "full close test")
        name = call("trajectory_sweep", "name", "--skill", tx.kind, *(("--key", KEY) if ticket else ()))
        entry = self.put(close_dir / "entry.md", "## %s 10:00 UTC - full close\nDone: a\nDecided: b\nPending: c\n"
                         "Notes: d\nCost: not tracked\n" % DAY)
        call("session_log", "append", "--entry-file", entry)
        files.append(str(vault / self.names["landing"] / "session-log.md"))
        memory = self.put(Path(self.fake.state) / "memory" / "feedback_close.md",
                          "---\nname: close\ndescription: x\nmetadata:\n  type: feedback\n---\nRule.\n")
        self._secret = secret
        if ticket:
            files.append(self.put(self.ticket / (KEY + "-session-%s.md" % DAY), "a note\n"))
        trajectory = self.put(name.out.strip(), "---\ndoc_type: trajectory\ndate: %s\nskill: %s\noutcome: success\n"
                              "---\nBody.\n" % (DAY, tx.kind))
        files.append(trajectory)
        turns = json.dumps([{"role": "user", "text": "hello"}, {"role": "assistant", "text": "hi"}])
        call("capture_turns", "--day", DAY, stdin=turns)
        files += [str(p) for p in sorted((vault / self.names["conversations"]).rglob("*")) if p.is_file()]
        self._memory = memory

    def _ticket_steps(self, tx, call, tracker, ask, files, close_dir) -> None:
        evidence = tx.printed[0]
        match = re.search(r"terminal=(\S+)", evidence)
        if not match:
            self.fail("ticket close without a terminal: " + evidence)
        word = match.group(1)
        if word == "unreadable":
            choices = re.search(r"choices=(.*)$", evidence).group(1).split(",")
            word = ""
            for _ in range(2):
                answer = ask("terminal status? choices " + ",".join(choices))
                if answer in choices:
                    word = BOARD_WORDS.get(answer, "")
                    break
            if not word:
                raise Stopped("two invalid answers, nothing written")
        call("state_close", KEY, "--terminal", word, "--date", DAY)
        files.append(str(self.state_file))
        tracker()
        shipped = self.put(self.ticket / "shipped" / (KEY + "-shipped.md"),
                           "# %s shipped\n\n## What shipped\nOne change, merged.\n\n## Key decisions\nNone.\n"
                           "\n## Patterns worth reusing\nNone.\n" % KEY + (FAKE_TOKEN + "\n" if self._secret else ""))
        files.append(shipped)
        call("retire", "--ticket", KEY, "--terminal-status", "%s %s" % (word, DAY), "--close-date", DAY,
             "--outcome-sentence", OUTCOME, "--tree", str(self.ticket),
             "--tree", str(Path(self.fake.vault) / self.names["knowledge"] / "specs" / KEY))
        call("health_baseline", "check")
        if "missing" in call("final_state", KEY, "check").out:
            with open(self.state_file, "a", encoding="utf-8") as handle:
                handle.write(FINAL_STATE)
            call("final_state", KEY, "stamp", "--date", DAY)
            call("final_state", KEY, "verify")
        call("worktree_sweep", "--apply")
        call("scratch_cleanup", KEY, "--apply")

    def _scan_and_commit(self, tx, call, files, ticket) -> None:
        written = [f for f in files + self.extra_paths(ticket) if os.path.exists(f)] + [self._memory]
        scan = call("close_scan", *written)
        if scan.code != 0:
            raise Stopped("scan finding")
        vault = Path(self.fake.vault)
        sweep = []
        for path in files + self.extra_paths(ticket):
            rel = os.path.relpath(path, vault)
            tracked = self.real("ls-files", "--error-unmatch", rel) != ""
            if (os.path.exists(path) or tracked) and rel not in sweep:
                sweep.append(rel)
        call("vault_commit", "--key", KEY if ticket else "session", "--sweep", *sweep)
        if ticket:
            call("close_outcome", KEY)

    def extra_paths(self, ticket: bool = True) -> list:
        """Paths the retire step moved: the deleted old paths and everything under archive/. None in a session close."""
        if not ticket:
            return []
        found = [str(self.ticket / (KEY + "-session-2026-12-30.md")), str(self.ticket / (KEY + "-session-%s.md" % DAY))]
        archive = self.ticket / "archive"
        if archive.is_dir():
            found += [str(p) for p in sorted(archive.rglob("*")) if p.is_file()]
        return found

    # helpers ----------------------------------------------------------------------------------

    def commits(self) -> int:
        return int(self.real("rev-list", "--count", "HEAD") or 0)

    def git_lines(self) -> list:
        if not os.path.exists(self.git_log):
            return []
        with open(self.git_log, encoding="utf-8") as handle:
            return handle.read().splitlines()

    def count_git(self, verb: str) -> int:
        return sum(1 for line in self.git_lines() if re.search(r"(^| )%s( |$)" % verb, line))

    def digest(self, path: Path) -> str:
        return hashlib.sha256(path.read_bytes()).hexdigest()

    def assert_calls_ok(self, tx: Transcript) -> None:
        """Every call exits 0, except `final_state check` which exits 1 to say the section is missing."""
        bad = [(c.tool, c.code, c.out) for c in tx.calls if c.code and c.args[:2] != (KEY, "check")]
        self.assertEqual(bad, [])

    def assert_clean_argv(self) -> None:
        for line in self.git_lines():
            tokens = line.split()
            self.assertFalse(FORBIDDEN_GIT & set(tokens), line)
            self.assertFalse([t for t in tokens if "*" in t], line)

    def assert_no_stray_files(self) -> None:
        stray = []
        for root, dirs, names in os.walk(self.fake.vault):
            dirs[:] = [d for d in dirs if d != ".git"]
            stray += [n for n in names if n.endswith(".lock") or ".tmp" in n]
        self.assertEqual(stray, [])
        self.assertEqual(self.real("status", "--porcelain"), "")
        self.assertEqual(self.real("diff", "--cached", "--name-only"), "")

    def head_names(self) -> list:
        return self.real("show", "--name-only", "--no-renames", "--format=", "HEAD").splitlines()

    def allowed_prefixes(self) -> tuple:
        n = self.names
        return (n["tickets"] + "/" + KEY + "/", n["trajectories"] + "/", n["conversations"] + "/",
                n["landing"] + "/")

    # cases ------------------------------------------------------------------------------------

    def test_a_session_close_zero_questions(self) -> None:
        before = self.digest(self.state_file)
        self.set_rules("auto")
        tx = self.run_close(ticket=False)
        TIMINGS["session close"] = tx
        self.assertEqual(tx.stopped, "")
        self.assertEqual(tx.asks, [])
        self.assertTrue(tx.printed[0].startswith("session"), tx.printed[0])
        self.assertNotIn("state_close", tx.tools())
        self.assertNotIn("tracker_close", tx.tools())
        self.assertNotIn("close_outcome", tx.tools())
        self.assertEqual(self.digest(self.state_file), before)
        text = self.state_file.read_text(encoding="utf-8")
        self.assertNotIn("terminal_status", text)
        self.assertIn("status: SPEC_APPROVED", text)
        self.assertTrue(any(line.startswith("/tg-start") for line in tx.printed[-1].splitlines()))
        self.assertEqual(self.commits(), self.seed_commits + 1)
        self.assertEqual(self.fake_tracker.calls, 0)
        self.assertEqual(self.count_git("push"), 1)
        self.assert_no_stray_files()
        self.assert_clean_argv()
        self.assert_calls_ok(tx)
        self.assertLess(tx.wall, SESSION_LIMIT_SECONDS)

    def test_b_ticket_close_auto_rules_remote(self) -> None:
        self.set_rules("auto")
        tx = self.run_close(ticket=True)
        TIMINGS["ticket close"] = tx
        self.assertEqual(tx.stopped, "")
        self.assertEqual(tx.asks, [])
        self.assertIn("ticket %s terminal=SHIPPED source=pr" % KEY, tx.printed[0])
        outcome = tx.outputs("close_outcome")[0].splitlines()
        self.assertEqual([line.split()[0] for line in outcome], ["pass"] * 4, outcome)
        self.assertEqual(self.fake_tracker.calls, 1)
        self.assertEqual(self.commits(), self.seed_commits + 1)
        self.assertEqual(self.count_git("commit"), 1)
        self.assertEqual(self.count_git("push"), 1)
        self.assertEqual(self.real("rev-list", "--count", "HEAD", repo=self.bare), str(self.commits()))
        self.assertFalse(any(line.startswith("/tg-start") for line in tx.printed))
        self.assertEqual(self.real("rev-list", "--count", "origin/main..HEAD"), "0")
        for name in self.head_names():
            self.assertTrue(name.startswith(self.allowed_prefixes()) or name == "%s/%s" % (
                self.names["landing"], "session-log.md"), name)
        self.assert_no_stray_files()
        self.assert_clean_argv()
        self.assert_calls_ok(tx)
        self.assertLess(tx.wall, TICKET_LIMIT_SECONDS)
        self.assertEqual(list(dict.fromkeys(tx.tools())), list(dict.fromkeys(command_tools())))

    def test_c_draft_rules_no_tracker_call_and_push_printed(self) -> None:
        self.set_rules("draft")
        tx = self.run_close(ticket=True)
        self.assertEqual(tx.stopped, "")
        self.assertEqual(self.fake_tracker.calls, 0)
        self.assertIn("draft for %s" % KEY, tx.outputs("tracker_close")[0])
        commit = tx.outputs("vault_commit")[0]
        self.assertIn("push: git -C", commit)
        self.assertEqual(self.count_git("push"), 0)
        self.assertEqual(self.real("rev-list", "--count", "origin/main..HEAD"), "1")
        self.assertEqual(self.real("rev-list", "--count", "HEAD", repo=self.bare), str(self.seed_commits))
        self.assertEqual(len(tx.outputs("close_outcome")[0].splitlines()), 4)
        self.assert_clean_argv()

    def test_d_unclear_evidence_asks_once_more_then_stops(self) -> None:
        self.set_rules("auto")
        self._script("gh", "#!/bin/sh\necho '[]'\n")
        self._word = True
        before = self.digest(self.state_file)
        tx = self.run_close(ticket=True, answers=("maybe", "perhaps"))
        self.assertIn("terminal=unreadable choices=", tx.printed[0])
        self.assertEqual(len(tx.asks), 2)
        self.assertIn("two invalid answers", tx.stopped)
        self.assertNotIn("state_close", tx.tools())
        self.assertEqual(self.digest(self.state_file), before)
        self.assertEqual(self.commits(), self.seed_commits)
        self.assertEqual(self.fake_tracker.calls, 0)
        self.assertEqual(self.count_git("commit"), 0)

    def test_d2_unclear_evidence_valid_answer_continues(self) -> None:
        self.set_rules("auto")
        self._script("gh", "#!/bin/sh\necho '[]'\n")
        self._word = True
        probe = self.tool("close_evidence", KEY, "--word", "ticket", "--cwd", self.work).stdout
        choice = re.search(r"choices=(.*)$", probe, re.M).group(1).split(",")[0]
        tx = self.run_close(ticket=True, answers=(choice,))
        self.assertEqual(tx.stopped, "")
        self.assertEqual(len(tx.asks), 1)
        self.assertIn("terminal written: %s" % BOARD_WORDS[choice], tx.outputs("state_close")[0])

    def test_e_secret_hit_stops_before_the_commit(self) -> None:
        self.set_rules("auto")
        tx = self.run_close(ticket=True, secret=True)
        self.assertEqual(tx.stopped, "scan finding")
        self.assertNotIn("vault_commit", tx.tools())
        self.assertEqual(self.commits(), self.seed_commits)
        self.assertEqual(self.real("diff", "--cached", "--name-only"), "")
        self.assertNotIn(FAKE_TOKEN, tx.all_text())
        self.assertNotIn("xoxb", tx.all_text())
        self.assertRegex(tx.outputs("close_scan")[0], r"\.md:\d+ ")
        direct = self.tool("vault_commit", "--key", KEY, os.path.relpath(
            self.ticket / "shipped" / (KEY + "-shipped.md"), self.fake.vault))
        self.assertEqual(direct.returncode, 1)
        self.assertNotIn(FAKE_TOKEN, direct.stdout + direct.stderr)
        self.assertEqual(self.commits(), self.seed_commits)
        self.assertEqual(self.real("diff", "--cached", "--name-only"), "")


class Timing(unittest.TestCase):
    """Runs last (name order): prints the table of the two timed closes."""

    def test_zz_timing_table(self) -> None:
        if not TIMINGS:
            self.skipTest("the timed closes did not run")
        lines = ["", "%-14s %-18s %8s" % ("close", "call", "seconds")]
        for label, tx in sorted(TIMINGS.items()):
            for item in tx.calls:
                lines.append("%-14s %-18s %8.3f" % (label, item.tool, item.seconds))
            lines.append("%-14s %-18s %8.3f" % (label, "TOTAL wall", tx.wall))
        print("\n".join(lines))
        self.assertTrue(all(c.seconds < CALL_LIMIT_SECONDS for t in TIMINGS.values() for c in t.calls))


if __name__ == "__main__":
    unittest.main()
