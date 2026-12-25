"""
module_name: test_cutting_version.py
description: TG-7 AC-06 and AC-07. The index records a cutting version; a change or a missing version rebuilds in full once.
author: Dipen Patel (dipenpatel-dev)
date:
version: 1.0.0
change_log:
  1.0.0: TG-7. Initial version. Synthetic corpus, hash embedder, throwaway home. No real index or vault.
"""
import contextlib
import hashlib
import io
import json
import pathlib
import unittest
from unittest import mock

import support
from support import in_env, script_env, throwaway_home

import config  # noqa: E402

# SHA-256 of the chunks that build_index.chunk_file makes from CUTTING_SAMPLES, per cutting version.
# A failure here means the cutting changed: bump config.CUTTING_VERSION and add its digest.
PINNED_DIGESTS = {1: "8dced6c77cc13b333866ace8b6608f062dd551d825c68264d61fe9e40bfbcaac"}
SMALL_MAX = 300
LONG_LINE = "The ferry timetable lists each crossing, the pier it leaves from and the wait between boats. "
CUTTING_SAMPLES = {
    ".md": "# Harbor\n\n" + LONG_LINE * 30 + "\n\n## Piers\n\n" + LONG_LINE * 3 + "\n### Desk\n\nshort\n",
    ".py": '"""Synthetic module for the cutting test."""\nimport os\n\n\ndef first(a):\n    """' + LONG_LINE
           + '"""\n    return a\n\n\nclass Second:\n    """' + LONG_LINE + '"""\n    value = 1\n',
    ".sql": "-- crossings by pier\nSELECT pier, count(*) FROM crossings GROUP BY pier ORDER BY pier DESC;\n\n"
            "CREATE TABLE crossings (pier TEXT, leaves TEXT, arrives TEXT, boat TEXT, note TEXT);\n",
    ".ipynb": json.dumps({"cells": [
        {"cell_type": "markdown", "source": ["# Timetable\n", LONG_LINE]},
        {"cell_type": "code", "source": "rows = [r for r in range(10)]  # " + LONG_LINE},
    ]}),
    ".txt": "\n\n".join([LONG_LINE * 4] * 12),
}


def cutting_digest() -> str:
    import build_index
    chunks = {ext: build_index.chunk_file(text, f"sample{ext}", ext) for ext, text in sorted(CUTTING_SAMPLES.items())}
    return hashlib.sha256(json.dumps(chunks, sort_keys=True).encode("utf-8")).hexdigest()


class TestCuttingPin(unittest.TestCase):
    def test_cutting_digest_matches_version(self):
        self.assertEqual(cutting_digest(), PINNED_DIGESTS.get(config.CUTTING_VERSION),
                         "cutting changed: bump CUTTING_VERSION and add its digest")


class IndexCase(unittest.TestCase):
    """A throwaway home with the synthetic vault and one long note, built in-process with the hash embedder."""

    def setUp(self):
        self._home = throwaway_home()
        self.home, env = self._home.__enter__()
        self.addCleanup(self._home.__exit__, None, None, None)
        self.home = pathlib.Path(self.home)
        support.make_vault(self.home / "vault")
        support.write(self.home / "vault" / "notes" / "long.md", "# Long\n\n" + LONG_LINE * 30 + "\n")
        self.env = script_env(env)
        self.ctx = in_env(self.env)
        self.ctx.__enter__()
        self.addCleanup(self.ctx.__exit__, None, None, None)
        import build_index
        import embedder as embedder_mod
        self.build_index, self.embedder_mod = build_index, embedder_mod
        self.emb = embedder_mod.HashEmbedder()

    def build(self, full: bool = False) -> tuple[dict, str]:
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            summary = self.build_index.build(full=full, emb=self.emb)
        return summary, err.getvalue()

    def recorded(self):
        return self.embedder_mod.read_cutting_version(config.index_root())

    def marker(self) -> dict:
        return json.loads((config.index_root() / self.embedder_mod.EMBEDDER_FILE).read_text(encoding="utf-8"))

    def add_reference(self, target: pathlib.Path, tags: list[str]) -> None:
        import reference_add
        reference_add.add(target, tags, emb=self.emb)

    def collection(self, name: str):
        client = config.chroma_client(config.collection_dir(name))
        return client.get_or_create_collection(name=name, metadata={"hnsw:space": "cosine"})


