#!/usr/bin/env python3
"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: unit tests for installer/migrate_state.py: every migration step, the never-overwrite rule, link
       memory folders, a custom index folder, the MEMORY.md merge, verify failure, rerun and the seeded layout.
Ticket: TG-5
ChangeLog:
  - TG-5: created.
"""

from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(REPO, "installer"))
import migrate_state  # noqa: E402

SCRATCH = "/private/tmp/claude-501/s/883736444562/scratchpad"
MODEL = "sentence-transformers/fake-embed"
RERANK = "other-org/fake-rerank"
MODEL_FOLDER = "models--sentence-transformers--fake-embed"
RERANK_FOLDER = "models--other-org--fake-rerank"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class Layout:
    """A fake home with the old layout seeded, plus empty state, vault and new code folders."""

    def __init__(self) -> None:
        os.makedirs(SCRATCH, exist_ok=True)
        self.root = Path(tempfile.mkdtemp(dir=SCRATCH)).resolve()
        self.home = self.root / "home"
        self.state = self.root / "state"
        self.vault = self.root / "vault"
        self.dotfiles = self.root / "new-code"
        self.old_code = self.root / "old-code"
        for folder in (self.home, self.vault, self.dotfiles):
            folder.mkdir()
        self.claude = self.home / ".claude"
        self.shared = self.home / ".tollgate"
        self.vault_memory = self.claude / "projects" / migrate_state.slug(str(self.vault)) / "memory"
        self.code_slug_memory = self.claude / "projects" / migrate_state.slug(str(self.old_code)) / "memory"

    def seed(self) -> None:
        for name in ("a.md", "b.md", "c.md"):
            write(self.old_code / "memory" / name, "code " + name)
        write(self.vault_memory / "v1.md", "vault one")
        write(self.vault_memory / "v2.md", "vault two")
        write(self.vault_memory / "MEMORY.md", "- [v1](v1.md)\n- [v2](v2.md)\n")
        write(self.claude / "tollgate" / "manifest.json", '{"cron": ["nightly-index"]}')
        write(self.claude / "tollgate" / "connectors.yaml", "x: 1\n")
        write(self.claude / "tollgate" / "paths.yaml",
              "index: %s/index\ncache: %s/cache\nstate: %s/state/slack\n" % (self.shared, self.shared, self.shared))
        write(self.claude / "tollgate-config",
              'TOLLGATE_KNOWLEDGE="%s"\nTOLLGATE_HOME="%s"\nTOLLGATE_PATHS="%s/tollgate/paths.yaml"\n'
              'TOLLGATE_CONNECTORS="%s/tollgate/connectors.yaml"\n'
              % (self.vault, self.old_code, self.claude, self.claude))
        write(self.shared / "state" / "slack" / "cursor.json", "{}")
        write(self.shared / "state" / "venv" / "bin" / "python3", "venv")
        write(self.shared / "index" / "x", "idx")
        write(self.shared / "cache" / "y", "cache")
        write(self.shared / "logs" / "z.log", "log")
        for folder in (MODEL_FOLDER, RERANK_FOLDER):
            write(self.home / ".cache" / "huggingface" / "hub" / folder / "snapshots" / "1" / "w.bin", folder)

    def old_files(self) -> dict[Path, str]:
        return {p: digest(p) for p in self.root.rglob("*") if p.is_file() and self.state not in p.parents
                and self.dotfiles not in p.parents}

    def run(self, legacy: str | None = None) -> tuple[int, dict]:
        return migrate_state.migrate(self.state, self.home, self.vault, self.dotfiles, [MODEL, RERANK], legacy)

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)


class MigrateTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.layout = Layout()
        self.addCleanup(self.layout.cleanup)

    def seeded_run(self) -> dict:
        self.layout.seed()
        code, report = self.layout.run()
        self.assertEqual(code, 0, report)
        return report


class TestSlug(unittest.TestCase):
    def test_every_non_alphanumeric_becomes_dash(self) -> None:
        self.assertEqual(migrate_state.slug("/Users/a.b/x_y"), "-Users-a-b-x-y")


class TestSteps(MigrateTestCase):
    def test_config_folder_and_config_file_copied(self) -> None:
        self.seeded_run()
        config = self.layout.state / "config"
        self.assertTrue((config / "manifest.json").is_file())
        self.assertTrue((config / "connectors.yaml").is_file())
        self.assertTrue((config / "tollgate-config").is_file())

    def test_config_values_rewritten_only_when_old(self) -> None:
        self.seeded_run()
        text = (self.layout.state / "config" / "tollgate-config").read_text()
        self.assertIn('TOLLGATE_HOME="%s"' % self.layout.dotfiles, text)
        self.assertIn('TOLLGATE_PATHS="%s/config/paths.yaml"' % self.layout.state, text)
        self.assertIn('TOLLGATE_CONNECTORS="%s/config/connectors.yaml"' % self.layout.state, text)
        self.assertIn('TOLLGATE_KNOWLEDGE="%s"' % self.layout.vault, text)

    def test_config_value_elsewhere_is_kept(self) -> None:
        self.layout.seed()
        elsewhere = self.layout.root / "other"
        write(self.layout.claude / "tollgate-config",
              'TOLLGATE_HOME="%s"\nTOLLGATE_PATHS="%s/p.yaml"\n' % (elsewhere, elsewhere))
        self.layout.run(str(self.layout.old_code))
        text = (self.layout.state / "config" / "tollgate-config").read_text()
        self.assertIn('TOLLGATE_HOME="%s"' % elsewhere, text)
        self.assertIn('TOLLGATE_PATHS="%s/p.yaml"' % elsewhere, text)

    def test_paths_yaml_values_move_under_state(self) -> None:
        self.seeded_run()
        text = (self.layout.state / "config" / "paths.yaml").read_text()
        self.assertIn("index: %s/index" % self.layout.state, text)
        self.assertIn("state: %s/slack" % self.layout.state, text)
        self.assertNotIn(".tollgate", text)

    def test_custom_index_in_paths_yaml_is_kept(self) -> None:
        self.layout.seed()
        write(self.layout.claude / "tollgate" / "paths.yaml",
              "index: /Volumes/big/my-index\ncache: %s/cache\n" % self.layout.shared)
        self.layout.run()
        text = (self.layout.state / "config" / "paths.yaml").read_text()
        self.assertIn("index: /Volumes/big/my-index", text)
        self.assertIn("cache: %s/cache" % self.layout.state, text)

    def test_old_state_copied_except_venv(self) -> None:
        self.seeded_run()
        state = self.layout.state
        self.assertTrue((state / "slack" / "cursor.json").is_file())
        self.assertFalse((state / "venv").exists())
        self.assertTrue((state / "index" / "x").is_file())
        self.assertTrue((state / "cache" / "y").is_file())
        self.assertTrue((state / "logs" / "z.log").is_file())

    def test_memory_from_code_and_vault_slug(self) -> None:
        self.seeded_run()
        memory = self.layout.state / "memory"
        for name in ("a.md", "b.md", "c.md", "v1.md", "v2.md", "MEMORY.md"):
            self.assertTrue((memory / name).is_file(), name)

    def test_code_slug_memory_folder_is_a_source(self) -> None:
        self.layout.seed()
        write(self.layout.code_slug_memory / "s.md", "slug memory")
        self.layout.run()
        self.assertTrue((self.layout.state / "memory" / "s.md").is_file())

    def test_link_memory_folder_is_skipped(self) -> None:
        self.layout.seed()
        shutil.rmtree(self.layout.vault_memory)
        elsewhere = self.layout.root / "linked-target"
        write(elsewhere / "only-in-link.md", "x")
        self.layout.vault_memory.symlink_to(elsewhere)
        code, _ = self.layout.run()
        self.assertEqual(code, 0)
        self.assertFalse((self.layout.state / "memory" / "only-in-link.md").exists())

    def test_models_copied_with_default_org(self) -> None:
        self.seeded_run()
        models = self.layout.state / "cache" / "models"
        self.assertTrue((models / MODEL_FOLDER / "snapshots" / "1" / "w.bin").is_file())
        self.assertTrue((models / RERANK_FOLDER / "snapshots" / "1" / "w.bin").is_file())

    def test_model_name_without_slash_gets_default_org(self) -> None:
        self.assertEqual(migrate_state._model_folder("fake-embed"), MODEL_FOLDER)

    def test_marker_written_on_success(self) -> None:
        self.seeded_run()
        self.assertEqual((self.layout.state / "config" / "layout-version").read_text(), "2")


class TestLegacyCode(MigrateTestCase):
    def test_from_old_config(self) -> None:
        self.layout.seed()
        found = migrate_state.find_legacy_code(self.layout.home, None)
        self.assertEqual(found, str(self.layout.old_code))

    def test_from_settings_when_config_has_none(self) -> None:
        write(self.layout.claude / "settings.json", json.dumps({"env": {"TOLLGATE_HOME": "/old/code"}}))
        self.assertEqual(migrate_state.find_legacy_code(self.layout.home, None), "/old/code")

    def test_skipped_when_unknown(self) -> None:
        self.assertIsNone(migrate_state.find_legacy_code(self.layout.home, None))
        code, report = self.layout.run()
        self.assertEqual(code, 0)
        self.assertFalse(report["legacy_code_found"])


class TestNeverOverwrite(MigrateTestCase):
    def test_identical_file_is_skipped(self) -> None:
        self.layout.seed()
        write(self.layout.state / "memory" / "a.md", "code a.md")
        _, report = self.layout.run()
        self.assertEqual(report["conflicts"], [])
        self.assertEqual((self.layout.state / "memory" / "a.md").read_text(), "code a.md")

    def test_different_file_gets_from_legacy_copy(self) -> None:
        self.layout.seed()
        write(self.layout.state / "memory" / "a.md", "NEW")
        _, report = self.layout.run()
        self.assertEqual((self.layout.state / "memory" / "a.md").read_text(), "NEW")
        self.assertEqual((self.layout.state / "memory" / "a.from-legacy.md").read_text(), "code a.md")
        self.assertEqual(report["conflicts"], ["memory/a.from-legacy.md"])

    def test_same_name_in_both_memory_pools_keeps_both(self) -> None:
        self.layout.seed()
        write(self.layout.vault_memory / "a.md", "vault a")
        _, report = self.layout.run()
        memory = self.layout.state / "memory"
        self.assertEqual((memory / "a.md").read_text(), "code a.md")
        self.assertEqual((memory / "a.from-legacy.md").read_text(), "vault a")
        self.assertEqual(report["conflicts"], ["memory/a.from-legacy.md"])

    def test_existing_config_file_is_not_replaced(self) -> None:
        self.layout.seed()
        write(self.layout.state / "config" / "tollgate-config", "TOLLGATE_INITIALS=\"XX\"\n")
        self.layout.run()
        self.assertEqual((self.layout.state / "config" / "tollgate-config").read_text(),
                         "TOLLGATE_INITIALS=\"XX\"\n")


class TestMemoryIndexMerge(MigrateTestCase):
    def test_missing_lines_appended_in_order(self) -> None:
        self.layout.seed()
        write(self.layout.old_code / "memory" / "MEMORY.md", "- [a](a.md)\n- [v1](v1.md)\n")
        code, report = self.layout.run()
        self.assertEqual(code, 0, report)
        self.assertEqual(report["failed"], [])
        self.assertTrue((self.layout.state / "config" / "layout-version").is_file())
        lines = (self.layout.state / "memory" / "MEMORY.md").read_text().splitlines()
        self.assertEqual(lines, ["- [a](a.md)", "- [v1](v1.md)", "- [v2](v2.md)"])

    def test_target_without_final_newline(self) -> None:
        self.layout.seed()
        write(self.layout.state / "memory" / "MEMORY.md", "- [t](t.md)")
        self.layout.run()
        lines = (self.layout.state / "memory" / "MEMORY.md").read_text().splitlines()
        self.assertEqual(lines, ["- [t](t.md)", "- [v1](v1.md)", "- [v2](v2.md)"])

    def test_no_conflict_copy_for_the_index(self) -> None:
        self.layout.seed()
        write(self.layout.state / "memory" / "MEMORY.md", "- [t](t.md)\n")
        _, report = self.layout.run()
        self.assertEqual(report["conflicts"], [])
        self.assertFalse((self.layout.state / "memory" / "MEMORY.from-legacy.md").exists())


class TestMergeMemory(MigrateTestCase):
    def test_extra_folder_joins_memory_without_overwrite(self) -> None:
        self.seeded_run()
        extra = self.layout.root / "late-vault-memory"
        write(extra / "late.md", "late note")
        write(extra / "a.md", "different text")
        write(extra / "MEMORY.md", "- [late](late.md)\n")
        code, report = migrate_state.merge_memory(self.layout.state, extra)
        self.assertEqual(code, 0, report)
        memory = self.layout.state / "memory"
        self.assertEqual((memory / "late.md").read_text(), "late note")
        self.assertEqual((memory / "a.md").read_text(), "code a.md")
        self.assertEqual((memory / "a.from-legacy.md").read_text(), "different text")
        self.assertIn("- [late](late.md)", (memory / "MEMORY.md").read_text().splitlines())

    def test_unreadable_index_fails_without_traceback(self) -> None:
        self.layout.seed()
        (self.layout.vault_memory / "MEMORY.md").write_bytes(b"\xff\xfe bad")
        write(self.layout.state / "memory" / "MEMORY.md", "- [t](t.md)\n")
        code, report = self.layout.run()
        self.assertEqual(code, 1)
        self.assertTrue(report["failed"])
        self.assertFalse((self.layout.state / "config" / "layout-version").exists())


class TestExtraMemory(MigrateTestCase):
    def run_with(self, *extra: Path) -> tuple[int, dict]:
        return migrate_state.migrate(self.layout.state, self.layout.home, self.layout.vault, self.layout.dotfiles,
                                     [MODEL, RERANK], None, list(extra))

    def test_real_folder_is_copied_and_index_merged(self) -> None:
        self.layout.seed()
        extra = self.layout.root / "started-from" / "memory"
        write(extra / "e1.md", "extra one")
        write(extra / "a.md", "different text")
        write(extra / "MEMORY.md", "- [e1](e1.md)\n")
        code, report = self.run_with(extra)
        self.assertEqual(code, 0, report)
        memory = self.layout.state / "memory"
        self.assertEqual((memory / "e1.md").read_text(), "extra one")
        self.assertEqual((memory / "a.md").read_text(), "code a.md")
        self.assertEqual((memory / "a.from-legacy.md").read_text(), "different text")
        self.assertIn("- [e1](e1.md)", (memory / "MEMORY.md").read_text().splitlines())
        self.assertEqual(report["extra_memory_sources"], 1)

    def test_link_is_skipped(self) -> None:
        self.layout.seed()
        real = self.layout.root / "elsewhere"
        write(real / "x.md", "x")
        link = self.layout.root / "linked-memory"
        link.symlink_to(real, target_is_directory=True)
        code, report = self.run_with(link)
        self.assertEqual(code, 0, report)
        self.assertFalse((self.layout.state / "memory" / "x.md").exists())
        self.assertEqual(report["extra_memory_sources"], 0)

    def test_cli_flag_is_repeatable(self) -> None:
        self.layout.seed()
        one, two = self.layout.root / "one", self.layout.root / "two"
        write(one / "o.md", "o")
        write(two / "t.md", "t")
        argv = ["migrate", "--state-root", str(self.layout.state), "--home", str(self.layout.home),
                "--vault", str(self.layout.vault), "--dotfiles", str(self.layout.dotfiles),
                "--model", MODEL, "--rerank", RERANK, "--extra-memory", str(one), "--extra-memory", str(two)]
        with redirect_stdout(io.StringIO()):
            self.assertEqual(migrate_state.main(argv), 0)
        self.assertTrue((self.layout.state / "memory" / "o.md").is_file())
        self.assertTrue((self.layout.state / "memory" / "t.md").is_file())

    def test_stranded_memory_in_legacy_backup_is_recovered(self) -> None:
        """Old plain install at the fixed path, swapped into backups before migration (F-01)."""
        import code_home
        base = self.layout.root / "Developer" / "u"
        dotfiles = base / "tollgate-dotfiles"
        write(dotfiles / "memory" / "note.md", "my note")
        write(dotfiles / "memory" / "MEMORY.md", "- [note](note.md)\n")
        write(self.layout.home / ".claude" / "tollgate-config", 'TOLLGATE_HOME="%s"\n' % dotfiles)
        src = self.layout.root / "download"
        write(src / "install.sh", "x")
        write(src / "installer" / "code_home.py", "x")
        write(src / "memory" / "keep-out.md", "dropped by stage")
        backups = base / "tollgate-state" / "backups"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(code_home.main(["stage", "--src", str(src), "--dest", str(dotfiles)]), 0)
            self.assertEqual(code_home.main(["swap", "--dest", str(dotfiles), "--backups", str(backups)]), 0)
        state = base / "tollgate-state"
        before, _ = migrate_state.migrate(state, self.layout.home, self.layout.vault, dotfiles, [MODEL, RERANK], None)
        self.assertEqual(before, 0)
        self.assertFalse((state / "memory" / "note.md").exists())
        (state / "config" / "layout-version").unlink()
        extras = sorted(backups.glob("legacy-code-*/memory"))
        self.assertEqual(len(extras), 1)
        code, report = migrate_state.migrate(state, self.layout.home, self.layout.vault, dotfiles,
                                             [MODEL, RERANK], None, extras)
        self.assertEqual(code, 0, report)
        self.assertEqual((state / "memory" / "note.md").read_text(), "my note")
        self.assertTrue((state / "config" / "layout-version").is_file())
        self.assertEqual((extras[0] / "note.md").read_text(), "my note")

    def test_unreadable_extra_file_leaves_no_marker(self) -> None:
        self.layout.seed()
        extra = self.layout.root / "started-from" / "memory"
        write(extra / "locked.md", "secret")
        os.chmod(extra / "locked.md", 0)
        self.addCleanup(os.chmod, extra / "locked.md", 0o600)
        code, report = self.run_with(extra)
        self.assertEqual(code, 1)
        self.assertTrue(report["failed"])
        self.assertFalse((self.layout.state / "config" / "layout-version").exists())

    def test_caller_list_is_not_changed(self) -> None:
        self.layout.seed()
        extra = [self.layout.root / "m1"]
        write(extra[0] / "m.md", "m")
        self.run_with(*extra)
        self.assertEqual(extra, [self.layout.root / "m1"])


class TestVerifyAndRerun(MigrateTestCase):
    def test_failed_copy_returns_one_without_marker(self) -> None:
        self.layout.seed()
        real = migrate_state.shutil.copy2

        def flaky(src: str, dst: str, **kwargs: object) -> str:
            if Path(src).name == "b.md":
                raise OSError("disk full")
            return real(src, dst, **kwargs)

        with mock.patch.object(migrate_state.shutil, "copy2", flaky):
            code, report = self.layout.run()
        self.assertEqual(code, 1)
        self.assertIn("b.md", report["failed"])
        self.assertFalse((self.layout.state / "config" / "layout-version").exists())

    def test_verify_catches_a_missing_copy(self) -> None:
        report = migrate_state.Report()
        src = self.layout.root / "src.md"
        write(src, "x")
        report.pairs.append((src, self.layout.state / "gone.md"))
        self.assertEqual(migrate_state.verify(report), ["src.md"])

    def test_rerun_is_a_no_op(self) -> None:
        self.layout.seed()
        self.layout.run()
        before = {p: digest(p) for p in self.layout.state.rglob("*") if p.is_file()}
        code, report = self.layout.run()
        after = {p: digest(p) for p in self.layout.state.rglob("*") if p.is_file()}
        self.assertEqual(code, 0)
        self.assertEqual(before, after)
        self.assertEqual(report["copied"], 0)
        self.assertEqual(report["conflicts"], [])

    def test_empty_home_succeeds_with_marker(self) -> None:
        code, _ = self.layout.run()
        self.assertEqual(code, 0)
        self.assertTrue((self.layout.state / "config" / "layout-version").is_file())


class TestSeededLayout(MigrateTestCase):
    def test_every_seeded_file_has_a_copy_and_old_bytes_are_unchanged(self) -> None:
        self.layout.seed()
        before = self.layout.old_files()
        code, report = self.layout.run()
        self.assertEqual(code, 0, report)
        self.assertEqual(before, self.layout.old_files())
        state = self.layout.state
        expected = ["memory/a.md", "memory/b.md", "memory/c.md", "memory/v1.md", "memory/v2.md",
                    "memory/MEMORY.md", "config/manifest.json", "config/tollgate-config",
                    "slack/cursor.json", "index/x", "cache/models/%s/snapshots/1/w.bin" % MODEL_FOLDER,
                    "cache/models/%s/snapshots/1/w.bin" % RERANK_FOLDER]
        for relative in expected:
            self.assertTrue((state / relative).is_file(), relative)
        self.assertEqual(report["failed"], [])

    def test_main_prints_json_report_with_names_only(self) -> None:
        self.layout.seed()
        argv = ["migrate", "--state-root", str(self.layout.state), "--home", str(self.layout.home),
                "--vault", str(self.layout.vault), "--dotfiles", str(self.layout.dotfiles),
                "--model", MODEL, "--rerank", RERANK]
        out = io.StringIO()
        with redirect_stdout(out):
            code = migrate_state.main(argv)
        self.assertEqual(code, 0)
        report = json.loads(out.getvalue())
        self.assertTrue(report["ok"])
        self.assertNotIn("code a.md", out.getvalue())


if __name__ == "__main__":
    unittest.main()
