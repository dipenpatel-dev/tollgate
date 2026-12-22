"""Tests for hooks/approvals_check.py and the owner approval rule in the gate hook.

Scope: the record check against a temp store owned by the test user, and the gate hook's new behavior for
arch and dev: forged Status lines, edits after approval, name variants, unreadable Skill payloads, every case
that used to allow now blocking, and the wiring from skill to stage. Fake ticket T-001, no real data.
Ticket: TG-3

ChangeLog:
  - TG-3: First version.
"""
from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import unittest
from typing import List
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO = pathlib.Path(TESTS_DIR).parents[1]
sys.path.insert(0, TESTS_DIR)
sys.path.insert(0, str(REPO / "hooks"))

import approvals_check  # noqa: E402
import test_gate_hook as hook_tests  # noqa: E402
from test_gate_hook import KEY, PREFIX, UID, payload, skill_payload  # noqa: E402

SPEC_TEXT = hook_tests.spec_doc()


class StoreCase(hook_tests.GateHookBase):
    """Gate base class plus direct access to the store pieces."""

    def spec_path(self) -> str:
        return os.path.join(self.ticket_dir, "{0}-spec.md".format(KEY))

    def check(self, stage: str = "spec", path: str = "") -> approvals_check.ApprovalResult:
        return approvals_check.check_approval(
            KEY, stage, path or os.path.join(self.ticket_dir, "{0}-{1}.md".format(KEY, stage)),
            base=self.store.base, trusted_uid=UID, chain_start=self.store.root)

    def good_arch(self) -> None:
        self.put("spec", SPEC_TEXT)
        self.put("state", hook_tests.state("SPEC_APPROVED"))


class ChainTests(StoreCase):
    def test_closed_chain_is_safe(self) -> None:
        self.assertEqual(approvals_check.chain_is_safe(self.store.approvals, UID, self.store.root), (True, ""))

    def test_group_writable_folder_is_unsafe(self) -> None:
        os.chmod(self.store.approvals, 0o775)
        safe, why = approvals_check.chain_is_safe(self.store.approvals, UID, self.store.root)
        self.assertFalse(safe)
        self.assertIn("written by others", why)

    def test_missing_folder_is_unsafe(self) -> None:
        self.assertFalse(approvals_check.chain_is_safe(os.path.join(self.store.base, "nope"), UID, self.store.root)[0])

    def test_link_in_the_chain_resolves_and_is_checked_at_the_target(self) -> None:
        elsewhere = os.path.join(self.store.root, "elsewhere")
        os.mkdir(elsewhere, 0o777)
        os.chmod(elsewhere, 0o777)
        link = os.path.join(self.store.root, "link")
        os.symlink(elsewhere, link)
        self.assertFalse(approvals_check.chain_is_safe(link, UID, self.store.root)[0])

    def test_path_outside_the_start_is_unsafe(self) -> None:
        self.assertFalse(approvals_check.chain_is_safe("/", UID, self.store.root)[0])


class HashTests(StoreCase):
    def test_plain_file_hashes(self) -> None:
        self.put("spec", SPEC_TEXT)
        self.assertEqual(len(approvals_check.sha256_of_file(self.spec_path()) or ""), 64)

    def test_missing_link_oversized_and_pipe_return_none(self) -> None:
        self.assertIsNone(approvals_check.sha256_of_file(self.spec_path()))
        real = self.put("design", SPEC_TEXT)
        os.symlink(real, self.spec_path())
        self.assertIsNone(approvals_check.sha256_of_file(self.spec_path()))
        os.unlink(self.spec_path())
        self.put("spec", "x" * 20)
        self.assertIsNone(approvals_check.sha256_of_file(self.spec_path(), max_bytes=10))
        os.unlink(self.spec_path())
        os.mkfifo(self.spec_path())
        self.assertIsNone(approvals_check.sha256_of_file(self.spec_path()))


