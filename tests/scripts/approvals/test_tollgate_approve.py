"""
module_name: test_tollgate_approve.py
description: Tests for the approvals grant program and the boundary check.
author: Dipen Patel (dipenpatel-dev)
date:
version: 1.0.0
ticket: TG-3
change_log:
  1.0.0: TG-3. B-01 tests: grant program and boundary check.
"""
import contextlib
import hashlib
import io
import json
import os
import pathlib
import stat
import sys
import tempfile
import unittest
from datetime import datetime
from unittest import mock

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "scripts" / "approvals"))

import check_approvals_boundary as boundary  # noqa: E402
import tollgate_approve as approve  # noqa: E402

UID = os.getuid()
NOW = datetime(2026, 12, 21, 10, 0, 0)
SPEC_TEXT = "# Spec\n\n## Goal\nBody text.\n"


class GrantCase(unittest.TestCase):
    """A temp store, tickets folder and spec file for each test."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        self.base = os.path.join(self.root, "store")
        self.approvals = os.path.join(self.base, "approvals")
        self.tickets = os.path.join(self.root, "tickets")
        self.folder = os.path.join(self.tickets, "TG", "TG-3")
        os.makedirs(self.approvals, mode=0o755)
        os.chmod(self.base, 0o755)
        os.makedirs(self.folder)
        self.spec = os.path.join(self.folder, "TG-3-spec.md")
        pathlib.Path(self.spec).write_text(SPEC_TEXT)
        self.write_config("tickets_root=%s\n" % self.tickets)

    def write_config(self, text, mode=0o644):
        path = os.path.join(self.base, "config")
        pathlib.Path(path).write_text(text)
        os.chmod(path, mode)

    def digest(self):
        return hashlib.sha256(pathlib.Path(self.spec).read_bytes()).hexdigest()

    def run_main(self, argv=("TG-3", "spec"), answer=None, **overrides):
        reply = self.digest()[:8] if answer is None else answer
        kwargs = dict(base=self.base, trusted_uid=UID, interactive=True, read_line=lambda _p: reply,
                      now=NOW, chain_start=self.root)
        kwargs.update(overrides)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = approve.main(list(argv), **kwargs)
        return code, out.getvalue(), err.getvalue()

    def record_path(self):
        return os.path.join(self.approvals, "TG-3-spec.json")


class ParseArgsTests(unittest.TestCase):
    def test_wrong_argument_count(self):
        for argv in ([], ["TG-3"], ["TG-3", "spec", "x"]):
            with self.assertRaises(approve.ApproveError):
                approve.parse_args(argv)

    def test_bad_ticket_pattern(self):
        for ticket in ("tg", "3", "TG-", "TG-3\n", "../TG-3", "TG-3 x"):
            with self.assertRaises(approve.ApproveError):
                approve.parse_args([ticket, "spec"])

    def test_bad_stage(self):
        for stage in ("build", "SPEC", "", "spec\n"):
            with self.assertRaises(approve.ApproveError):
                approve.parse_args(["TG-3", stage])

    def test_ticket_is_upper_cased(self):
        self.assertEqual(approve.parse_args(["tg-3", "design"]), ("TG-3", "design"))


class GrantTests(GrantCase):
    def test_grant_writes_record_with_exact_keys_and_mode(self):
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("Approved TG-3 spec.", out)
        record = json.loads(pathlib.Path(self.record_path()).read_text())
        self.assertEqual(tuple(sorted(record)), tuple(sorted(approve.RECORD_KEYS)))
        self.assertEqual(record["sha256"], self.digest())
        self.assertEqual(record["granted_at"], "2026-12-21T10:00:00")
        self.assertEqual(stat.S_IMODE(os.stat(self.record_path()).st_mode), 0o644)

    def test_not_root_is_refused(self):
        code, _, err = self.run_main(trusted_uid=UID + 1)
        self.assertEqual(code, 1)
        self.assertIn("run this with sudo", err)
        self.assertFalse(os.path.exists(self.record_path()))

    def test_not_interactive_is_refused(self):
        code, _, err = self.run_main(interactive=False)
        self.assertEqual(code, 1)
        self.assertIn("terminal", err)
        self.assertFalse(os.path.exists(self.record_path()))

    def test_wrong_confirmation_writes_nothing(self):
        for answer in ("", "00000000", self.digest()[:7]):
            code, _, err = self.run_main(answer=answer)
            self.assertEqual(code, 1)
            self.assertIn("not confirmed", err)
        self.assertEqual(os.listdir(self.approvals), [])

    def test_hash_prefix_is_not_printed(self):
        _, out, _ = self.run_main()
        self.assertNotIn(self.digest()[:8], out)

    def test_symlinked_spec_is_refused(self):
        real = os.path.join(self.folder, "other.md")
        os.rename(self.spec, real)
        os.symlink(real, self.spec)
        code, _, err = self.run_main(answer="00000000")
        self.assertEqual(code, 1)
        self.assertIn("plain file", err)

    def test_oversized_spec_is_refused(self):
        pathlib.Path(self.spec).write_bytes(b"x" * (approve.MAX_ARTIFACT_BYTES + 1))
        code, _, err = self.run_main(answer="00000000")
        self.assertEqual(code, 1)
        self.assertIn("too large", err)

    def test_named_pipe_is_refused_without_hanging(self):
        os.unlink(self.spec)
        os.mkfifo(self.spec)
        code, _, err = self.run_main(answer="00000000")
        self.assertEqual(code, 1)
        self.assertIn("plain file", err)

    def test_spec_that_is_not_utf8_is_hashed_and_shown_safely(self):
        pathlib.Path(self.spec).write_bytes(b"# Head\n\xff\xfe\x00 bytes\n")
        code, out, _ = self.run_main()
        self.assertEqual(code, 0)
        self.assertIn("# Head", out)
        record = json.loads(pathlib.Path(self.record_path()).read_text())
        self.assertEqual(record["sha256"], self.digest())

    def test_missing_ticket_folder(self):
        code, _, err = self.run_main(argv=("TG-99", "spec"), answer="00000000")
        self.assertEqual(code, 1)
        self.assertIn("no folder for ticket TG-99", err)

    def test_ticket_folder_that_escapes_the_root_is_refused(self):
        outside = os.path.join(self.root, "outside", "TG-7")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.tickets, "TG-7"))
        with self.assertRaises(approve.ApproveError):
            approve.find_ticket_folder("TG-7", self.tickets)

    def test_failed_write_leaves_no_temp_file_and_no_record(self):
        with mock.patch.object(approve.os, "replace", side_effect=OSError("disk")):
            code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("could not be written", err)
        self.assertEqual(os.listdir(self.approvals), [])

    def test_rerun_replaces_the_record(self):
        self.run_main()
        first = json.loads(pathlib.Path(self.record_path()).read_text())["sha256"]
        pathlib.Path(self.spec).write_text(SPEC_TEXT + "More.\n")
        self.assertEqual(self.run_main()[0], 0)
        second = json.loads(pathlib.Path(self.record_path()).read_text())["sha256"]
        self.assertNotEqual(first, second)
        self.assertEqual(os.listdir(self.approvals), ["TG-3-spec.json"])

    def test_unexpected_error_names_only_the_type(self):
        with mock.patch.object(approve, "grant", side_effect=RuntimeError("secret detail")):
            code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("RuntimeError", err)
        self.assertNotIn("secret detail", err)

    def test_non_ascii_confirmation_is_a_plain_refusal(self):
        code, _, err = self.run_main(answer="\u00e9\u00e9\u00e9\u00e9")
        self.assertEqual(code, 1)
        self.assertIn("not confirmed", err)

    def test_long_heading_is_cut(self):
        pathlib.Path(self.spec).write_text("# " + "h" * 5000 + "\n")
        _, out, _ = self.run_main()
        self.assertLess(max(len(line) for line in out.splitlines()), 400)

    def test_path_with_spaces_is_quoted_in_the_hash_command(self):
        spaced = os.path.join(self.tickets, "TG", "TG 3")
        self.assertEqual(approve.shlex.quote(spaced), "'%s'" % spaced)

    def test_non_json_record_content_leaves_no_temp_file(self):
        with self.assertRaises(approve.ApproveError):
            approve.write_record(self.approvals, {"ticket": "TG-3", "stage": "spec", "bad": object()})
        self.assertEqual(os.listdir(self.approvals), [])

    def test_control_characters_are_stripped_from_display(self):
        self.assertEqual(approve.printable("# a\x1b[2Jb\r"), "# a[2Jb")


class ConfigTests(GrantCase):
    def test_group_writable_config_is_refused(self):
        self.write_config("tickets_root=%s\n" % self.tickets, mode=0o664)
        with self.assertRaises(approve.ApproveError):
            approve.read_config(self.base, UID, self.root)

    def test_two_lines_are_refused(self):
        self.write_config("tickets_root=%s\ntickets_root=/tmp\n" % self.tickets)
        with self.assertRaises(approve.ApproveError):
            approve.read_config(self.base, UID, self.root)

    def test_pinned_folder_that_became_a_link_is_refused(self):
        link = os.path.join(self.root, "tickets-link")
        os.symlink(self.tickets, link)
        self.write_config("tickets_root=%s\n" % link)
        with self.assertRaises(approve.ApproveError):
            approve.read_config(self.base, UID, self.root)

    def test_relative_path_is_refused(self):
        self.write_config("tickets_root=tickets\n")
        with self.assertRaises(approve.ApproveError):
            approve.read_config(self.base, UID, self.root)

    def test_writable_store_folder_is_refused(self):
        os.chmod(self.base, 0o775)
        code, _, err = self.run_main()
        self.assertEqual(code, 1)
        self.assertIn("written by others", err)

    def test_config_that_is_a_link_is_refused(self):
        path = os.path.join(self.base, "config")
        os.rename(path, path + ".real")
        os.symlink(path + ".real", path)
        with self.assertRaises(approve.ApproveError):
            approve.read_config(self.base, UID, self.root)


class StepInStepTests(unittest.TestCase):
    def test_gate_constants_match_when_the_gate_helper_exists(self):
        helper = REPO / "hooks" / "approvals_check.py"
        if not helper.exists():
            self.skipTest("hooks/approvals_check.py arrives in B-02; this test then enforces the match")
        sys.path.insert(0, str(REPO / "hooks"))
        import approvals_check
        self.assertEqual(approvals_check.RECORD_KEYS, approve.RECORD_KEYS)
        self.assertEqual(approvals_check.STAGES, approve.STAGES)


@unittest.skipIf(os.geteuid() == 0, "folder permission tests need a normal user")
class BoundaryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        self.base = os.path.join(self.root, "store")
        self.approvals = os.path.join(self.base, "approvals")
        os.makedirs(self.approvals)
        self.config = os.path.join(self.base, "config")
        pathlib.Path(self.config).write_text("tickets_root=/x\n")
        os.chmod(self.config, 0o644)
        self.grant_program = os.path.join(self.base, "tollgate_approve.py")
        pathlib.Path(self.grant_program).write_text("# stub\n")
        os.chmod(self.grant_program, 0o644)
        self.close_folders()
        self.addCleanup(self.open_folders)

    def close_folders(self):
        os.chmod(self.approvals, 0o555)
        os.chmod(self.base, 0o555)

    def open_folders(self):
        os.chmod(self.base, 0o755)
        os.chmod(self.approvals, 0o755)

    def run_all(self, **kwargs):
        stub = (sys.executable, "-c", "import sys; sys.exit(1)")
        kwargs.setdefault("sudo_cmd", stub)
        return dict((n, (ok, d)) for n, ok, d in boundary.run_checks(self.base, UID, self.root, **kwargs))

    def test_closed_folders_pass_every_check(self):
        results = self.run_all()
        self.assertEqual(len(results), 7)
        self.assertTrue(all(ok for ok, _ in results.values()), results)

    def test_writable_folder_fails_chain_access_and_probes(self):
        self.open_folders()
        os.chmod(self.approvals, 0o777)
        results = self.run_all()
        failed = [n for n, (ok, _) in results.items() if not ok]
        self.assertIn("folder chain is root owned and closed", failed)
        self.assertIn("this user has no write access", failed)
        self.assertIn("cannot create a new file", failed)
        self.assertIn("cannot forge a record", failed)
        self.assertEqual(os.listdir(self.approvals), [], "probe files must be removed")

    def test_open_config_fails(self):
        os.chmod(self.config, 0o666)
        self.assertFalse(self.run_all()["config and grant program are root owned and closed"][0])

    def test_open_grant_program_fails(self):
        os.chmod(self.grant_program, 0o666)
        self.assertFalse(self.run_all()["config and grant program are root owned and closed"][0])

    def test_missing_config_fails(self):
        self.open_folders()
        os.unlink(self.config)
        self.close_folders()
        self.assertFalse(self.run_all()["config and grant program are root owned and closed"][0])

    def test_missing_store_fails_the_chain_check(self):
        result = boundary.check_chain(os.path.join(self.root, "nope", "approvals"), UID, self.root)
        self.assertFalse(result[1])

    def test_sudo_that_works_fails_the_check(self):
        working = (sys.executable, "-c", "import sys; sys.exit(0)")
        ok, detail = self.run_all(sudo_cmd=working)["agent cannot use your sudo"]
        self.assertFalse(ok)
        self.assertIn("without a password", detail)

    def test_sudo_cached_for_this_terminal_only_is_reported_and_passes(self):
        cached = (sys.executable, "-c", "import os, sys; sys.exit(1 if os.getsid(0) == os.getpid() else 0)")
        ok, detail = self.run_all(sudo_cmd=cached)["agent cannot use your sudo"]
        self.assertTrue(ok)
        self.assertIn("cached sudo password", detail)

    def test_missing_sudo_program_is_inconclusive_and_fails(self):
        ok, detail = self.run_all(sudo_cmd=("/nonexistent/sudo",))["agent cannot use your sudo"]
        self.assertFalse(ok)
        self.assertIn("inconclusive", detail)

    @unittest.skipUnless(sys.platform == "darwin", "access control entries exist on macOS only")
    def test_access_control_entry_fails_the_check(self):
        import subprocess
        self.open_folders()
        subprocess.run(["/bin/chmod", "+a", "everyone allow write", self.approvals], check=True)
        self.close_folders()
        ok, _ = self.run_all()["no access control entries on the folders"]
        self.assertFalse(ok)

    def test_check_is_not_applicable_off_macos(self):
        self.assertTrue(boundary.check_acl(self.base, self.approvals, "linux")[1])

    def test_main_refuses_arguments(self):
        lines = []
        self.assertEqual(boundary.main(["x"], out=lines.append), 2)


if __name__ == "__main__":
    unittest.main()
