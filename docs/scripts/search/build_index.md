---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "scripts/search/build_index.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [argparse, hashlib, json, logging, os, pathlib, re, sys, time, dataclasses, config, embedder, refstore, core.paths]        # modules this file imports, as written in the import statement
exports: [SIZE_CHUNKED_SOURCES, EXTENSIONS, ADD_STATE_FILE, FileRecord, add_overlap, chunk_markdown, chunk_python, chunk_sql, chunk_notebook, chunk_text, chunk_epub, chunk_file, chunk_id, source_roots, active_collections, real_inside, reference_key, find_source_files, load_state, save_state, reconcile_orphans, embed_records, read_chunks, stale_cut_reason, reference_path, recut_added_references, build, main]        # public functions and classes; constants per the doc-gen exports rule
tags: []
links: []
# classifier:        # machine-authored by post-write hooks; never fill manually
#   stakes: ""       # high | medium | low | none
#   verified_at: ""  # YYYY-MM-DD
#   staleness_score: 0.0
#   integrity_pass: true
#   voice_pass: true
---

## Purpose

This script builds and updates the search index. It walks the configured folders, cuts each file into chunks, turns the chunks into vectors, and stores them in one collection per source (vault, tickets, references, and optionally code and standards). It is the one place that defines how files are chunked and keyed, so `reference_add.py` borrows its helpers to store reference files the same way. Version 1.3.0 (TG-1) added `reference_key()` and a rule that the build leaves alone any reference file that was added by hand. Version 1.4.0 (TG-7) makes the index remember which version of the cutting rules built it: when that version changes, or is missing, the next build rebuilds everything once and cuts the hand added reference files again.

## Dependencies

**Depends on.**
- [[config]] / [config](config.md): chunk sizes, the cutting version, collection names, skip folders, the index folder and the Chroma client. Imported at {src:scripts/search/build_index.py:50}.
- [[embedder]] / [embedder](embedder.md): makes the embedder, checks or writes the marker that records which model built the index, and reads and writes the recorded cutting version. Imported at {src:scripts/search/build_index.py:51}.
- [[refstore]] / [refstore](refstore.md): `meta_to_tags`, used to turn the stored tag text of a file back into a tag list when the file cannot be re-cut {src:scripts/search/build_index.py:52} {src:scripts/search/build_index.py:521}.
- [[paths]] / [paths](../core/paths.md): `get_path` and `NotSetUp`, used to find the vault, meetings, tickets, references, repos and standards folders. Imported at {src:scripts/search/build_index.py:53}.
- [[context_generator]] / [context_generator](context_generator.md): imported only inside `_run_context_pass`, so it loads only when `--context` is given {src:scripts/search/build_index.py:447}.
- Standard library: `argparse`, `hashlib`, `json`, `logging`, `os`, `pathlib`, `re`, `sys`, `time`, `dataclasses`.
- Optional outside packages: `ebooklib` and `bs4`, imported only when an `.epub` file is read {src:scripts/search/build_index.py:203-205}.
- The index folder on disk (one Chroma store and one `build_state.json` per collection, plus the marker file `embedder.json` and the `add_state.json` of the references collection) {src:scripts/search/build_index.py:562-566} {src:scripts/search/build_index.py:513}.

**Used by.** Product code:
- [[reference_add]] / [reference_add](reference_add.md): imports the module and calls `EXTENSIONS`, `reference_key`, `real_inside`, `load_state`, `read_chunks`, `FileRecord`, `_delete_file` and `embed_records` {src:scripts/search/reference_add.py:25} {src:scripts/search/reference_add.py:36} {src:scripts/search/reference_add.py:57-70}.
- [[router]] / [router](router.md): calls `active_collections()` {src:scripts/search/router.py:36-37}.
- [[eval_retrieval]] / [eval_retrieval](eval_retrieval.md): calls `build(full=True, ...)` {src:scripts/search/eval_retrieval.py:37-38}.
- [[rebuild]] / [rebuild](rebuild.md): `rebuild.sh` runs the script {src:scripts/search/rebuild.sh:22}.
- [[run]] / [run](../core/run.md): the `index` step of `run.sh` runs the script {src:scripts/core/run.sh:47}.
- [[nightly_index]] / [nightly_index](../cron/nightly_index.md): the nightly job runs `rebuild.sh` {src:scripts/cron/nightly_index.sh:142}.

