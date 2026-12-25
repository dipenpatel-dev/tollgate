---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "scripts/search/embedder.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [json, math, os, pathlib, re, sys, types, zlib, config]        # modules this file imports, as written in the import statement
exports: [EMBEDDER_FILE, CUTTING_KEY, HashEmbedder, LocalModelEmbedder, get_embedder, write_marker, read_cutting_version, write_cutting_version, read_marker, embedder_for_index, check_marker]        # public functions and classes; constants per the doc-gen exports rule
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

Turns text into vectors for search. It offers two interchangeable embedders: a built-in hashing one that needs no model and no network, and an optional wrapper around a local sentence-transformers model. It also keeps a small marker file in the index folder that records which embedder built the index, so that searches use the same one and two kinds of vectors are never mixed. Since version 1.1.0 (TG-7) the same marker file also records the cutting version, a whole number that names the rules used to split files into chunks, so the build can tell when the index was cut under older rules.

## Dependencies

**Depends on.**
- Repo file: [[config]] and [config](config.md) {src:scripts/search/embedder.py:24}, for the model name, the trust and query-prompt variable names, and the `TOLLGATE_EMBEDDER` name {src:scripts/search/embedder.py:101} {src:scripts/search/embedder.py:102} {src:scripts/search/embedder.py:106} {src:scripts/search/embedder.py:143}.
- Outside package: `sentence_transformers`, imported only when the local embedder is created {src:scripts/search/embedder.py:100}.
- Environment: `HF_HUB_OFFLINE` and `TRANSFORMERS_OFFLINE`, set to "1" if unset {src:scripts/search/embedder.py:97-98}; the variables named in `config` (`TOLLGATE_EMBEDDER`, `TOLLGATE_EMBED_QUERY_PROMPT`, `TOLLGATE_EMBED_TRUST_REMOTE_CODE`).
- File: `embedder.json` in the index folder {src:scripts/search/embedder.py:26}. It holds the embedder name and, since 1.1.0, the cutting version under the key `cutting_version` {src:scripts/search/embedder.py:27}.

**Used by.**
- Product code: `scripts/search/build_index.py` {src:scripts/search/build_index.py:469} {src:scripts/search/build_index.py:471} {src:scripts/search/build_index.py:548} {src:scripts/search/build_index.py:555} {src:scripts/search/build_index.py:572-573} {src:scripts/search/build_index.py:644}; `check_index_health.py` {src:scripts/search/check_index_health.py:70}; `download_model.py` {src:scripts/search/download_model.py:30}; `eval_judge.py` {src:scripts/search/eval_judge.py:79}; `eval_rag.py` {src:scripts/search/eval_rag.py:43}; `ground.py` {src:scripts/search/ground.py:46}; `query_index.py` {src:scripts/search/query_index.py:62}; `reference_add.py` {src:scripts/search/reference_add.py:54} {src:scripts/search/reference_add.py:55}; `reference_query.py` {src:scripts/search/reference_query.py:46}; `router.py` {src:scripts/search/router.py:66} {src:scripts/search/router.py:224}; and `scripts/sync/sweep` {src:scripts/sync/sweep:237}.
- Tests: `tests/scripts/search/test_embedder_profile.py`, `tests/scripts/search/test_internals.py`, `tests/scripts/search/test_review_fixes.py`, and, for the cutting version, `tests/scripts/search/test_cutting_version.py`.
- Searched `git grep` for the module and function names over `scripts/`, `tests/` and `install.sh` on 2026-11-20, and the callers of the new functions again on 2026-12-25.

## Behavior

**Hashing embedder.** `HashEmbedder` (name `hash-v1`, 2048 dimensions, score floor 0.1) {src:scripts/search/embedder.py:46-48} lowercases the text and finds words made of letters and digits {src:scripts/search/embedder.py:55}, drops common stop words {src:scripts/search/embedder.py:28-32}, and strips one of the endings `ing`, `ed`, `es`, `s` when at least 3 letters remain {src:scripts/search/embedder.py:36-40}. Each word adds weight 1 to a slot chosen by a CRC32 hash {src:scripts/search/embedder.py:58-59}, and each three-letter piece of the word, padded with start and end marks, adds 0.25 {src:scripts/search/embedder.py:60-63}. The vector is divided by its length when normalizing is on and the length is not zero {src:scripts/search/embedder.py:74-76}. The same text gives the same vector on every run, since CRC32 is used and not Python's per-process hash. Questions are embedded the same way as documents {src:scripts/search/embedder.py:80-82}. A distance becomes a score of one minus the distance, never below 0 {src:scripts/search/embedder.py:86}.

