"""
module_name: test_screen_tg7.py
description: TG-7 AC-05 and AC-08. Search output withholds flagged passages and fails closed; eval_rag.py reads a fixed question file.
author: Dipen Patel (dipenpatel-dev)
date:
version: 1.0.0
change_log:
  1.0.0: TG-7. Initial version. The patient ID is synthetic and built at run time by tests/hooks/fake_phi.py.
"""
import contextlib
import io
import json
import pathlib
import re
import sys
import unittest
from unittest import mock

import support
from support import in_env, run_script, script_env, throwaway_home

sys.path.insert(0, str(support.ROOT / "tests" / "hooks"))
import fake_phi  # noqa: E402
import screen  # noqa: E402

# Three passages that share their words, so one query returns all three. Only the second holds a patient ID.
SHARED = "harbor ferry timetable lighthouse keeper tide chart harbor ferry timetable"
CLEAN_ONE = f"# Ferry one\n\nThe {SHARED} lists morning crossings for the north pier and its waiting room.\n"
CLEAN_TWO = f"# Ferry three\n\nThe {SHARED} lists evening crossings for the south pier and its ticket desk.\n"
QUERY = "harbor ferry timetable lighthouse keeper tide chart"


def flagged_note() -> str:
    return f"# Ferry two\n\nThe {SHARED} names a rider. {fake_phi.fake_ssn()} rode the midday crossing.\n"


def clean_markers() -> tuple[str, str]:
    return "north pier", "south pier"


@unittest.skipUnless(support.HAVE_STORE, support.NOTE)
class TestScreenOutput(unittest.TestCase):
    def setUp(self):
        self._home = throwaway_home()
        self.home, env = self._home.__enter__()
        self.addCleanup(self._home.__exit__, None, None, None)
        refs = pathlib.Path(self.home) / "vault" / "references"
        support.write(refs / "ferry-one.md", CLEAN_ONE)
        support.write(refs / "ferry-two.md", flagged_note())
        support.write(refs / "ferry-three.md", CLEAN_TWO)
        self.env = script_env(env)
        proc = run_script("build_index.py", ["--full", "--embedder", "hash"], self.env)
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def assert_one_withheld(self, text: str) -> None:
        self.assertEqual(text.count(screen.WITHHELD_TEXT), 1, text)
        self.assertNotIn(fake_phi.fake_ssn(), text)
        for marker in clean_markers():
            self.assertIn(marker, text)

    def test_ground_withholds_patient_passage(self):
        out = run_script("ground.py", ["tg-spec", QUERY], self.env)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(out.stdout.startswith("STATE: ok"), out.stdout)
        self.assert_one_withheld(out.stdout)

    def test_query_index_withholds_patient_passage(self):
        out = run_script("query_index.py", [QUERY, "--top", "5"], self.env)
        self.assertEqual(out.returncode, 0, out.stderr)
        rows = json.loads(out.stdout)
        excerpts = [r["excerpt"] for r in rows]
        self.assertEqual(excerpts.count(screen.WITHHELD_TEXT), 1, excerpts)
        withheld = [r for r in rows if r["excerpt"] == screen.WITHHELD_TEXT]
        self.assertEqual(withheld[0]["heading"], "")
        self.assert_one_withheld(out.stdout)

    def test_reference_query_withholds_patient_passage(self):
        out = run_script("reference_query.py", ["--query", QUERY, "--top", "5", "--stakes", "high"], self.env)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assert_one_withheld(out.stdout)

    def test_screen_fails_closed(self):
        import ground
        buf = io.StringIO()
        with in_env(self.env), mock.patch.object(screen, "load_scan_levels", return_value=None), \
                contextlib.redirect_stdout(buf):
            ground.main(["tg-spec", QUERY])
        lines = buf.getvalue().splitlines()
        passages = [i for i, line in enumerate(lines) if re.match(r"^\[\d+\] ", line)]
        self.assertTrue(passages, buf.getvalue())
        for i in passages:
            self.assertEqual(lines[i + 1], screen.UNAVAILABLE_TEXT)
        for marker in clean_markers():
            self.assertNotIn(marker, buf.getvalue())

    def test_query_index_and_reference_query_fail_closed(self):
        import query_index
        import reference_query
        for main, argv in ((query_index.main, [QUERY, "--top", "5"]),
                           (reference_query.main, ["--query", QUERY, "--top", "5", "--stakes", "high"])):
            buf = io.StringIO()
            with in_env(self.env), mock.patch.object(screen, "load_scan_levels", return_value=None), \
                    contextlib.redirect_stdout(buf):
                self.assertEqual(main(argv), 0)
            out = buf.getvalue()
            self.assertIn(screen.UNAVAILABLE_TEXT, out, main.__module__)
            for marker in clean_markers():
                self.assertNotIn(marker, out, main.__module__)