class ConfigTests(StoreCase):
    def test_pinned_folder_is_returned(self) -> None:
        root, why = approvals_check.tickets_root_from_config(self.store.base, UID, self.store.root)
        self.assertEqual(root, os.path.join(self.vault, "02-tickets"))
        self.assertEqual(why, "")

    def test_bad_configs_are_refused_with_the_owner_approval_words(self) -> None:
        path = os.path.join(self.store.base, "config")
        cases = {
            "group writable": ("tickets_root=%s\n" % self.vault, 0o664),
            "two lines": ("tickets_root=%s\ntickets_root=/x\n" % self.vault, 0o644),
            "relative": ("tickets_root=tickets\n", 0o644),
            "empty": ("", 0o644),
        }
        for label, (text, mode) in cases.items():
            self.store.write_config(self.vault)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            os.chmod(path, mode)
            root, why = approvals_check.tickets_root_from_config(self.store.base, UID, self.store.root)
            self.assertIsNone(root, label)
            self.assertIn("owner approval", why, label)

    def test_missing_config_and_link_path_are_refused(self) -> None:
        os.unlink(os.path.join(self.store.base, "config"))
        self.assertIsNone(approvals_check.tickets_root_from_config(self.store.base, UID, self.store.root)[0])
        link = os.path.join(self.store.root, "vault-link")
        os.symlink(self.vault, link)
        with open(os.path.join(self.store.base, "config"), "w", encoding="utf-8") as handle:
            handle.write("tickets_root=%s\n" % link)
        self.assertIsNone(approvals_check.tickets_root_from_config(self.store.base, UID, self.store.root)[0])


class RecordTests(StoreCase):
    def setUp(self) -> None:
        super().setUp()
        self.put("spec", SPEC_TEXT)
        self.record = self.store.grant(KEY, "spec", self.spec_path())

    def rewrite(self, **changes: object) -> None:
        with open(self.record, encoding="utf-8") as handle:
            data = json.load(handle)
        data.update(changes)
        with open(self.record, "w", encoding="utf-8") as handle:
            json.dump(data, handle)

    def test_good_record_passes(self) -> None:
        self.assertTrue(self.check().ok)

    def test_file_changed_after_approval_blocks_ac_03(self) -> None:
        self.put("spec", SPEC_TEXT + "one more byte\n")
        result = self.check()
        self.assertFalse(result.ok)
        self.assertIn("changed after the owner approval", result.reason)

    def test_missing_record_blocks(self) -> None:
        os.unlink(self.record)
        self.assertIn("no owner approval", self.check().reason)

    def test_record_for_another_stage_blocks(self) -> None:
        design = self.put("design", SPEC_TEXT)
        os.rename(self.record, self.store.record_path(KEY, "design"))
        result = self.check("design", design)
        self.assertFalse(result.ok)
        self.assertIn("different ticket or stage", result.reason)

    def test_record_for_another_ticket_blocks(self) -> None:
        self.rewrite(ticket="T-002")
        self.assertIn("different ticket or stage", self.check().reason)

    def test_bad_records_block(self) -> None:
        for label, change in {
            "extra key": {"extra": 1}, "version true": {"v": True}, "version 2": {"v": 2}, "number hash": {"sha256": 5},
        }.items():
            self.store.grant(KEY, "spec", self.spec_path())
            self.rewrite(**change)
            result = self.check()
            self.assertFalse(result.ok, label)
            self.assertIn("owner approval", result.reason, label)

    def test_not_json_and_oversized_records_block(self) -> None:
        pathlib.Path(self.record).write_text("not json")
        self.assertIn("owner approval", self.check().reason)
        pathlib.Path(self.record).write_text(" " * (approvals_check.MAX_RECORD_BYTES + 1))
        self.assertIn("owner approval", self.check().reason)

    def test_record_owned_by_someone_else_or_writable_blocks(self) -> None:
        result = approvals_check.check_approval(KEY, "spec", self.spec_path(), base=self.store.base,
                                                trusted_uid=UID + 1, chain_start=self.store.root)
        self.assertFalse(result.ok)
        os.chmod(self.record, 0o666)
        self.assertFalse(self.check().ok)

    def test_record_that_is_a_link_blocks(self) -> None:
        real = self.record + ".real"
        os.rename(self.record, real)
        os.symlink(real, self.record)
        self.assertFalse(self.check().ok)

    def test_writable_store_folder_blocks_ac_04(self) -> None:
        os.chmod(self.store.base, 0o777)
        result = self.check()
        self.assertFalse(result.ok)
        self.assertIn("owner approval", result.reason)

    def test_missing_store_blocks(self) -> None:
        result = approvals_check.check_approval(KEY, "spec", self.spec_path(),
                                                base=os.path.join(self.store.root, "nope"), trusted_uid=UID)
        self.assertEqual(result.reason, approvals_check.NOT_SET_UP)

    def test_missing_artifact_blocks(self) -> None:
        os.unlink(self.spec_path())
        self.assertIn("missing, is not a plain file", self.check().reason)

    def test_reasons_never_hold_a_hash_or_file_text(self) -> None:
        self.put("spec", SPEC_TEXT + "changed\n")
        reason = self.check().reason
        self.assertNotIn(hook_tests.SECRET_MARKER, reason)
        self.assertNotRegex(reason, r"[0-9a-f]{64}")

    def test_record_owner_rule_is_checked_on_its_own(self) -> None:
        self.assertIsNotNone(approvals_check.read_record(self.record, UID)[0])
        record, why = approvals_check.read_record(self.record, UID + 1)
        self.assertIsNone(record)
        self.assertIn("owner approval", why)

    def test_constants_match_the_grant_program(self) -> None:
        sys.path.insert(0, str(REPO / "scripts" / "approvals"))
        import tollgate_approve
        self.assertEqual(approvals_check.RECORD_KEYS, tollgate_approve.RECORD_KEYS)
        self.assertEqual(approvals_check.STAGES, tollgate_approve.STAGES)
        self.assertEqual(approvals_check.STORE_BASES, tollgate_approve.STORE_BASES)
        self.assertEqual(approvals_check.RECORD_VERSION, tollgate_approve.RECORD_VERSION)


