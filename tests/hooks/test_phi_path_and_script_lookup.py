"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for TG-14: the write hook scans the target path, the MRN label may sit against
its digits, the Bash hook resolves a plain NAME=value before a script word, and a comment
line no longer hides the script
Ticket: TG-14
ChangeLog:
  - Created. Every value is joined from parts at run time, so no PHI shaped literal sits in
    this file.

Run: python3 -m unittest discover -s tests/hooks -p 'test_*.py'
"""

from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
HOOKS = os.path.join(REPO, "hooks")
sys.path.insert(0, HERE)
sys.path.insert(0, HOOKS)

import fake_phi  # noqa: E402
import phi_patterns  # noqa: E402

BASH_HOOK = "pre-tool-bash-scan-phi.py"
WRITE_HOOK = "pre-tool-write-scan-phi.py"
PROCESS_LIMIT_SECONDS = 60
MRN_LABEL = fake_phi.fake_label("MR", "N")
MRN_VALUE = fake_phi.fake_mrn_value()
REPEATED_VALUE = "7" * 7


def load_bash_hook():
    """The Bash hook as a module, without running its main."""
    path = os.path.join(HOOKS, BASH_HOOK)
    with open(path, encoding="utf-8") as handle:
        source = handle.read().split("\ntry:\n    main()")[0]
    namespace: dict = {"__name__": "bash_hook_under_test"}
    exec(compile(source, path, "exec"), namespace)
    return namespace


def run_hook(name: str, payload: object) -> dict | None:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""), "CLAUDE_DOTFILES": REPO}
    done = subprocess.run([os.path.join(HOOKS, name)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, timeout=PROCESS_LIMIT_SECONDS)
    out = done.stdout.strip()
    return json.loads(out) if out else None


def decision(output: dict | None) -> str | None:
    return (output or {}).get("hookSpecificOutput", {}).get("permissionDecision")


def write_payload(tool: str, path: str, content: str = "header only") -> dict:
    field = {"Write": "content", "Edit": "new_string", "NotebookEdit": "new_source"}[tool]
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    return {"tool_name": tool, "tool_input": {key: path, field: content}}


class MrnWithoutSeparator(unittest.TestCase):
    def labels(self, text: str) -> list[str]:
        return [f.label for f in phi_patterns.scan_levels([text])]

    def test_glued_label_matches(self) -> None:
        self.assertIn("MRN", self.labels(MRN_LABEL + MRN_VALUE))

    def test_separated_forms_still_match(self) -> None:
        for sep in (": ", "=", " ", "-", "#"):
            self.assertIn("MRN", self.labels(MRN_LABEL + sep + MRN_VALUE), sep)

    def test_repeated_digit_placeholder_still_skipped(self) -> None:
        self.assertNotIn("MRN", self.labels(MRN_LABEL + REPEATED_VALUE))

    def test_short_digit_run_passes(self) -> None:
        self.assertNotIn("MRN", self.labels(MRN_LABEL + "1234"))

    def test_letters_or_underscores_between_label_and_digits_still_pass(self) -> None:
        lower = MRN_LABEL.lower()
        for text in (f"{lower}_export_20240101.csv", f"{MRN_LABEL}_BATCH_{MRN_VALUE}",
                     f"{MRN_LABEL}A{MRN_VALUE}", f"table {lower}_20240115"):
            self.assertNotIn("MRN", self.labels(text), text)

    def test_digit_run_longer_than_ten_passes(self) -> None:
        self.assertNotIn("MRN", self.labels(MRN_LABEL + "1" * 14))

    def test_known_false_alarm_label_glued_to_a_date_in_a_file_name(self) -> None:
        # Documented in docs/hooks.md: the word MRN glued to eight digits is flagged.
        self.assertIn("MRN", self.labels(f"report_{MRN_LABEL}20241231.csv"))


class WritePathScan(unittest.TestCase):
    def test_path_with_identifier_is_denied_for_every_write_tool(self) -> None:
        path = f"/srv/exports/report_{MRN_LABEL}{MRN_VALUE}.csv"
        for tool in ("Write", "Edit", "NotebookEdit"):
            self.assertEqual(decision(run_hook(WRITE_HOOK, write_payload(tool, path))), "deny", tool)

    def test_reason_names_the_path_source_and_no_value(self) -> None:
        path = f"/srv/exports/{MRN_LABEL}{MRN_VALUE}.csv"
        out = run_hook(WRITE_HOOK, write_payload("Write", path))
        reason = out["hookSpecificOutput"]["permissionDecisionReason"]
        self.assertIn("file path", reason)
        self.assertNotIn(MRN_VALUE, reason)

    def test_clean_path_and_content_pass(self) -> None:
        self.assertIsNone(run_hook(WRITE_HOOK, write_payload("Write", "/srv/exports/monthly_report.csv")))

    def test_more_separators_between_label_and_digits(self) -> None:
        for sep in ("+", ",", "~", "(", "[", "|", ";"):
            path = f"/p/{MRN_LABEL}{sep}{MRN_VALUE}.txt"
            self.assertEqual(decision(run_hook(WRITE_HOOK, write_payload("Write", path))), "deny", sep)

    def test_notebook_edit_with_file_path_key_is_scanned(self) -> None:
        payload = {"tool_name": "NotebookEdit",
                   "tool_input": {"file_path": f"/x/{MRN_LABEL}{MRN_VALUE}.ipynb", "new_source": "x = 1"}}
        self.assertEqual(decision(run_hook(WRITE_HOOK, payload)), "deny")

    def test_path_only_payload_is_scanned(self) -> None:
        payload = {"tool_name": "Write", "tool_input": {"file_path": f"/x/{MRN_LABEL}{MRN_VALUE}.csv"}}
        self.assertEqual(decision(run_hook(WRITE_HOOK, payload)), "deny")

    def test_missing_path_leaves_content_scan_alone(self) -> None:
        payload = {"tool_name": "Write", "tool_input": {"content": "header only"}}
        self.assertIsNone(run_hook(WRITE_HOOK, payload))


class BashScriptLookup(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.hook = load_bash_hook()

    def paths(self, command: str) -> list[str]:
        return self.hook["script_paths"](command, "/w")

    def test_plain_assignment_resolves(self) -> None:
        self.assertEqual(self.paths("S=run.py; python3 $S"), ["/w/run.py"])
        self.assertEqual(self.paths("S=run.py\npython3 ${S}"), ["/w/run.py"])

    def test_every_assigned_value_is_read(self) -> None:
        self.assertEqual(self.paths("S=a.py; S=b.py; python3 $S"), ["/w/a.py", "/w/b.py"])

    def test_decoy_assignment_in_a_subshell_or_condition_does_not_hide_the_real_one(self) -> None:
        self.assertEqual(self.paths("F=a.py; (F=clean.py); python3 $F"), ["/w/a.py", "/w/clean.py"])
        self.assertEqual(self.paths("F=a.py; false && F=c.py; python3 $F"), ["/w/a.py", "/w/c.py"])

    def test_assignment_after_use_is_read_too(self) -> None:
        # The shell would use an empty value, but over reading is the safe direction for a scanner.
        self.assertEqual(self.paths("python3 $S; S=a.py"), ["/w/a.py"])

    def test_values_per_word_are_capped(self) -> None:
        command = "; ".join(f"S=f{n}.py" for n in range(9)) + "; python3 $S"
        self.assertLessEqual(len(self.paths(command)), self.hook["MAX_VARIABLE_VALUES"])

    def test_redirect_word_resolves_too(self) -> None:
        self.assertEqual(self.paths("D=in.dat; cat < $D"), ["/w/in.dat"])

    def test_empty_value_is_not_used(self) -> None:
        self.assertEqual(self.paths("S=; python3 $S"), [])

    def test_value_with_substitution_is_not_used(self) -> None:
        self.assertEqual(self.paths("S=$HOME_UNSET/x.py; python3 $S"), [])
        self.assertEqual(self.paths("S=$(pick); python3 $S"), [])

    def test_unknown_variable_names_no_file(self) -> None:
        self.assertEqual(self.paths("python3 $NOPE_UNSET"), [])

    def test_leading_comment_line_does_not_hide_script(self) -> None:
        self.assertEqual(self.paths("# note\npython3 run.py"), ["/w/run.py"])

    def test_comment_with_apostrophe_does_not_hide_script(self) -> None:
        self.assertEqual(self.paths("# don't forget\npython3 run.py"), ["/w/run.py"])

    def test_assignment_with_a_trailing_comment_still_counts(self) -> None:
        self.assertEqual(self.paths("S=run.py # c\npython3 $S"), ["/w/run.py"])
        self.assertEqual(self.paths("S=run.py # it's\npython3 $S"), ["/w/run.py"])

    def test_assignment_on_a_line_with_an_unbalanced_quote_still_counts(self) -> None:
        self.assertEqual(self.paths("echo it's; S=run.py; python3 $S"), ["/w/run.py"])

    def test_decoy_assignment_in_a_heredoc_pipe_or_quotes_does_not_hide_the_real_one(self) -> None:
        for command in ("S=bad.py\ncat <<EOF\nS=ok.py\nEOF\npython3 $S",
                        "S=bad.py; S=ok.py | cat; python3 $S",
                        "S=bad.py; S=ok.py & python3 $S",
                        'S=bad.py; "S=ok.py"; python3 $S'):
            self.assertIn("/w/bad.py", self.paths(command), command)

    def test_apostrophe_in_trailing_comment_keeps_a_quoted_script_path(self) -> None:
        self.assertEqual(self.paths("python3 'my script.py' # don't\necho done"), ["/w/my script.py"])

    def test_inline_comment_after_script(self) -> None:
        self.assertEqual(self.paths("python3 run.py # then stop"), ["/w/run.py"])

    def test_plain_command_unchanged(self) -> None:
        self.assertEqual(self.paths("python3 run.py"), ["/w/run.py"])


class BashHookEndToEnd(unittest.TestCase):
    def script_dir(self) -> str:
        holder = tempfile.TemporaryDirectory(prefix="tg14_")
        self.addCleanup(holder.cleanup)
        folder = holder.name
        with open(os.path.join(folder, "load.py"), "w", encoding="utf-8") as handle:
            handle.write(f"ROW = '{MRN_LABEL}: {MRN_VALUE}'\n")
        return folder

    def run_command(self, command: str) -> str | None:
        payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": self.script_dir()}
        return decision(run_hook(BASH_HOOK, payload))

    def test_script_through_variable_is_denied(self) -> None:
        self.assertEqual(self.run_command("S=load.py; python3 $S"), "deny")

    def test_script_after_comment_line_is_denied(self) -> None:
        self.assertEqual(self.run_command("# load the row\npython3 load.py"), "deny")


if __name__ == "__main__":
    unittest.main()
