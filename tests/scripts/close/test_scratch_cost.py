"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for scripts/close/scratch_cleanup.py and cost_line.py (VS-15, AC-14, stale cost fix)
Ticket: TG-21 (B-09)
ChangeLog:
  - Created.

Run: bash tests/scripts/close/run.sh
"""

from __future__ import annotations

import io
import json
import os
import sys
import time
import unittest
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, helpers.CLOSE_DIR)
from core import paths  # noqa: E402
import cost_line  # noqa: E402
import scratch_cleanup  # noqa: E402
import session_record  # noqa: E402

KEY = "ZZ-1"
SID = "sess-one"
START = 1_000_000.0
BEFORE, AFTER = START - 500.0, START + 500.0
FRONT_TERMINAL = "---\nticket: ZZ-1\nterminal_status: SHIPPED 2026-12-31\n---\n"
FRONT_OPEN = "---\nticket: ZZ-1\nterminal_status:\n---\n"


class ScratchBase(unittest.TestCase):
    def setUp(self) -> None:
        self.fake = helpers.FakeEnv()
        self.addCleanup(self.fake.close)
        self.scratch = os.path.join(self.fake.top, "scratch")
        os.makedirs(self.scratch)
        with open(self.fake.paths_file, "w", encoding="utf-8") as handle:
            handle.write("scratch: %s\n" % self.scratch)
        env = dict(self.fake.env, TG_SESSION_ID=SID)
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.ticket_dir = os.path.join(self.fake.vault, paths.folder_name("tickets"), KEY)
        os.makedirs(self.ticket_dir)
        self.births: dict[str, float] = {}
        birth = mock.patch.object(scratch_cleanup, "folder_birth",
                                  side_effect=lambda f, use_birthtime=True: self.births[f.name])
        birth.start()
        self.birth_patch = birth
        self.addCleanup(birth.stop)

    def state(self, front: str, body: str = "") -> None:
        with open(os.path.join(self.ticket_dir, KEY + "-state.md"), "w", encoding="utf-8") as handle:
            handle.write(front + body)

    def record(self, cwd: str | None = None, start: float = START) -> None:
        session_record.write_new(SID, cwd or os.getcwd())
        path = os.path.join(self.fake.state, "close", "sessions", SID + ".json")
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        data["started"] = int(start)
        data["start_epoch"] = int(start)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle)

    def folder(self, name: str, born: float) -> str:
        path = os.path.join(self.scratch, name)
        os.makedirs(path)
        with open(os.path.join(path, "f.txt"), "w", encoding="utf-8") as handle:
            handle.write("x")
        self.births[name] = born
        return path

    def run_cleanup(self, *args: str) -> tuple[int, list[str]]:
        out = io.StringIO()
        with redirect_stdout(out):
            code = scratch_cleanup.main([KEY, *args])
        return code, out.getvalue().splitlines()


class RealFolders(ScratchBase):
    """Real folders and real file times: the same result on macOS and Linux."""

    def setUp(self) -> None:
        super().setUp()
        self.birth_patch.stop()

    def make(self, name: str, old_file: float | None = None) -> str:
        path = os.path.join(self.scratch, name)
        os.makedirs(path)
        for fname in ("a.txt", "b.txt"):
            with open(os.path.join(path, fname), "w", encoding="utf-8") as handle:
                handle.write("x")
        if old_file is not None:
            os.utime(os.path.join(path, "a.txt"), (old_file, old_file))
        return path

    def test_old_folder_with_files_touched_now_is_kept(self) -> None:
        path = self.make("old-touched")
        self.record(start=time.time() + 30)  # the folder was built before the session began
        self.state(FRONT_TERMINAL)
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP old-touched (built before this session)"])
        self.assertTrue(os.path.isdir(path))

    def test_old_file_inside_a_new_looking_folder_keeps_it(self) -> None:
        start = time.time() - 100
        path = self.make("holds-old-file", old_file=start - 1000)
        self.record(start=start)
        self.state(FRONT_TERMINAL)
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP holds-old-file (built before this session)"])
        self.assertTrue(os.path.isdir(path))

    def test_new_folder_with_new_files_is_deleted(self) -> None:
        start = time.time() - 100
        path = self.make("really-new")
        self.record(start=start)
        self.state(FRONT_TERMINAL)
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["DELETE really-new"])
        self.assertFalse(os.path.exists(path))

    def test_removed_cwd_keeps_everything_without_traceback(self) -> None:
        self.record()
        path = self.make("anything")
        self.state(FRONT_TERMINAL)
        with mock.patch.object(os, "getcwd", side_effect=FileNotFoundError("gone")):
            code, lines = self.run_cleanup("--apply")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["KEEP anything (session start unknown)"])
        self.assertTrue(os.path.isdir(path))


class FourFolderFixture(ScratchBase):
    def fixture(self) -> None:
        self.record()
        self.folder("new-uncited", AFTER)
        self.folder("new-cited", AFTER)
        self.folder("old-uncited", BEFORE)
        self.state(FRONT_TERMINAL, "Scratch kept: new-cited\n")

    def test_vs15_only_first_deleted_on_apply(self) -> None:
        self.fixture()
        code, lines = self.run_cleanup("--apply")
        self.assertEqual(code, 0)
        self.assertIn("DELETE new-uncited", lines)
        self.assertIn("KEEP new-cited (cited by the state file)", lines)
        self.assertIn("KEEP old-uncited (built before this session)", lines)
        self.assertEqual(sorted(os.listdir(self.scratch)), ["new-cited", "old-uncited"])

    def test_dry_run_deletes_nothing(self) -> None:
        self.fixture()
        code, lines = self.run_cleanup()
        self.assertEqual(code, 0)
        self.assertIn("DELETE new-uncited", lines)
        self.assertEqual(len(os.listdir(self.scratch)), 3)

    def test_full_path_citation_keeps(self) -> None:
        self.record()
        path = self.folder("odd", AFTER)
        self.state(FRONT_TERMINAL, "see " + path + "\n")
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP odd (cited by the state file)"])
        self.assertTrue(os.path.isdir(path))

    def test_not_terminal_keeps_all(self) -> None:
        self.record()
        self.folder("new-uncited", AFTER)
        self.state(FRONT_OPEN)
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP new-uncited (ticket not terminal)"])
        self.assertEqual(os.listdir(self.scratch), ["new-uncited"])

    def test_missing_state_file_keeps_all(self) -> None:
        self.record()
        self.folder("new-uncited", AFTER)
        shutil_target = os.path.join(self.ticket_dir, KEY + "-state.md")
        self.assertFalse(os.path.exists(shutil_target))
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP new-uncited (ticket not terminal)"])

    def test_no_session_id_keeps_all(self) -> None:
        self.record()
        self.folder("new-uncited", AFTER)
        self.state(FRONT_TERMINAL)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("TG_SESSION_ID")
            _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP new-uncited (session start unknown)"])
        self.assertEqual(os.listdir(self.scratch), ["new-uncited"])

    def test_no_record_keeps_all(self) -> None:
        self.folder("new-uncited", AFTER)
        self.state(FRONT_TERMINAL)
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP new-uncited (session start unknown)"])

    def test_record_from_other_folder_is_unknown(self) -> None:
        self.record(cwd=os.path.join(self.fake.top, "elsewhere"))
        self.folder("new-uncited", AFTER)
        self.state(FRONT_TERMINAL)
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP new-uncited (session start unknown)"])


class UnsafeChildren(ScratchBase):
    def test_symlink_and_file_kept_and_target_untouched(self) -> None:
        self.record()
        self.state(FRONT_TERMINAL)
        outside = os.path.join(self.fake.top, "outside")
        os.makedirs(outside)
        with open(os.path.join(outside, "keep.txt"), "w", encoding="utf-8") as handle:
            handle.write("x")
        os.symlink(outside, os.path.join(self.scratch, "link"))
        with open(os.path.join(self.scratch, "plain.txt"), "w", encoding="utf-8") as handle:
            handle.write("x")
        self.births.update({"link": AFTER, "plain.txt": AFTER})
        _, lines = self.run_cleanup("--apply")
        self.assertEqual(lines, ["KEEP link (symlink)", "KEEP plain.txt (not a folder)"])
        self.assertTrue(os.path.isfile(os.path.join(outside, "keep.txt")))

    def test_path_escape_kept(self) -> None:
        root = scratch_cleanup.Path(os.path.realpath(self.scratch))
        other = scratch_cleanup.Path(os.path.join(self.fake.top, "outside2"))
        os.makedirs(str(other))
        decision = scratch_cleanup.evaluate(other, root, START, True, "")
        self.assertEqual(decision, scratch_cleanup.Decision("KEEP", "outside the scratch root"))
        self.assertTrue(other.is_dir())

    def test_remove_refuses_symlink(self) -> None:
        outside = os.path.join(self.fake.top, "outside3")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.scratch, "ln"))
        root = scratch_cleanup.Path(os.path.realpath(self.scratch))
        result = scratch_cleanup.remove(root / "ln", root)
        self.assertEqual(result.action, "KEEP")
        self.assertTrue(os.path.isdir(outside))

    def test_error_in_one_folder_does_not_stop_run(self) -> None:
        self.record()
        self.state(FRONT_TERMINAL)
        self.folder("a-bad", AFTER)
        self.folder("b-good", AFTER)
        real = scratch_cleanup.decide

        def flaky(folder, *rest):
            if folder.name == "a-bad":
                raise RuntimeError("boom")
            return real(folder, *rest)

        with mock.patch.object(scratch_cleanup, "decide", side_effect=flaky):
            code, lines = self.run_cleanup("--apply")
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["KEEP a-bad (error)", "DELETE b-good"])

    def test_scratch_not_configured_exits_2(self) -> None:
        with open(self.fake.paths_file, "w", encoding="utf-8") as handle:
            handle.write("# none\n")
        code, lines = self.run_cleanup("--apply")
        self.assertEqual((code, lines), (2, ["not set up"]))

    def test_bad_arguments_exit_2(self) -> None:
        for argv in ([], [KEY, "--apply", "--apply"], [KEY, "x"], ["--apply"]):
            with redirect_stdout(io.StringIO()):
                self.assertEqual(scratch_cleanup.main(argv), 2, argv)


class BirthTime(unittest.TestCase):
    def test_mtime_fallback_uses_oldest(self) -> None:
        fake = helpers.FakeEnv()
        self.addCleanup(fake.close)
        folder = scratch_cleanup.Path(fake.top) / "f"
        folder.mkdir()
        inner = folder / "a.txt"
        inner.write_text("x")
        os.utime(str(inner), (START, START))
        os.utime(str(folder), (AFTER, AFTER))
        self.assertEqual(scratch_cleanup.folder_birth(folder, use_birthtime=False), START)

    def test_walk_cap_gives_none(self) -> None:
        fake = helpers.FakeEnv()
        self.addCleanup(fake.close)
        folder = scratch_cleanup.Path(fake.top) / "big"
        folder.mkdir()
        for i in range(4):
            (folder / ("f%d" % i)).write_text("x")
        with mock.patch.object(scratch_cleanup, "WALK_CAP", 3):
            self.assertIsNone(scratch_cleanup.folder_birth(folder, use_birthtime=False))

    def test_real_birth_is_recent(self) -> None:
        fake = helpers.FakeEnv()
        self.addCleanup(fake.close)
        value = scratch_cleanup.folder_birth(scratch_cleanup.Path(fake.top))
        self.assertLess(abs(time.time() - value), 3600)


class CostLine(unittest.TestCase):
    TODAY = "2026-12-31"

    def test_stale_line_is_not_tracked(self) -> None:
        stale = "2026-12-30 | 09:00-10:00 | $1.00 | 1K in / 1K out / 0K write / 0K read | x"
        self.assertEqual(cost_line.fresh_line(stale, self.TODAY), "Cost: not tracked")

    def test_today_line_passes_unchanged(self) -> None:
        line = "2026-12-31 | 09:00-10:00 | $1.00 | 1K in / 1K out / 0K write / 0K read | x"
        self.assertEqual(cost_line.fresh_line(line, self.TODAY), line)

    def test_garbage_line_is_not_tracked(self) -> None:
        self.assertEqual(cost_line.fresh_line("?", self.TODAY), "Cost: not tracked")
        self.assertEqual(cost_line.fresh_line("", self.TODAY), "Cost: not tracked")

    def _env(self, fake: helpers.FakeEnv, config: str, sid: str | None) -> dict:
        env = dict(fake.env, CLAUDE_CONFIG_DIR=config)
        if sid:
            env["TG_SESSION_ID"] = sid
        return env

    def test_no_session_id_or_no_transcript(self) -> None:
        fake = helpers.FakeEnv()
        self.addCleanup(fake.close)
        config = os.path.join(fake.top, "cfg")
        os.makedirs(os.path.join(config, "projects", "p1"))
        for sid in (None, "missing-id", "../bad"):
            with mock.patch.dict(os.environ, self._env(fake, config, sid), clear=True):
                self.assertEqual(cost_line.build_line("t", self.TODAY), "Cost: not tracked")

    def test_picks_session_by_id_not_newest(self) -> None:
        fake = helpers.FakeEnv()
        self.addCleanup(fake.close)
        config = os.path.join(fake.top, "cfg")
        project = os.path.join(config, "projects", "p1")
        os.makedirs(project)
        mine, newest = os.path.join(project, "mine.jsonl"), os.path.join(project, "newer.jsonl")
        for path in (mine, newest):
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("{}\n")
        os.utime(mine, (START, START))
        with mock.patch.dict(os.environ, self._env(fake, config, "mine"), clear=True):
            self.assertEqual(str(cost_line.find_transcript("mine")), mine)

    def test_real_wrapper_end_to_end_stale_and_today(self) -> None:
        fake = helpers.FakeEnv()
        self.addCleanup(fake.close)
        config = os.path.join(fake.top, "cfg")
        project = os.path.join(config, "projects", "p1")
        os.makedirs(project)
        os.makedirs(os.path.join(fake.top, "output"), exist_ok=True)
        transcript = os.path.join(project, "mine.jsonl")
        with open(transcript, "w", encoding="utf-8") as handle:
            handle.write(json.dumps({"sessionId": "mine", "type": "assistant",
                                     "timestamp": "2026-12-31T09:00:00Z",
                                     "message": {"usage": {"input_tokens": 1000, "output_tokens": 1000}}}) + "\n")
        env = self._env(fake, config, "mine")
        with mock.patch.dict(os.environ, env, clear=True):
            line = cost_line.build_line("a task", cost_line.datetime.now().astimezone().strftime("%Y-%m-%d"))
            self.assertEqual(line.split("|")[0].strip(), cost_line.datetime.now().astimezone().strftime("%Y-%m-%d"))
            stale = cost_line.build_line("a task", "1999-01-01")
            self.assertEqual(stale, "Cost: not tracked")

    def test_failing_cost_script_is_not_tracked(self) -> None:
        fake = helpers.FakeEnv()
        self.addCleanup(fake.close)
        config = os.path.join(fake.top, "cfg")
        project = os.path.join(config, "projects", "p1")
        os.makedirs(project)
        with open(os.path.join(project, "mine.jsonl"), "w", encoding="utf-8") as handle:
            handle.write("not json\n")
        with mock.patch.dict(os.environ, self._env(fake, config, "mine"), clear=True):
            self.assertEqual(cost_line.build_line("t", self.TODAY), "Cost: not tracked")

    def test_main_usage(self) -> None:
        with redirect_stdout(io.StringIO()):
            self.assertEqual(cost_line.main(["--bad"]), 2)


if __name__ == "__main__":
    unittest.main()