class GateRuleTests(StoreCase):
    def test_ac_02_forged_status_lines_do_not_start_arch(self) -> None:
        self.good_arch()
        reason = self.blocked(self.run_hook(payload("arch")))["reason"]
        self.assertIn("no owner approval for the spec", reason)

    def test_ac_02_forged_status_lines_do_not_start_dev(self) -> None:
        self.put("design", hook_tests.design_doc())
        self.put("state", hook_tests.state("DESIGN_APPROVED"))
        self.assertIn("no owner approval for the design", self.blocked(self.run_hook(payload("dev")))["reason"])

    def test_ac_03_edit_after_approval_blocks_again(self) -> None:
        self.good_arch()
        self.grant("spec")
        self.allowed(self.run_hook(payload("arch")))
        self.put("spec", SPEC_TEXT + "late edit\n")
        self.assertIn("changed after the owner approval", self.blocked(self.run_hook(payload("arch")))["reason"])

    def test_ac_04_missing_store_blocks_with_a_plain_message(self) -> None:
        self.good_arch()
        lines: List[str] = []
        with mock.patch.dict(os.environ, {**os.environ, **self.env}):
            code = hook_tests.HOOK_MODULE.main(payload("arch"), dict(os.environ), None, lines.append, None,
                                               lambda: (None, approvals_check.NOT_SET_UP))
        self.assertEqual(code, 0)
        reason = json.loads(lines[0])["reason"]
        self.assertIn("no owner approval", reason)
        self.assertNotIn("for example", reason, "the id hint is for the no ticket cases only")

    def test_ac_05_no_ticket_id_blocks_with_an_example(self) -> None:
        reason = self.blocked(self.run_hook(payload("arch", args="please")))["reason"]
        self.assertIn("owner approval", reason)
        self.assertIn("for example /tg-arch TG-3", reason)

    def test_ac_05_pinned_config_missing_or_unsafe_blocks(self) -> None:
        self.good_arch()
        self.grant("spec")
        os.chmod(os.path.join(self.store.base, "config"), 0o666)
        self.assertIn("owner approval", self.blocked(self.run_hook(payload("arch")))["reason"])

    def test_ac_05_ticket_folder_outside_the_pinned_folder_blocks(self) -> None:
        outside = os.path.join(self.store.root, "outside", "T-009")
        os.makedirs(outside)
        os.symlink(outside, os.path.join(self.vault, "02-tickets", "T-009"))
        self.assertIn("owner approval", self.blocked(self.run_hook(payload("arch", args="T-009")))["reason"])

    def test_ac_05_name_variants_are_gated(self) -> None:
        self.good_arch()
        for name in ("TG-ARCH", " tg-arch", "x:tg-arch", "/tg-arch", "plugin:TG-Arch "):
            self.blocked(self.run_hook(payload("arch", name=name)))
        for name in ("TG-DEV", "y:tg-dev"):
            self.blocked(self.run_hook(payload("dev", name=name)))

    def test_ac_05_unreadable_skill_payloads_block(self) -> None:
        for body in (
            {"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": "arch"},
            {"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"args": KEY}},
            {"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": 5}},
            {"hook_event_name": "PreToolUse", "tool_name": "Skill", "tool_input": {"skill": "  "}},
        ):
            result = self.run_hook(json.dumps(body))
            out = json.loads(result.stdout)["hookSpecificOutput"]
            self.assertEqual(out["permissionDecision"], "deny", body)
            self.assertIn("owner approval", out["permissionDecisionReason"])

    def test_ac_07_valid_override_does_not_open_arch_dev_but_qa_still_honors_it(self) -> None:
        self.put("state", hook_tests.state("ROUTED"))
        for skill in ("arch", "dev", "qa"):
            self.put("gate-override", "Override: {0} {1} hotfix\n".format(skill, hook_tests.TODAY.isoformat()))
            result = self.run_hook(payload(skill))
            if skill == "qa":
                self.allowed(result)
            else:
                self.assertIn("owner approval", self.blocked(result)["reason"])

    def test_ac_07_override_does_not_rescue_a_stale_approval(self) -> None:
        self.good_arch()
        self.grant("spec")
        self.put("spec", SPEC_TEXT + "edited\n")
        self.put("gate-override", "Override: arch {0} hotfix\n".format(hook_tests.TODAY.isoformat()))
        reason = self.blocked(self.run_hook(payload("arch")))["reason"]
        self.assertIn("changed after the owner approval", reason)
        self.assertNotIn("Override:", reason)

    def test_two_named_tickets_block_for_arch_and_dev(self) -> None:
        self.good_arch()
        self.grant("spec")
        os.makedirs(os.path.join(self.vault, "02-tickets", "T-002"))
        reason = self.blocked(self.run_hook(payload("arch", args="T-001 T-002")))["reason"]
        self.assertIn("more than one ticket", reason)
        self.allowed(self.run_hook(payload("arch", args="T-001 T-001")))
        for args in ("T-001 T-999", "T-999 T-001", "UTF-8 T-001"):
            self.assertIn("more than one ticket id", self.blocked(self.run_hook(payload("arch", args=args)))["reason"])

    def test_skill_tool_name_casing_and_embedded_arguments(self) -> None:
        self.good_arch()
        for tool in ("skill", "SKILL", " Skill "):
            self.denied_skill(skill_payload("tg-arch", tool=tool))
        embedded = json.loads(skill_payload("tg-arch T-001", args=""))
        out = json.loads(self.run_hook(json.dumps(embedded)).stdout)["hookSpecificOutput"]
        self.assertIn("no owner approval for the spec of T-001", out["permissionDecisionReason"])

    def denied_skill(self, body: str) -> None:
        out = json.loads(self.run_hook(body).stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")

    def test_real_script_blocks_typed_arch_and_skill_tool_dev(self) -> None:
        """Runs the real script as a subprocess, so main(), stdin and the default store lookup are covered."""
        env = {**os.environ, **self.env}
        for stdin in (payload("arch"), skill_payload("tg-dev")):
            result = subprocess.run([hook_tests.HOOK], input=stdin, capture_output=True, text=True,
                                    env=env, timeout=hook_tests.TIMEOUT_SECONDS)
            self.assertEqual(result.returncode, 0)
            self.assertIn("owner approval", result.stdout)

    def test_default_pinned_root_reports_a_missing_store(self) -> None:
        missing = os.path.join(self.store.root, "nowhere")
        with mock.patch.object(approvals_check, "store_base", lambda *a: missing):
            root, why = hook_tests.HOOK_MODULE.default_pinned_root()
        self.assertIsNone(root)
        self.assertIn("setup_approvals.sh", why)
        with mock.patch.object(approvals_check, "store_base", lambda *a: ""):
            self.assertIn("not supported", hook_tests.HOOK_MODULE.default_pinned_root()[1])

    def test_a_loader_that_exits_cannot_end_the_hook_without_a_block(self) -> None:
        """Both a polite sys.exit and a hard os._exit in the loader leave the block already printed."""
        for index, code in enumerate(("import sys\nsys.exit(0)\n", "import os\nos._exit(0)\n")):
            home = os.path.join(self.store.root, "fake-home-{0}".format(index))
            os.makedirs(os.path.join(home, "scripts", "core"))
            pathlib.Path(home, "scripts", "core", "__init__.py").write_text("")
            pathlib.Path(home, "scripts", "core", "paths.py").write_text(code)
            env = {k: v for k, v in os.environ.items() if k != "TOLLGATE_GATE_LOG"}
            env["TOLLGATE_HOME"] = home
            for stdin in (payload("arch"), skill_payload("tg-dev")):
                result = subprocess.run([hook_tests.HOOK], input=stdin, capture_output=True, text=True,
                                        env=env, timeout=hook_tests.TIMEOUT_SECONDS)
                self.assertEqual(result.returncode, 0, code)
                self.assertIn("owner approval", result.stdout, code)

    def test_fail_closed_message_names_owner_approval(self) -> None:
        self.good_arch()
        result = self.run_with_broken_rules(payload("arch"))
        self.assertIn("owner approval", self.blocked(result)["reason"])

    def test_printed_path_is_quoted_for_the_shell(self) -> None:
        text = hook_tests.HOOK_MODULE.approval_steps("arch", KEY, "/tmp/a b/it's")
        self.assertIn("'/tmp/a b/it'\"'\"'s/T-001-spec.md'", text)

    def test_block_message_has_the_installed_command_and_no_hash(self) -> None:
        self.good_arch()
        self.grant("spec")
        self.put("spec", SPEC_TEXT + "x\n")
        reason = self.blocked(self.run_hook(payload("arch")))["reason"]
        base = approvals_check.store_base()
        self.assertIn("sudo /usr/bin/python3 -I {0}/tollgate_approve.py {1} spec".format(base, KEY), reason)
        self.assertIn(approvals_check.hash_command() + " ", reason)
        self.assertNotRegex(reason, r"[0-9a-f]{32}")
        self.assertNotIn("Override:", reason)

    def test_block_messages_hold_no_file_text(self) -> None:
        self.put("spec", "# spec\n{0}\n".format(hook_tests.SECRET_MARKER))
        self.put("state", hook_tests.state("SPEC_APPROVED"))
        self.grant("spec")
        self.put("spec", "# spec\n{0} changed\n".format(hook_tests.SECRET_MARKER))
        result = self.run_hook(payload("arch"))
        self.blocked(result)
        self.assertNotIn(hook_tests.SECRET_MARKER, result.stdout)
        self.assertNotIn(hook_tests.SECRET_MARKER, self.log_text())

    def test_skill_tool_gets_the_same_block(self) -> None:
        self.good_arch()
        out = json.loads(self.run_hook(skill_payload("{0}-arch".format(PREFIX))).stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("owner approval", out["permissionDecisionReason"])


class WiringTests(StoreCase):
    """So a stub cannot pass: the real check runs, with the right stage and file for each skill."""

    def test_default_approval_check_is_the_real_function_with_the_right_stage_and_file(self) -> None:
        seen = []
        real = approvals_check.check_approval

        def capture(ticket, stage, path, *args, **kwargs):
            seen.append((ticket, stage, path))
            return real(ticket, stage, path, base=self.store.base, trusted_uid=UID, chain_start=self.store.root)

        self.good_arch()
        self.put("design", hook_tests.design_doc())
        with mock.patch.object(approvals_check, "check_approval", capture):
            for skill in ("arch", "dev"):
                lines: List[str] = []
                with mock.patch.dict(os.environ, {**os.environ, **self.env}):
                    hook_tests.HOOK_MODULE.main(payload(skill), dict(os.environ), None, lines.append, None,
                                                self.store.pinned_root())
        self.assertEqual([s[:2] for s in seen], [(KEY, "spec"), (KEY, "design")])
        self.assertTrue(seen[0][2].endswith("-spec.md"))
        self.assertTrue(seen[1][2].endswith("-design.md"))

    def test_stage_for_skill_is_fixed(self) -> None:
        self.assertEqual(hook_tests.HOOK_MODULE.STAGE_FOR_SKILL, {"arch": "spec", "dev": "design"})
        self.assertEqual(hook_tests.HOOK_MODULE.SIGNED_SKILLS, ("arch", "dev"))

    def test_default_main_parameters_use_the_real_functions(self) -> None:
        self.assertIs(hook_tests.HOOK_MODULE.approvals_check, approvals_check)
        self.assertIs(hook_tests.HOOK_MODULE.gate_rules, hook_tests.gate_rules)
        self.assertEqual(approvals_check.store_base("darwin"), "/Library/Tollgate")
        self.assertEqual(approvals_check.store_base("linux"), "/var/lib/tollgate")
        self.assertEqual(approvals_check.store_base("win32"), "")

    def test_own_modules_are_imported_before_the_scripts_folder_is_on_the_path(self) -> None:
        text = pathlib.Path(hook_tests.HOOK).read_text(encoding="utf-8")
        self.assertLess(text.index("import approvals_check"), text.index("def shared_paths"))
        self.assertLess(text.index("import gate_rules"), text.index("def shared_paths"))

    def test_block_log_lines_exist_for_signed_decisions(self) -> None:
        self.good_arch()
        self.blocked(self.run_hook(payload("arch")))
        self.grant("spec")
        self.allowed(self.run_hook(payload("arch")))
        text = self.log_text()
        self.assertIn("block_signed arch T-001", text)
        self.assertIn("allow_signed arch T-001", text)


if __name__ == "__main__":
    unittest.main()