**Local model embedder.** On creation it sets the two offline variables if unset {src:scripts/search/embedder.py:97-98}, calls the backend stub {src:scripts/search/embedder.py:99}, and loads the model with `local_files_only=True`, so it never downloads {src:scripts/search/embedder.py:103-104}. The name becomes `local:<model>` {src:scripts/search/embedder.py:105}. When a query prompt name is set but the model has no prompt of that name, it raises `ValueError` {src:scripts/search/embedder.py:106-111}. `encode_query` adds the prompt name when one is set {src:scripts/search/embedder.py:115-117}. Scores are one minus half the distance, never below 0 {src:scripts/search/embedder.py:127}; the floor is 0.3 {src:scripts/search/embedder.py:93}.

**Backend stub.** Some platforms lack optional backends that `sentence_transformers` imports at load time. `_stub_backend` puts a stand-in module with empty entries into the module table unless one is present {src:scripts/search/embedder.py:130-138}. It is private by name but called from `download_model.py` {src:scripts/search/download_model.py:30} and `router.py` {src:scripts/search/router.py:66}.

**Choosing.** `get_embedder` reads the name from the argument or `TOLLGATE_EMBEDDER`, default `auto` {src:scripts/search/embedder.py:143}. `hash` or `fake` gives the hashing embedder {src:scripts/search/embedder.py:144-145}. A name starting with `local` gives the local one and raises if it cannot load {src:scripts/search/embedder.py:146-147}. Anything else tries the local one and falls back to hashing on any error {src:scripts/search/embedder.py:148-151}.

**Marker.** `write_marker` writes `{"name": ...}` to `embedder.json`, and adds the cutting version when one is already recorded, so rewriting the name never erases it {src:scripts/search/embedder.py:163-169}. `read_marker` returns the name, or `None` when the file is missing or unreadable {src:scripts/search/embedder.py:190-194}. `embedder_for_index` returns `get_embedder(override)` when an override or the environment variable is set {src:scripts/search/embedder.py:199-200}; otherwise it follows the marker, hashing for `hash-v1` {src:scripts/search/embedder.py:202-203}, the named local model for a marker starting with `local` {src:scripts/search/embedder.py:204-207}, or the default choice when no marker exists {src:scripts/search/embedder.py:208}. `check_marker` raises `ValueError` when a marker exists and its name differs from the given embedder's name {src:scripts/search/embedder.py:217-221}.

**Cutting version** (new in 1.1.0). The recorded cutting version is the value under `cutting_version`.
- `_read_marker_object` reads the marker file as a JSON object, and gives an empty dict when the file is missing, cannot be read, is not valid JSON, or is JSON but not an object {src:scripts/search/embedder.py:154-160}.
- `read_cutting_version` returns the recorded whole number, or `None` when nothing is recorded. A value that is not a whole number counts as nothing, and a true or false value is rejected on purpose, since Python treats it as a number {src:scripts/search/embedder.py:172-177}.
- `write_cutting_version` records the version while keeping the other keys of the marker. It writes a temporary file beside the marker and then moves it over the marker with `os.replace`, so the file is never half written {src:scripts/search/embedder.py:180-187}.
- The key name is a constant, `CUTTING_KEY` {src:scripts/search/embedder.py:27}. The build compares the recorded value with `config.CUTTING_VERSION` and decides whether to rebuild in full (see [[build_index]] / [build_index](build_index.md)).

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Callers["Index and search scripts"] --> Pick["Choose embedder"]
  Pick --> Hash["Hashing embedder"]
  Pick --> Local["Local model embedder"]
  Local --> Model["Model on disk"]
  Callers --> Marker["Marker file"]
  Marker --> Pick
  Marker --> Version["Recorded cutting version"]
  Callers --> Version