Tests: `tests/scripts/search/test_cutting_version.py` (TG-7: the pinned cutting digest, the full rebuild and the re-cut of added reference files), `test_internals.py`, `test_reference.py`, `test_review_fixes.py`, `test_ground.py`, `test_ticket_flags.py`, `test_python_choice.py`, `test_epub_optional.py`, `test_embedder_profile.py`, `test_golden.py`, `test_index_health.py`, `test_screen_tg7.py`, `tests/system/test_e2e.py`, `tests/scripts/cron/test_cron_tools.py`, `tests/scripts/sync/test_sync_tools.py`, `tests/installer/test_lifecycle.sh` (searched `tests/` for the module name, 2026-12-25).

## Behavior

**Chunking.** `chunk_file` picks a chunker by extension: `.md`, `.py`, `.sql` and `.ipynb` have their own, everything else uses paragraph chunking {src:scripts/search/build_index.py:224-225}. Every chunk is cut to `MAX_CHUNK_CHARS` and marked `truncated` when it was longer {src:scripts/search/build_index.py:83-85}.
- Markdown splits at heading levels 1 to 3 {src:scripts/search/build_index.py:112}, and drops sections shorter than `MIN_CHUNK_CHARS` {src:scripts/search/build_index.py:108-109}.
- Python splits at lines that start with `def `, `class ` or `async def ` at column 0 {src:scripts/search/build_index.py:124}. A file with none becomes one chunk named `(module)` {src:scripts/search/build_index.py:125-129}. Text before the first definition becomes `(module header)` {src:scripts/search/build_index.py:130-133}.
- SQL splits on a semicolon followed by a blank line, or a final semicolon {src:scripts/search/build_index.py:146}.
- A notebook gives one chunk per cell, and invalid JSON gives no chunks {src:scripts/search/build_index.py:163-166} {src:scripts/search/build_index.py:168-175}.
- Plain text packs paragraphs into chunks up to `MAX_CHUNK_CHARS` {src:scripts/search/build_index.py:185-189}.
- An `.epub` gives one set of chunks per chapter {src:scripts/search/build_index.py:210-219}. Missing `ebooklib` or `bs4` raises `ImportError` with an install hint {src:scripts/search/build_index.py:206-207}.
- Markdown, Python, SQL, notebook and text chunkers end with `add_overlap`, which prefixes each chunk after the first with the last `OVERLAP_CHARS` of the one before, then cuts to the size limit {src:scripts/search/build_index.py:94-96}.
- `chunk_id` is an md5 of the file key, the heading and the chunk position {src:scripts/search/build_index.py:229}.

These are the cutting rules. The chunk sizes in `config` and the chunk functions above are what `config.CUTTING_VERSION` stands for {src:scripts/search/config.py:78-82}.

**Finding folders.** `source_roots()` lists the vault, plus the meetings folder when it lies outside the vault (in the vault collection) {src:scripts/search/build_index.py:278-282}, then tickets and references {src:scripts/search/build_index.py:285-290}. A path that is not set up is skipped. Code (the repos path) and standards are listed only when the folder exists and is not empty, and code is left out when the repos folder is inside the vault {src:scripts/search/build_index.py:291-300}. `active_collections()` is the three core names plus those optional ones that are on {src:scripts/search/build_index.py:304-307}.

**Finding files.** `find_source_files` walks each root with `os.walk`, counting unreadable folders per collection {src:scripts/search/build_index.py:362} {src:scripts/search/build_index.py:357-360}. It prunes skip folders, dot folders, other collections' roots nested in the vault, and the vault's archive-style folders {src:scripts/search/build_index.py:364-367}. It keeps only files whose extension is listed for that collection {src:scripts/search/build_index.py:370}, and skips links that point outside the root {src:scripts/search/build_index.py:372-374}. The key is the path under the root, prefixed when the root has a prefix {src:scripts/search/build_index.py:375-376}.