@unittest.skipUnless(support.HAVE_STORE, support.NOTE)
class TestRecut(IndexCase):
    def write_reference(self) -> pathlib.Path:
        return support.write(self.home / "vault" / "references" / "book" / "harbor.md",
                             "# Harbor book\n\n" + LONG_LINE * 30 + "\n")

    def test_version_change_recuts_everything(self):
        ref = self.write_reference()
        self.build()
        self.add_reference(ref, ["a", "b"])
        with mock.patch.object(config, "CUTTING_VERSION", 2), mock.patch.object(config, "MAX_CHUNK_CHARS", SMALL_MAX):
            summary, err = self.build()
            self.assertEqual(self.recorded(), 2)
        self.assertIn("recorded 1, now 2", err)
        self.assertEqual(summary["recut_files"], 1)
        self.assertEqual(summary["recut_errors"], 0)
        for name in ("vault", "tickets", "references"):
            got = self.collection(name).get(include=["documents", "metadatas"])
            self.assertTrue(got["ids"], name)
            for doc in got["documents"]:
                self.assertLessEqual(len(doc), SMALL_MAX, name)
        refs = self.collection("references").get(where={"origin": "add"}, include=["metadatas"])
        self.assertTrue(refs["ids"])
        self.assertEqual({m["tags"] for m in refs["metadatas"]}, {"|a|b|"})

    def test_unchanged_rerun_recuts_nothing(self):
        self.build()
        summary, err = self.build()
        self.assertEqual(summary["files_indexed"], 0)
        self.assertIsNone(summary["full_rebuild_reason"])
        self.assertEqual(summary["recut_files"], 0)
        self.assertNotIn("rebuilding in full", err)

    def test_outside_reference_is_counted_and_command_printed(self):
        outside = support.write(self.home / "extbooks" / "tides.md", "# Tides\n\n" + LONG_LINE * 5 + "\n")
        self.build()
        self.add_reference(outside.parent, ["x"])
        with mock.patch.object(config, "CUTTING_VERSION", 2):
            summary, err = self.build()
        self.assertEqual(summary["recut_outside"], 1)
        self.assertIn("tg-search add <folder> --tag x", err)
        kept = self.collection("references").get(where={"origin": "add"}, include=["metadatas"])
        self.assertTrue(kept["ids"], "outside reference keeps its old chunks")


@unittest.skipUnless(support.HAVE_STORE, support.NOTE)
class TestMarkerVersion(IndexCase):
    def test_fresh_index_prints_no_rebuild_line(self):
        summary, err = self.build()
        self.assertNotIn("rebuilding in full", err)
        self.assertIsNone(summary["full_rebuild_reason"])
        self.assertEqual(self.recorded(), config.CUTTING_VERSION)

    def test_old_marker_without_version_rebuilds_once(self):
        self.build()
        (config.index_root() / self.embedder_mod.EMBEDDER_FILE).write_text(json.dumps({"name": self.emb.name}))
        summary, err = self.build()
        self.assertIn("recorded none", err)
        self.assertGreater(summary["files_indexed"], 0)
        self.assertEqual(self.recorded(), config.CUTTING_VERSION)
        again, err = self.build()
        self.assertEqual(again["files_indexed"], 0)
        self.assertNotIn("rebuilding in full", err)

    def test_interrupted_run_leaves_version_unrecorded(self):
        self.build()
        real = self.build_index.embed_records
        calls = []

        def flaky(*args, **kwargs):
            calls.append(1)
            if len(calls) == 2:
                raise RuntimeError("stopped mid build")
            return real(*args, **kwargs)

        with mock.patch.object(config, "CUTTING_VERSION", 2):
            with mock.patch.object(self.build_index, "embed_records", flaky), self.assertRaises(RuntimeError):
                self.build()
            self.assertGreaterEqual(len(calls), 2, "the fixture must embed at least two collections")
            self.assertEqual(self.recorded(), 1)
            summary, err = self.build()
            self.assertIn("recorded 1, now 2", err)
            self.assertGreater(summary["files_indexed"], 0)
            self.assertEqual(self.recorded(), 2)

    def test_marker_rewrite_keeps_version(self):
        self.build()
        self.embedder_mod.write_marker(config.index_root(), self.emb)
        self.assertEqual(self.marker(), {"name": self.emb.name, "cutting_version": config.CUTTING_VERSION})

    def test_unreadable_marker_reads_as_no_version(self):
        root = config.index_root()
        root.mkdir(parents=True, exist_ok=True)
        for text in ("not json", "[1, 2]", json.dumps({"name": "hash", "cutting_version": "1"}),
                     json.dumps({"name": "hash", "cutting_version": True})):
            (root / self.embedder_mod.EMBEDDER_FILE).write_text(text)
            self.assertIsNone(self.recorded(), text)

    def test_automatic_rebuild_still_refuses_mixed_embedder(self):
        self.build()
        (config.index_root() / self.embedder_mod.EMBEDDER_FILE).write_text(json.dumps({"name": "local:other"}))
        with self.assertRaises(ValueError) as caught:
            self.build()
        self.assertIn("--full", str(caught.exception))

    def test_explicit_full_switches_embedder_on_stale_index(self):
        self.build()
        (config.index_root() / self.embedder_mod.EMBEDDER_FILE).write_text(json.dumps({"name": "local:other"}))
        summary, err = self.build(full=True)
        self.assertIn("recorded none", err)
        self.assertEqual(self.marker(), {"name": self.emb.name, "cutting_version": config.CUTTING_VERSION})
        self.assertGreater(summary["files_indexed"], 0)


if __name__ == "__main__":
    unittest.main()