```

## Diagram: function level (L3, optional)

```mermaid
flowchart TD
  Start["Need an embedder"] --> Over{"Override or setting?"}
  Over -->|yes| Name{"Name given?"}
  Over -->|no| Mark{"Marker says?"}
  Mark -->|hash| Hash["Hashing embedder"]
  Mark -->|local| Local["Local model embedder"]
  Mark -->|none| Name
  Name -->|hash| Hash
  Name -->|local| Local
  Name -->|auto| Try{"Local loads?"}
  Try -->|yes| Local
  Try -->|no| Hash
```

The gates are in `embedder_for_index` and `get_embedder` {src:scripts/search/embedder.py:199-208} {src:scripts/search/embedder.py:143-151}.

## Notes

**Code and description disagree.**
- The header says the index remembers its embedder "so queries use the same one" {src:scripts/search/embedder.py:8}, and a comment says questions must use the model that built the index, "not whatever the setting says now" {src:scripts/search/embedder.py:205}. That holds only when no override and no `TOLLGATE_EMBEDDER` value is set. When either is set, the marker is ignored {src:scripts/search/embedder.py:199-200}.
- The docstring lists the names `hash, local, auto` {src:scripts/search/embedder.py:142}. The code also accepts `fake` {src:scripts/search/embedder.py:144}, accepts any name that starts with `local` {src:scripts/search/embedder.py:146}, and treats every other value, such as a typo, as `auto` {src:scripts/search/embedder.py:148-151}.
- The `auto` path swallows every error from the local embedder {src:scripts/search/embedder.py:150}, including the `ValueError` from a wrong query prompt name {src:scripts/search/embedder.py:109}. A bad setting then gives hashing quietly, while the explicit `local` name raises.
- The `date:` header field is empty {src:scripts/search/embedder.py:5}.

**Behavior worth knowing (read from the code, not run).**
- The local class sets the class-level name `local-model` {src:scripts/search/embedder.py:92}, replaced by `local:<model>` on each instance {src:scripts/search/embedder.py:105}.
- Text with no letters or digits in `a-z0-9` (for example only accented or non-Latin letters) gives no features and an all-zero vector {src:scripts/search/embedder.py:33} {src:scripts/search/embedder.py:75}.
- `check_marker` compares names only. A different setting that keeps the same name (for example the trust flag) is not detected {src:scripts/search/embedder.py:218}.
- Creating a local embedder changes the process environment for the rest of the run {src:scripts/search/embedder.py:97-98}.
- `read_marker` (the name) and `read_cutting_version` (the version) each read the file on their own; a marker that holds a good name but a bad version still gives the name {src:scripts/search/embedder.py:190-194} {src:scripts/search/embedder.py:172-177}.
- No test covers `_stub_backend` directly (searched `git grep _stub_backend tests`, 2026-11-20).

**Inputs reaching paths, commands, addresses or outbound text.**
- The model name from `TOLLGATE_EMBED_MODEL` is passed to the model loader and may be a local path {src:scripts/search/embedder.py:101} {src:scripts/search/embedder.py:103}. No check.
- The model name inside `embedder.json` is passed to the loader as well {src:scripts/search/embedder.py:206-207}. A changed marker file chooses which model loads. With `TOLLGATE_EMBED_TRUST_REMOTE_CODE=1`, that model's own code runs {src:scripts/search/embedder.py:102-104}.
- Marker contents are otherwise parsed as JSON and unchecked {src:scripts/search/embedder.py:192}; the only check is that the cutting version is a whole number {src:scripts/search/embedder.py:175}.
- No text leaves the machine from this file. No shell command or network address is built from input.

**Writes to shared files.** `write_marker` writes the marker with `write_text` in place, not atomic, with no lock {src:scripts/search/embedder.py:169}. `write_cutting_version` writes a temporary file and moves it into place {src:scripts/search/embedder.py:184-187}, which protects against a half written file but not against two writers at once. The marker is written by `build_index`, except when the run is limited to one source and a marker already exists {src:scripts/search/build_index.py:572-573}, and by `reference_add` {src:scripts/search/reference_add.py:55}, so two runs at once can write it together. `build_index` writes the cutting version at the end of a build that was not limited to one source {src:scripts/search/build_index.py:642-644}.