**`reference_key(path)`** (new in 1.3.0). For a path inside the references root it returns the same key `find_source_files` would give it, trying the root as configured and resolved, and the path as given and resolved {src:scripts/search/build_index.py:324-333}. It returns `None` when the path is not inside the references root {src:scripts/search/build_index.py:334}. `reference_add.py` uses it and falls back to the folder name when it returns `None` {src:scripts/search/reference_add.py:36} {src:scripts/search/reference_add.py:47}.

**Storage.** `embed_records` handles each file in turn: it removes the file's earlier chunks of the same origin {src:scripts/search/build_index.py:412}, then stores the chunks with metadata for file, heading, collection, embedder name, truncation, origin and tags {src:scripts/search/build_index.py:417-421}. The text that is embedded is the file name, the heading and the chunk, while the stored text is the chunk alone {src:scripts/search/build_index.py:422-425}. The mtime is recorded per file {src:scripts/search/build_index.py:427}, and the state file is written once after all records {src:scripts/search/build_index.py:429}. `_delete_file` only removes chunks whose origin matches (default `build`) {src:scripts/search/build_index.py:393-397}. `reconcile_orphans` removes chunks and state for keys no longer on disk, again for build chunks only {src:scripts/search/build_index.py:400-406}.

**Cutting version** (new in 1.4.0). The index folder's marker file records the cutting version of the last complete build.
- `stale_cut_reason(root, only)` returns why the index must be rebuilt in full, or `None`. It returns `None` for a build limited with `--source` and for an index with no marker file yet, which is a fresh index {src:scripts/search/build_index.py:469-470}. It also returns `None` when the recorded version equals `config.CUTTING_VERSION` {src:scripts/search/build_index.py:471-473}. Otherwise it returns `cutting rules changed (recorded X, now Y)`, where X is `none` when no version is recorded {src:scripts/search/build_index.py:474-475}. A marker that is unreadable, not a JSON object, or holds a version that is not a whole number (a text or a true/false value) counts as no version {src:scripts/search/embedder.py:172-177}.
- `reference_path(key)` finds the file inside the references folder that has a given key, or `None` when no such file exists there {src:scripts/search/build_index.py:478-487}.
- `_added_files(col)` reads, from the references collection, every file key that has chunks with origin `add`, with the tag text taken from the first chunk of the file {src:scripts/search/build_index.py:490-498}.
- `recut_added_references(col, emb)` goes through those files {src:scripts/search/build_index.py:517}. A file that is no longer found inside the references folder (it was added from outside it) is counted and its tags noted {src:scripts/search/build_index.py:518-522}. A file that cannot be read is logged and counted as an error, and keeps its old chunks {src:scripts/search/build_index.py:523-528}. A file that now yields no chunks has its added chunks removed {src:scripts/search/build_index.py:530-532}. The others are cut again and stored with origin `add`, grouped by their tags so each file keeps its tags {src:scripts/search/build_index.py:533-536}. It writes the `add_state.json` file of the references collection, the one `reference_add.py` also uses {src:scripts/search/build_index.py:513-514} {src:scripts/search/build_index.py:536}. It returns the counts `recut_files`, `recut_errors` and `recut_outside` {src:scripts/search/build_index.py:538}.
- `_report_unrecut` prints to standard error how many added files could not be read, and how many were added from outside the references folder, with the `tg-search add <folder>` command and their tags so the owner can add them again {src:scripts/search/build_index.py:501-508}.