class TestScreenUnit(unittest.TestCase):
    def test_scan_exception_withholds_that_passage_only(self):
        def scan(texts):
            if "boom" in texts[0]:
                raise RuntimeError("scan failed")
            return []

        passages = [{"excerpt": "fine one", "heading": "h1"}, {"excerpt": "boom", "heading": "h2"},
                    {"excerpt": "fine two", "heading": "h3"}]
        out = screen.screen_passages(passages, scan)
        self.assertEqual([p["excerpt"] for p in out], ["fine one", screen.UNAVAILABLE_TEXT, "fine two"])
        self.assertEqual(out[1]["heading"], "")

    def test_input_is_not_mutated_and_missing_fields_are_safe(self):
        passages = [{"excerpt": None, "heading": None}, {"file": "a.md"}]
        out = screen.screen_passages(passages, lambda texts: [])
        self.assertEqual(passages, [{"excerpt": None, "heading": None}, {"file": "a.md"}])
        self.assertEqual(out, passages)
        self.assertIsNot(out[0], passages[0])

    def test_real_patterns_flag_the_synthetic_id(self):
        out = screen.screen_passages([{"excerpt": fake_phi.fake_ssn(), "heading": "x"},
                                      {"excerpt": "the tide chart", "heading": "y"}])
        self.assertEqual([p["excerpt"] for p in out], [screen.WITHHELD_TEXT, "the tide chart"])

    def test_load_failure_returns_none(self):
        with mock.patch.dict(sys.modules, {"phi_patterns": None}):
            self.assertIsNone(screen.load_scan_levels())


class TestQuestionHome(unittest.TestCase):
    def setUp(self):
        self._home = throwaway_home()
        self.home, env = self._home.__enter__()
        self.addCleanup(self._home.__exit__, None, None, None)
        env.pop("TOLLGATE_EVAL_CASES", None)
        self.env = script_env(env)
        self.state = pathlib.Path(env["TOLLGATE_STATE_DIR"])

    def run_eval(self, argv, env=None):
        import eval_rag
        out, err = io.StringIO(), io.StringIO()
        with in_env(env or self.env), mock.patch.object(eval_rag, "default_retrieve", lambda q: ["notes/hit.md"]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = eval_rag.main(argv)
        return code, out.getvalue(), err.getvalue()

    def write_cases(self, path: pathlib.Path, case_id: str) -> pathlib.Path:
        return support.write(path, json.dumps([{"id": case_id, "question": "q", "expected": ["notes/hit.md"]}]))

    def test_fixed_place_is_read_without_flag(self):
        self.write_cases(self.state / "eval" / "questions.json", "from-fixed-place")
        code, out, _err = self.run_eval(["--json"])
        self.assertEqual(code, 0, out)
        self.assertIn("from-fixed-place", out)

    def test_missing_question_file_names_the_path(self):
        code, _out, err = self.run_eval([])
        self.assertEqual(code, 2)
        self.assertIn(str(self.state / "eval" / "questions.json"), err)

    def test_flag_and_variable_win_over_default(self):
        self.write_cases(self.state / "eval" / "questions.json", "from-fixed-place")
        flag = self.write_cases(pathlib.Path(self.home) / "flag.json", "from-flag")
        var = self.write_cases(pathlib.Path(self.home) / "var.json", "from-variable")
        code, out, _err = self.run_eval(["--json", "--golden", str(flag)])
        self.assertEqual(code, 0)
        self.assertIn("from-flag", out)
        self.assertNotIn("from-fixed-place", out)
        code, out, _err = self.run_eval(["--json"], dict(self.env, TOLLGATE_EVAL_CASES=str(var)))
        self.assertEqual(code, 0)
        self.assertIn("from-variable", out)
        self.assertNotIn("from-fixed-place", out)


if __name__ == "__main__":
    unittest.main()
