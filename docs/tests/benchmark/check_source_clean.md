---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/check_source_clean.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [os, sys, phi_patterns]        # modules this file imports, as written in the import statement
exports: [main, HERE]        # public functions and classes; constants per the doc-gen exports rule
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

A command line check that the benchmark folder holds no PHI shaped text. The benchmark builds every fake patient value at run time so the repo never stores one in plain text. This script is the proof: it runs the real PHI detector over each source, doc and data file in the benchmark folder and fails if the detector finds anything.

## Dependencies

**Depends on.**

- `os` and `sys`, standard library {src:tests/benchmark/check_source_clean.py:16} {src:tests/benchmark/check_source_clean.py:17}.
- `scan_levels` from `phi_patterns`, the shared PHI rulebook in the `hooks` folder. The script puts `hooks` on the import path before the import {src:tests/benchmark/check_source_clean.py:20} {src:tests/benchmark/check_source_clean.py:22}. Page: [[phi_patterns]] and [phi_patterns](../../hooks/phi_patterns.md).
- The files in its own folder, found by listing the folder the script sits in {src:tests/benchmark/check_source_clean.py:19} {src:tests/benchmark/check_source_clean.py:27}.

**Used by.**

- Product code: none. No hook, installer or CI file calls it. Searched 2026-12-24: all files in the repo except `.git`, `docs/` and `__pycache__`, for `check_source_clean`; also the `.github` folder.
- Docs and notes that tell a person to run it: the README run list and Files table {src:tests/benchmark/README.md:50} {src:tests/benchmark/README.md:64}, the extension rule in the README {src:tests/benchmark/README.md:90}, and the review notes {src:tests/benchmark/REVIEW.md:55}.
- Tests: `test_benchmark.py` does not call this script. It repeats the same scan in its own test {src:tests/benchmark/test_benchmark.py:104-108}.

## Behavior

`main` lists the folder the script is in, sorted by name {src:tests/benchmark/check_source_clean.py:27}. It skips every entry that does not end in `.py`, `.md` or `.json` {src:tests/benchmark/check_source_clean.py:28}. For each remaining file it reads the whole text as UTF-8 and passes it, as a one item list, to `scan_levels` {src:tests/benchmark/check_source_clean.py:30} {src:tests/benchmark/check_source_clean.py:31}. `scan_levels` takes a list of texts and returns findings, each with a rule label and a level {src:hooks/phi_patterns.py:503} {src:hooks/phi_patterns.py:217-221}.

If a file has findings, the script adds one to a counter and prints the file name, the number of findings and the sorted set of rule labels {src:tests/benchmark/check_source_clean.py:32-34}. It prints rule labels only, never the matched text.

At the end it prints `source files clean` when the counter is zero, or the number of files with findings otherwise {src:tests/benchmark/check_source_clean.py:35}. The exit code is 0 when clean and 1 otherwise {src:tests/benchmark/check_source_clean.py:36}. The module runs `main` only when started as a script {src:tests/benchmark/check_source_clean.py:39} {src:tests/benchmark/check_source_clean.py:40}.

The scan is not recursive. A folder such as `results` and the `__pycache__` folder are never opened, because the listing returns folder names that do not end in the three extensions {src:tests/benchmark/check_source_clean.py:28}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Start["Run from command line"] --> List["List benchmark folder"]
  List --> Filter["Keep three file types"]
  Filter --> Read["Read file text"]
  Read --> Scan["PHI rulebook scan"]
  Scan --> Report["Print labels only"]
  Report --> Exit["Exit zero or one"]
  Rules["Shared PHI rulebook"] --> Scan
```

## Diagram: function level (L3, optional)

None: no function has branching that the signature does not show.

## Notes

Where the file's own description and the code disagree:

- The header says the check scans "each source file" {src:tests/benchmark/check_source_clean.py:8-9}. The code scans `.py`, `.md` and `.json` files in the one folder, not other file types and not subfolders {src:tests/benchmark/check_source_clean.py:28}. The README says the script scans each file in the folder {src:tests/benchmark/README.md:39}, which holds only for those three types. The data file `results/latest.json` is outside the scan; the README says it holds ids and outcomes and never the fake values {src:tests/benchmark/README.md:54}, and this script does not check that.
- The header says the check "fails on any finding" {src:tests/benchmark/check_source_clean.py:9}. It does: exit code 1 {src:tests/benchmark/check_source_clean.py:36}. That matches.
- The `Date:` header line is empty {src:tests/benchmark/check_source_clean.py:3}. It is a comment only and changes nothing at run time.

Limits:

- The check only proves what the detector can see. A fake value outside the detector's rules passes. The docstring goal "no PHI shaped literal" {src:tests/benchmark/check_source_clean.py:4} therefore means "no literal the detector flags".
- A file that is not valid UTF-8 makes `open` or `read` raise an error and the script stops with a traceback, not an exit code of 1 {src:tests/benchmark/check_source_clean.py:30} {src:tests/benchmark/check_source_clean.py:31}.

Unchecked inputs: the only input is the folder listing, taken from the script's own location {src:tests/benchmark/check_source_clean.py:19} {src:tests/benchmark/check_source_clean.py:27}. File names from the listing are joined to that folder and opened without a check on the name {src:tests/benchmark/check_source_clean.py:30}. They come from the folder itself, and the script only reads. It takes no command line argument, runs no command and opens no network connection.

Shared file writes: none. The script writes only to standard output.