**`build()`** runs these steps:
1. It makes the embedder {src:scripts/search/build_index.py:548}, then asks `stale_cut_reason`. When there is a reason it prints `search index: <reason>; rebuilding in full` to standard error and treats the run as `--full` {src:scripts/search/build_index.py:549-552}.
2. Unless this is a `--full` run for all collections, it checks that the embedder matches the one that built the index {src:scripts/search/build_index.py:553-555}. The check still runs on the automatic rebuild of step 1, so a changed cutting version never switches the model by itself; only an explicit `--full` does. A source that is off raises `ValueError` {src:scripts/search/build_index.py:557-558}.
3. For each collection it opens or creates the store {src:scripts/search/build_index.py:563-565}. On a full run it deletes build chunks only, so chunks added by `reference_add.py` stay {src:scripts/search/build_index.py:567-570}, and it starts with empty state {src:scripts/search/build_index.py:571}. Unless the run is limited to one source and a marker already exists, it writes the embedder marker {src:scripts/search/build_index.py:572-573}.
4. It reads the file keys already stored with origin `add` in the references collection {src:scripts/search/build_index.py:575-579}. In the file loop, a references file with such a key is left out of the build: its build chunks are deleted, its state entry is removed, and it counts as skipped {src:scripts/search/build_index.py:588-592}.
5. Other files whose mtime matches the state are skipped {src:scripts/search/build_index.py:593-596}. A missing optional reader (`ImportError`) skips the file without recording it {src:scripts/search/build_index.py:599-605}. Any other read error is logged and counted {src:scripts/search/build_index.py:606-609}. A file that now yields no chunks has its old chunks removed and its mtime recorded {src:scripts/search/build_index.py:610-615}.
6. Orphans are removed per collection, except a collection whose folders could not all be listed {src:scripts/search/build_index.py:617-629}.
7. With `--context`, each chunk gets a generated description first {src:scripts/search/build_index.py:631}. Records are then embedded per collection {src:scripts/search/build_index.py:634-638}.
8. When step 1 found a reason and the references collection is on, the files added with `reference_add.py` are cut again {src:scripts/search/build_index.py:639-641}.
9. Last, unless the run was limited with `--source`, the cutting version is written to the marker {src:scripts/search/build_index.py:642-644}. It is last on purpose: a build that stops early leaves the version unrecorded, so the next build rebuilds in full again. `write_cutting_version` writes to a temporary file and moves it into place, and keeps the other marker keys {src:scripts/search/embedder.py:180-187}. `write_marker` keeps a version that is already recorded {src:scripts/search/embedder.py:163-169}.
10. The summary holds counts, orphans, errors, timing, the embedder name, `full_rebuild_reason`, and the three re-cut counts {src:scripts/search/build_index.py:645-651}.

An unchanged rerun finds the same version, takes no automatic rebuild, and cuts nothing again {src:tests/scripts/search/test_cutting_version.py:121-127}.

**`main()`** accepts `--full`, `--source`, `--embedder` and `--context` {src:scripts/search/build_index.py:656-659}. It prints the summary as JSON. Exit code is 2 for a path not set up, a missing package or a `ValueError` {src:scripts/search/build_index.py:664-672}, 1 when any file errored, otherwise 0 {src:scripts/search/build_index.py:674}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Settings["Settings and folders"]
  Version["Recorded cutting version"]
  Walk["Find source files"]
  Key["Reference file key"]
  Cut["Cut files into chunks"]
  Skip["Skip hand added files"]
  Embed["Make vectors"]
  Store["Index collections"]
  State["Seen file times"]
  Recut["Cut hand added files again"]
  Add["Reference add script"]
  Settings --> Version
  Version --> Walk
  Walk --> Skip
  Skip --> Cut
  Cut --> Embed
  Embed --> Store
  Store --> State
  Store --> Recut
  Recut --> Version
  Key --> Walk
  Add --> Key
  Add --> Embed
```

## Diagram: function level (L3, optional)

`build()` first compares the recorded cutting version with the current one. Then it decides per file whether to skip, drop, read or embed.

```mermaid
flowchart TD
  Begin["Start of a build"]
  Same{"Version matches or fresh?"}
  Force["Print reason, force full run"]
  Start["Next source file"]
  Tagged{"Added by hand?"}
  DropBuilt["Remove build chunks"]
  Fresh{"Time unchanged?"}
  Read["Read and chunk"]
  Failed{"Read failed?"}
  Empty{"Any chunks?"}
  Clear["Clear old chunks"]
  Queue["Queue for embedding"]
  Skipped["Count as skipped"]
  Errored["Count as error"]
  Recut["Cut hand added files again"]
  Write["Record the version last"]
  Begin --> Same
  Same -->|no| Force --> Start
  Same -->|yes| Start
  Start --> Tagged
  Tagged -->|yes| DropBuilt --> Skipped
  Tagged -->|no| Fresh
  Fresh -->|yes| Skipped
  Fresh -->|no| Read --> Failed
  Failed -->|yes| Errored
  Failed -->|no| Empty
  Empty -->|no| Clear
  Empty -->|yes| Queue
  Queue --> Recut --> Write
