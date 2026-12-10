#!/usr/bin/env python3
"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: unit tests for the owned-entries manifest (installer/manifest.py) and the manifest rules in
       installer/merge_settings.py: stale entries removed, user entries kept, uninstall, backup pruning
Ticket: TG-6
ChangeLog:
  - TG-6: trust mark, stage-hashes, before entries, links never moved, older installer fixture.
  - TG-6: command_hashes record (get-hashes, set-hashes, pruning on sync, cleared on uninstall).
  - Created.
"""

from __future__ import annotations

import contextlib
import glob
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "installer"))
import manifest  # noqa: E402
import merge_settings  # noqa: E402


def hook(path: str) -> dict:
    return {"type": "command", "command": 'python3 "%s"' % path}


def template(*scripts: str, allow=()) -> dict:
    return {"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [hook("/repo/hooks/" + s) for s in scripts]}]},
            "permissions": {"allow": list(allow)}}


USER = {"hooks": {"PreToolUse": [{"hooks": [hook("/home/me/mine.py")]}]},
        "permissions": {"allow": ["Bash(echo mine)"]}}


def commands(settings: dict) -> list:
    return [h["command"] for g in settings["hooks"].get("PreToolUse", []) for h in g["hooks"]]


class ManifestRules(unittest.TestCase):
    def two_runs(self, first: dict, second: dict):
        run1, owned1 = merge_settings.merge_full(USER, first, {})
        run2, owned2 = merge_settings.merge_full(run1, second, {}, owned1)
        return run1, run2, owned2

    def test_hook_removed_upstream_is_removed_and_user_hook_kept(self) -> None:
        run1, run2, _ = self.two_runs(template("a.py", "b.py"), template("a.py"))
        self.assertTrue(any("b.py" in c for c in commands(run1)))
        self.assertFalse(any("b.py" in c for c in commands(run2)))
        self.assertTrue(any("a.py" in c for c in commands(run2)))
        self.assertTrue(any("mine.py" in c for c in commands(run2)))

    def test_hook_renamed_upstream_is_old_removed_new_added(self) -> None:
        _, run2, owned = self.two_runs(template("old.py"), template("tg-new.py"))
        text = " ".join(commands(run2))
        self.assertNotIn("old.py", text)
        self.assertIn("tg-new.py", text)
        self.assertEqual(owned["hooks"], ["cmd:tg-new.py"])

    def test_permission_removed_upstream_is_removed_and_user_rule_kept(self) -> None:
        run1, run2, owned = self.two_runs(template("a.py", allow=["Read(/x)", "Read(/y)"]),
                                          template("a.py", allow=["Read(/x)"]))
        self.assertIn("Read(/y)", run1["permissions"]["allow"])
        self.assertNotIn("Read(/y)", run2["permissions"]["allow"])
        self.assertIn("Read(/x)", run2["permissions"]["allow"])
        self.assertIn("Bash(echo mine)", run2["permissions"]["allow"])
        self.assertEqual(owned["permissions"]["allow"], ["Read(/x)"])

    def test_rule_the_user_already_had_is_never_removed(self) -> None:
        user = {"permissions": {"allow": ["Read(/y)"]}}
        run1, owned1 = merge_settings.merge_full(user, template("a.py", allow=["Read(/y)", "Read(/x)"]), {})
        self.assertEqual(owned1["permissions"]["allow"], ["Read(/x)"])
        run2, _ = merge_settings.merge_full(run1, template("a.py"), {}, owned1)
        self.assertIn("Read(/y)", run2["permissions"]["allow"])
        self.assertNotIn("Read(/x)", run2["permissions"]["allow"])

    def test_second_merge_with_same_template_changes_nothing(self) -> None:
        run1, run2, _ = self.two_runs(template("a.py", allow=["Read(/x)"]), template("a.py", allow=["Read(/x)"]))
        self.assertEqual(run1, run2)

    def test_strip_owned_keeps_user_entries(self) -> None:
        run1, owned = merge_settings.merge_full(USER, template("a.py", allow=["Read(/x)"]), {"TOLLGATE_HOME": "/r"})
        out = merge_settings.strip_owned(run1, owned)
        self.assertEqual(commands(out), ['python3 "/home/me/mine.py"'])
        self.assertEqual(out["permissions"]["allow"], ["Bash(echo mine)"])
        self.assertNotIn("env", out)


class SettingsBackups(unittest.TestCase):
    def test_settings_backups_are_pruned_to_three(self) -> None:
        with tempfile.TemporaryDirectory() as d:
            target = os.path.join(d, "settings.json")
            with open(target, "w") as fh:
                fh.write("{}")
            for n in range(1, 7):
                with open("%s.bak.2020010100000%d" % (target, n), "w") as fh:
                    fh.write("{}")
            merge_settings.make_backup(target)
            left = sorted(os.path.basename(p) for p in glob.glob(target + ".bak.*"))
            self.assertEqual(len(left), 3)
            self.assertNotIn("settings.json.bak.20200101000001", left)


class ManifestFile(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cmds = os.path.join(self.tmp.name, "commands")
        os.makedirs(self.cmds)
        self.manifest = os.path.join(self.tmp.name, "tollgate", "manifest.json")
        self.backup = os.path.join(self.tmp.name, "tollgate", "removed", "removed.1")

    def touch(self, name: str) -> None:
        with open(os.path.join(self.cmds, name), "w") as fh:
            fh.write(name)

    def sync(self, *names: str) -> None:
        manifest.sync_commands(self.manifest, self.cmds, self.backup, list(names), "0.2.0")

    def test_rename_is_remove_old_plus_add_new(self) -> None:
        self.touch("start.md")
        self.touch("mine.md")
        self.sync("start.md")
        self.touch("tg-start.md")
        self.sync("tg-start.md")
        self.assertFalse(os.path.exists(os.path.join(self.cmds, "start.md")))
        self.assertTrue(os.path.exists(os.path.join(self.backup, "start.md")))
        self.assertTrue(os.path.exists(os.path.join(self.cmds, "tg-start.md")))
        self.assertTrue(os.path.exists(os.path.join(self.cmds, "mine.md")), "a file not in the manifest is never touched")
        self.assertEqual(manifest.load(self.manifest)["commands"], ["tg-start.md"])

    def test_names_with_a_folder_part_are_never_removed(self) -> None:
        outside = os.path.join(self.tmp.name, "keep.md")
        with open(outside, "w") as fh:
            fh.write("x")
        manifest.save(self.manifest, {"commands": ["../keep.md", "/etc/hosts", ".hidden.md"]})
        self.sync("a.md")
        self.assertTrue(os.path.exists(outside))

    def test_save_writes_only_on_change(self) -> None:
        self.assertTrue(manifest.save(self.manifest, {"a": 1}))
        self.assertFalse(manifest.save(self.manifest, {"a": 1}))

    def test_removed_backup_folders_are_pruned_to_three(self) -> None:
        parent = os.path.join(self.tmp.name, "tollgate", "removed")
        for n in range(1, 6):
            os.makedirs(os.path.join(parent, "removed.%d" % n))
        self.touch("old.md")
        manifest.save(self.manifest, {"commands": ["old.md"]})
        manifest.sync_commands(self.manifest, self.cmds, os.path.join(parent, "removed.9"), [], "0.2.0")
        self.assertEqual(len(os.listdir(parent)), 3)


SHA_A = "a" * 64
SHA_B = "0123456789abcdef" * 4
SHA_C = "b" * 64
MARK = manifest.COMMANDS_MARKER
OLD_FIXTURE = os.path.join(HERE, "fixtures", "manifest_0622110.py")


def load_old_manifest():
    """The installer's manifest.py as of commit 0622110, loaded from the frozen fixture."""
    spec = importlib.util.spec_from_file_location("manifest_0622110", OLD_FIXTURE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CommandHashes(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.cmds = os.path.join(self.tmp.name, "commands")
        os.makedirs(self.cmds)
        self.manifest = os.path.join(self.tmp.name, "config", "manifest.json")
        self.backup = os.path.join(self.tmp.name, "removed", "removed.1")

    def get(self) -> str:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(manifest.get_hashes(self.manifest), 0)
        return out.getvalue()

    def test_set_then_get_prints_name_tab_sha(self) -> None:
        self.assertEqual(manifest.set_hashes(self.manifest, ["tg-a.md=" + SHA_A, "tg-b.md=" + SHA_B]), 0)
        self.assertEqual(self.get(), "tg-a.md\t%s\ntg-b.md\t%s\n" % (SHA_A, SHA_B))

    def test_set_merges_by_name_and_keeps_other_keys(self) -> None:
        manifest.save(self.manifest, {"commands": ["tg-a.md", MARK], "command_hashes": {"tg-a.md": SHA_A}})
        manifest.set_hashes(self.manifest, ["tg-b.md=" + SHA_B])
        data = manifest.load(self.manifest)
        self.assertEqual(data["command_hashes"], {"tg-a.md": SHA_A, "tg-b.md": SHA_B})
        self.assertEqual(data["commands"], [MARK, "tg-a.md"])

    def test_one_bad_pair_writes_nothing(self) -> None:
        manifest.save(self.manifest, {"command_hashes": {"tg-a.md": SHA_A}})
        before = open(self.manifest).read()
        for bad in ["tg-b.md=" + SHA_A.upper(), "tg-b.md=abc", "../x.md=" + SHA_A, "no-equals", "x.txt=" + SHA_A]:
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = manifest.set_hashes(self.manifest, ["tg-c.md=" + SHA_B, bad])
            self.assertEqual(rc, 2, bad)
            self.assertIn("bad fingerprint pair", err.getvalue())
            self.assertEqual(open(self.manifest).read(), before, bad)

    def test_get_skips_bad_entries_and_bad_records(self) -> None:
        manifest.save(self.manifest, {"commands": [MARK],
                                      "command_hashes": {"tg-a.md": SHA_A, "../x.md": SHA_A, "tg-b.md": "zz"}})
        self.assertEqual(self.get(), "tg-a.md\t%s\n" % SHA_A)
        manifest.save(self.manifest, {"commands": [MARK], "command_hashes": ["not", "a", "dict"]})
        self.assertEqual(self.get(), "")
        with open(self.manifest, "w") as fh:
            fh.write("not json")
        self.assertEqual(self.get(), "")
        os.remove(self.manifest)
        self.assertEqual(self.get(), "")

    def test_sync_drops_hash_of_a_name_dropped_upstream(self) -> None:
        with open(os.path.join(self.cmds, "tg-old.md"), "w") as fh:
            fh.write("x")
        manifest.save(self.manifest, {"commands": ["tg-a.md", "tg-old.md"],
                                      "command_hashes": {"tg-a.md": SHA_A, "tg-old.md": SHA_B}})
        with contextlib.redirect_stdout(io.StringIO()):
            manifest.sync_commands(self.manifest, self.cmds, self.backup, ["tg-a.md"], "1.0.0")
        self.assertEqual(manifest.load(self.manifest)["command_hashes"], {"tg-a.md": SHA_A})

    def test_uninstall_clears_hashes(self) -> None:
        manifest.save(self.manifest, {"commands": ["tg-a.md"], "command_hashes": {"tg-a.md": SHA_A}})
        with contextlib.redirect_stdout(io.StringIO()):
            manifest.uninstall_commands(self.manifest, self.cmds, self.backup)
        self.assertEqual(manifest.load(self.manifest)["command_hashes"], {})

    def bytes_of(self) -> bytes:
        with open(self.manifest, "rb") as fh:
            return fh.read()

    def stage(self, *pairs: str) -> int:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            return manifest.stage_hashes(self.manifest, list(pairs))

    def test_get_hashes_prints_nothing_without_the_mark(self) -> None:
        manifest.save(self.manifest, {"commands": ["tg-a.md"], "command_hashes": {"tg-a.md": SHA_A},
                                      "command_hashes_before": {"tg-a.md": SHA_B}})
        self.assertEqual(self.get(), "")
        manifest.save(self.manifest, {"commands": MARK, "command_hashes": {"tg-a.md": SHA_A}})
        self.assertEqual(self.get(), "")

    def test_get_hashes_prints_both_keys_when_marked(self) -> None:
        manifest.save(self.manifest, {"commands": [MARK], "command_hashes": {"tg-a.md": SHA_A},
                                      "command_hashes_before": {"tg-a.md": SHA_B}})
        self.assertEqual(self.get(), "tg-a.md\t%s\ntg-a.md\t%s\n" % (SHA_A, SHA_B))

    def test_old_sync_commands_drops_the_mark_and_keeps_hashes(self) -> None:
        old = load_old_manifest()
        manifest.save(self.manifest, {"commands": ["tg-a.md", MARK], "command_hashes": {"tg-a.md": SHA_A}})
        with contextlib.redirect_stdout(io.StringIO()):
            old.sync_commands(self.manifest, self.cmds, self.backup, ["tg-a.md"], "1.0.0")
        data = manifest.load(self.manifest)
        self.assertEqual(data["commands"], ["tg-a.md"])
        self.assertEqual(data["command_hashes"], {"tg-a.md": SHA_A})
        self.assertFalse(manifest.trusted(data))
        self.assertEqual(self.get(), "")

    def test_set_hashes_discards_an_untrusted_record_and_adds_the_mark(self) -> None:
        manifest.save(self.manifest, {"commands": ["tg-a.md"], "command_hashes": {"tg-a.md": SHA_A, "tg-z.md": SHA_A},
                                      "command_hashes_before": {"tg-z.md": SHA_B}})
        self.assertEqual(manifest.set_hashes(self.manifest, ["tg-a.md=" + SHA_C]), 0)
        data = manifest.load(self.manifest)
        self.assertEqual(data["command_hashes"], {"tg-a.md": SHA_C})
        self.assertEqual(data["command_hashes_before"], {})
        self.assertEqual(data["commands"], [MARK, "tg-a.md"])
        self.assertTrue(manifest.trusted(data))

    def test_stage_hashes_saves_new_and_before(self) -> None:
        manifest.save(self.manifest, {"commands": [MARK], "command_hashes": {"tg-a.md": SHA_A}})
        self.assertEqual(self.stage("tg-a.md=%s,%s" % (SHA_B, SHA_A), "tg-b.md=" + SHA_C), 0)
        data = manifest.load(self.manifest)
        self.assertEqual(data["command_hashes"], {"tg-a.md": SHA_B, "tg-b.md": SHA_C})
        self.assertEqual(data["command_hashes_before"], {"tg-a.md": SHA_A})
        self.assertEqual(self.stage("tg-a.md=" + SHA_C), 0)
        self.assertEqual(manifest.load(self.manifest)["command_hashes_before"], {})

    def test_stage_hashes_refuses_an_untrusted_record(self) -> None:
        manifest.save(self.manifest, {"commands": ["tg-a.md"], "command_hashes": {"tg-a.md": SHA_A}})
        before = self.bytes_of()
        self.assertEqual(self.stage("tg-a.md=" + SHA_B), 3)
        self.assertEqual(self.bytes_of(), before)

    def test_stage_hashes_bad_pair_writes_nothing(self) -> None:
        manifest.save(self.manifest, {"commands": [MARK], "command_hashes": {"tg-a.md": SHA_A}})
        before = self.bytes_of()
        bad_pairs = ["tg-b.md=abc", "../x.md=" + SHA_A, "no-equals", "x.txt=" + SHA_A,
                     "tg-b.md=%s,%s,%s" % (SHA_A, SHA_B, SHA_C), "tg-b.md=%s," % SHA_A, "tg-b.md="]
        for bad in bad_pairs:
            self.assertEqual(self.stage("tg-c.md=" + SHA_B, bad), 2, bad)
            self.assertEqual(self.bytes_of(), before, bad)

    def test_set_hashes_clears_before(self) -> None:
        manifest.save(self.manifest, {"commands": [MARK], "command_hashes": {"tg-a.md": SHA_B},
                                      "command_hashes_before": {"tg-a.md": SHA_A, "tg-b.md": SHA_A}})
        manifest.set_hashes(self.manifest, ["tg-a.md=" + SHA_B])
        self.assertEqual(manifest.load(self.manifest)["command_hashes_before"], {"tg-b.md": SHA_A})

    def test_set_hashes_survives_a_bad_commands_value(self) -> None:
        manifest.save(self.manifest, {"commands": ["tg-a.md", 7, None]})
        self.assertEqual(manifest.set_hashes(self.manifest, ["tg-a.md=" + SHA_A]), 0)
        self.assertEqual(manifest.load(self.manifest)["commands"], [MARK, "tg-a.md"])
        manifest.save(self.manifest, {"commands": "tg-a.md"})
        self.assertEqual(manifest.set_hashes(self.manifest, ["tg-a.md=" + SHA_A]), 0)
        self.assertEqual(manifest.load(self.manifest)["commands"], [MARK])

    def test_sync_keeps_the_mark_only_when_present(self) -> None:
        manifest.save(self.manifest, {"commands": ["tg-a.md", MARK]})
        self.sync_hashes("tg-a.md")
        self.assertEqual(manifest.load(self.manifest)["commands"], [MARK, "tg-a.md"])
        manifest.save(self.manifest, {"commands": ["tg-a.md"]})
        self.sync_hashes("tg-a.md")
        self.assertEqual(manifest.load(self.manifest)["commands"], ["tg-a.md"])

    def test_sync_drops_before_entry_of_a_dropped_name(self) -> None:
        manifest.save(self.manifest, {"commands": ["tg-a.md", "tg-old.md", MARK],
                                      "command_hashes": {"tg-a.md": SHA_A, "tg-old.md": SHA_B},
                                      "command_hashes_before": {"tg-old.md": SHA_A}})
        self.sync_hashes("tg-a.md")
        data = manifest.load(self.manifest)
        self.assertEqual(data["command_hashes"], {"tg-a.md": SHA_A})
        self.assertEqual(data["command_hashes_before"], {})

    def sync_hashes(self, *names: str) -> None:
        with contextlib.redirect_stdout(io.StringIO()):
            manifest.sync_commands(self.manifest, self.cmds, self.backup, list(names), "1.0.0")

    def test_remove_files_never_moves_a_link(self) -> None:
        target = os.path.join(self.tmp.name, "mine.md")
        with open(target, "w") as fh:
            fh.write("mine")
        link = os.path.join(self.cmds, "tg-a.md")
        dangling = os.path.join(self.cmds, "tg-b.md")
        os.symlink(target, link)
        os.symlink(os.path.join(self.tmp.name, "gone.md"), dangling)
        manifest.save(self.manifest, {"commands": ["tg-a.md", "tg-b.md", MARK]})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            manifest.sync_commands(self.manifest, self.cmds, self.backup, [], "1.0.0")
            manifest.save(self.manifest, {"commands": ["tg-a.md", "tg-b.md", MARK]})
            manifest.uninstall_commands(self.manifest, self.cmds, self.backup)
        for path in (link, dangling):
            self.assertTrue(os.path.islink(path), path)
        self.assertEqual(os.readlink(link), target)
        self.assertEqual(out.getvalue().count("Left in place"), 4)
        self.assertNotIn("Removed", out.getvalue())
        self.assertFalse(os.path.exists(self.backup))

    def test_cli_stage_hashes_exit_codes(self) -> None:
        manifest.save(self.manifest, {"commands": [MARK]})
        args = ["manifest.py", "stage-hashes", "--manifest", self.manifest]
        self.assertEqual(manifest.main(args + ["tg-a.md=" + SHA_A]), 0)
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(manifest.main(args + ["tg-a.md=bad"]), 2)

    def test_cli_set_and_get(self) -> None:
        self.assertEqual(manifest.main(["manifest.py", "set-hashes", "--manifest", self.manifest, "tg-a.md=" + SHA_A]), 0)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            manifest.main(["manifest.py", "get-hashes", "--manifest", self.manifest])
        self.assertEqual(out.getvalue(), "tg-a.md\t%s\n" % SHA_A)


if __name__ == "__main__":
    unittest.main()