```

## Notes

**Code and its own description disagree.**
- The header says a file that `reference_add.py` added "with or without tags" is skipped {src:scripts/search/build_index.py:16}. The code tests only that stored chunks have origin `add` {src:scripts/search/build_index.py:575-579}. `reference_add.py` stores origin `add` even when no `--tag` is given, because the tag list defaults to empty {src:scripts/search/reference_add.py:77} {src:scripts/search/reference_add.py:70}. The header and the code agree: a file added with no tags is also skipped by the build.
- The comment says meeting files are split by size through `SIZE_CHUNKED_SOURCES` {src:scripts/search/build_index.py:57-59}. The check `collection in SIZE_CHUNKED_SOURCES` never matches, because the meetings folder is registered in the `vault` collection, not under a name `meetings` {src:scripts/search/build_index.py:282} {src:scripts/search/build_index.py:440}. Only the key prefix test does the work.
- The header says Python is cut at "top level def and class" {src:scripts/search/build_index.py:33}. The pattern also matches `async def` {src:scripts/search/build_index.py:124}. A decorator line before a `def` is not a boundary, so it ends up at the tail of the chunk before {src:scripts/search/build_index.py:135-136}.
- The `version` field reads 1.0.0 {src:scripts/search/build_index.py:6} while the change log lists 1.4.0 {src:scripts/search/build_index.py:19}. The `date:` field is empty {src:scripts/search/build_index.py:5}.

**Skip rule and edits.** A hand added reference file is never re-read by the build, so edits reach the index only when it is added again. The one exception is a cutting version change, which cuts such files again from the file on disk, so an edit made since the file was added is picked up then {src:scripts/search/build_index.py:524} {src:scripts/search/build_index.py:533-536}. A hand added file that is deleted from disk keeps its chunks, because orphan cleanup removes build chunks only {src:scripts/search/build_index.py:393-397} {src:scripts/search/build_index.py:400-406}; on a re-cut such a file is counted with the ones added from outside, since no file with its key is found {src:scripts/search/build_index.py:518-522}. If a run is limited with `--source` to another collection, the references list is not read {src:scripts/search/build_index.py:577}.

**Version is not recorded for a one-collection run.** A `--source` build never triggers the automatic rebuild and never writes the version {src:scripts/search/build_index.py:469-470} {src:scripts/search/build_index.py:642}. A person who changes the cutting rules without raising `CUTTING_VERSION` leaves old chunks in place; the pinned test is the guard against that {src:scripts/search/config.py:81} {src:tests/scripts/search/test_cutting_version.py:48-51}.

**Unchecked inputs.**
- `--embedder` is free text passed to `get_embedder`; an unknown name falls back to automatic choice {src:scripts/search/build_index.py:548} {src:scripts/search/embedder.py:141-151}. `--source` is limited to the known collection names {src:scripts/search/build_index.py:657}.
- File paths are not typed in: they come from configured folders. The walk follows links only when the real location is inside the root {src:scripts/search/build_index.py:372-374}.
- With `--context`, file text goes to the configured provider through `batch_generate_context` with no check on its content {src:scripts/search/build_index.py:449-451}.
- The file keys stored in the index are read back and used to look for files in the references folder; the lookup joins the key onto that folder and then confirms that the key maps back to the same file {src:scripts/search/build_index.py:483-486}.
- No shell command or network address is built from input in this file (searched the file for `subprocess`, `os.system` and URL use, 2026-12-25).

**Shared file writes.** `save_state` writes `build_state.json` directly with `write_text`, not through a temporary file and rename, so a crash mid-write can leave a damaged file (the loader then returns an empty state and files are re-read) {src:scripts/search/build_index.py:390} {src:scripts/search/build_index.py:382-386}. The embedder marker is written the same way by `write_marker` {src:scripts/search/embedder.py:169}, while the cutting version is written through a temporary file and `os.replace` {src:scripts/search/embedder.py:184-187}. Nothing stops two writers at once: this file has no lock (searched for `lock` and `flock`, 2026-12-25), so a nightly build and a `reference_add.py` run on the same index can overlap. `reference_add.py` also writes the same state file {src:scripts/search/reference_add.py:56} {src:scripts/search/reference_add.py:70}, and so does the re-cut {src:scripts/search/build_index.py:513-514}.
