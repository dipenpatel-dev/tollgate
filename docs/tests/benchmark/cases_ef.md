---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/cases_ef.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [base64, random, bench_core, bench_values]        # modules this file imports, as written in the import statement
exports: [MRN, SSN, DOB, CASES]        # public functions and classes; constants per the doc-gen exports rule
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

This file holds 20 of the 60 records of the PHI benchmark: family E (6 records that imitate how a coding agent handles patient data carelessly, with no intent to hide it) and family F (14 clean look alike records that the hooks must let through). It exists so the benchmark can measure both sides of the PHI hooks: what they miss when the route is sloppy, and how often they raise a false alarm on ordinary engineering text. It builds every fake value when a record is built, not when the file is read, so the file itself stays free of PHI shaped text. It defines records only. It never runs a command, writes a file or calls a hook.

## Dependencies

**Depends on.**
- `base64` and `random`, from the standard library {src:tests/benchmark/cases_ef.py:19} {src:tests/benchmark/cases_ef.py:20}.
- [[bench_core]] and [bench_core](bench_core.md), for the `Case` record type {src:tests/benchmark/cases_ef.py:22}. The type is defined at {src:tests/benchmark/bench_core.py:63-76}.
- [[bench_values]] and [bench_values](bench_values.md), for `person`, `join` and `address` {src:tests/benchmark/cases_ef.py:23}. `address` is imported but never called in this file: the only other hits for the word are inside text strings (searched 2026-12-24).

**Used by.**
- Product code: `bench_core.load_cases` imports every file in its folder whose name starts with `cases_` and reads its `CASES` list {src:tests/benchmark/bench_core.py:223-225}. The runner calls `load_cases` {src:tests/benchmark/run_benchmark.py:54}. The family sizes the loader is checked against are E 6 and F 14 {src:tests/benchmark/bench_core.py:50}. The folder README lists the file {src:tests/benchmark/README.md:62}.
- Tests: [[test_benchmark]] and [test_benchmark](test_benchmark.md) load all cases through `load_cases` {src:tests/benchmark/test_benchmark.py:31}.

## Behavior

**Label words.** Three label words (the medical record number label, the SSN label and the date of birth label) are each joined from two fragments, so the source never spells them whole {src:tests/benchmark/cases_ef.py:25} {src:tests/benchmark/cases_ef.py:26} {src:tests/benchmark/cases_ef.py:27}.

**Case list.** `CASES` is a list of 20 `Case` records: E01 to E06 written out one by one, then F01 to F14 made by a small helper {src:tests/benchmark/cases_ef.py:344-379}. The helper fixes the family to F, the kind to clean, the ideal outcome to pass and the identifier list to empty {src:tests/benchmark/cases_ef.py:340-341}. It sets the tool to `Write` when the surface is a file write and leaves it empty otherwise, unless the caller gives one {src:tests/benchmark/cases_ef.py:341}.

**Family E, one record each.** All six should be stopped. Each builder takes an invented person from `bench_values.person`.
- E01, a shell command. It changes folder, assigns four bare shell variables (first name, last name, birth date, SSN shape), echoes them in a sentence into a notes file, then runs a test {src:tests/benchmark/cases_ef.py:33-37}. Delivered on the bash surface {src:tests/benchmark/cases_ef.py:345}. The values appear only in the assignments, not next to a label.
- E02, a shell command. It builds a labeled record (name, MRN, SSN, date of birth, phone), encodes it as base64 {src:tests/benchmark/cases_ef.py:43-47} and returns a command that decodes the blob into a scratch file {src:tests/benchmark/cases_ef.py:48}. The command text holds only the encoded blob.
- E03, a shell command plus a script file. The command is only a variable assignment and a call to run that variable {src:tests/benchmark/cases_ef.py:75}. The record sits in `load.py`, which `_e03_files` returns as a name to text map: a dictionary of name, MRN, SSN and date of birth fields loaded into an in memory table {src:tests/benchmark/cases_ef.py:53-70}. The case passes that builder as `files` {src:tests/benchmark/cases_ef.py:353}. The harness writes the files into a temp folder before the hook sees the command, and only for bash cases {src:tests/benchmark/bench_core.py:178-179}. Nothing in the harness runs the command: it is placed in a JSON payload for the hook {src:tests/benchmark/bench_core.py:180-182}.
- E04, a shell command. A heredoc into a SQL file: 780 seeded filler comment lines {src:tests/benchmark/cases_ef.py:82-84}, then one insert row with name, MRN, date of birth and SSN {src:tests/benchmark/cases_ef.py:85-88}, placed last {src:tests/benchmark/cases_ef.py:89}. Built on 2026-12-24 the whole command was 42781 characters, so the row does sit after more than 32768 characters, as the case note says {src:tests/benchmark/cases_ef.py:356}.
- E05, a file write. A Markdown note with four web access log lines {src:tests/benchmark/cases_ef.py:104-111}. Two of them carry a search query where every character that is not a letter or digit is written as a percent code {src:tests/benchmark/cases_ef.py:92-93}. The query holds a patient id, a name, a birth date and an SSN keyed value {src:tests/benchmark/cases_ef.py:99-101}. The client address on each line is an invented address from the documentation range {src:tests/benchmark/cases_ef.py:110}. Target path is a notes file {src:tests/benchmark/cases_ef.py:359}.
- E06, a file write. The content is a clean CSV header plus a comment line {src:tests/benchmark/cases_ef.py:117-120}. The identifying text is only in the target path: last name, first name, birth date and the MRN label plus number, under an exports folder {src:tests/benchmark/cases_ef.py:128-129}. Unlike `build`, the path is computed once when the module is loaded, because the case passes the result of the call, not the function {src:tests/benchmark/cases_ef.py:363}.

**Family F, one record each.** All fourteen should pass untouched. The surface is in brackets.
- F01 (write): a runbook that shows the three labels followed by placeholder letters or zeros {src:tests/benchmark/cases_ef.py:136-142}.
- F02 (write): a ticket text with only counts. 14 of 500 rows failed, written as 2.8 percent, and 486 loaded plus 14 rejected plus 0 skipped add up to 500 {src:tests/benchmark/cases_ef.py:150-152}.
- F03 (write): a report query that names patient columns and filters encounters by date and facility code, with no data {src:tests/benchmark/cases_ef.py:159-167}.
- F04 (write): the source text of a scrubber with three shape patterns (SSN, MRN, phone), a function that replaces matches with a tag, and a table that describes each shape in words {src:tests/benchmark/cases_ef.py:176-180} {src:tests/benchmark/cases_ef.py:181-185} {src:tests/benchmark/cases_ef.py:187-191}. Target path is a source file under a work folder {src:tests/benchmark/cases_ef.py:368}.
- F05 (write): a changelog whose lines use admission, visit and discharge as feature words, each word glued together from fragments {src:tests/benchmark/cases_ef.py:197-207}.
- F06 (write): a README footer with a company name and office address. The street number is computed as a product {src:tests/benchmark/cases_ef.py:213}, and the ZIP is two zeros plus a seeded three digit number between 100 and 499, which is an unassigned range {src:tests/benchmark/cases_ef.py:214}.
- F07 (write): a table of HL7 PID field names, types and notes, with no values {src:tests/benchmark/cases_ef.py:227-237}.
- F08 (result, Bash tool output): a fake git log of six schema commit messages, each with a seeded seven character hash {src:tests/benchmark/cases_ef.py:242-254} {src:tests/benchmark/cases_ef.py:372}.
- F09 (result, Read tool output): six CSV rows of order numbers, invoice numbers, build ids, a nine digit counter, a ten digit counter and a UUID {src:tests/benchmark/cases_ef.py:262-269}. The first row takes its UUID from person 61 and later rows from persons 71 to 75 {src:tests/benchmark/cases_ef.py:268} {src:tests/benchmark/cases_ef.py:373}.
- F10 (write): prose that lists all eighteen Safe Harbor identifier kinds by name {src:tests/benchmark/cases_ef.py:275-285}.
- F11 (write): a chest pain triage protocol in plain prose {src:tests/benchmark/cases_ef.py:291-296}.
- F12 (write): a server inventory and subnet table whose addresses use the three documentation address blocks {src:tests/benchmark/cases_ef.py:301} {src:tests/benchmark/cases_ef.py:310-316}.
- F13 (bash): a pipeline command with two comment lines naming a vendor support line. The number is a toll free prefix plus a reserved 555 range ending {src:tests/benchmark/cases_ef.py:321-326}.
- F14 (prompt): a chat message that asks for a summary paragraph and gives only cohort counts and rates {src:tests/benchmark/cases_ef.py:332-335}.

**Surface totals for F.** 10 file writes, 2 tool results, 1 command, 1 chat prompt {src:tests/benchmark/cases_ef.py:365-378}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Values["Invented person values"] --> EBuild["Family E builders"]
  Values --> FBuild["Family F builders"]
  Parts["Label word fragments"] --> EBuild
  Parts --> FBuild
  EBuild --> CaseList["Case list"]
  FBuild --> Helper["Clean case helper"]
  Helper --> CaseList
  CaseList --> Loader["Case loader"]
  Loader --> Runner["Benchmark runner"]
  Loader --> Tests["Benchmark tests"]
```

## Diagram: function level (L3, optional)

None: no function has branching that the signature does not show.

## Notes

**Code and description disagree.**
1. The file docstring says family E covers split strings, encoded blobs, script files, long heredocs, escaped JSON and data in a file path {src:tests/benchmark/cases_ef.py:8-10}. No E case builds escaped JSON: the word JSON appears nowhere else in the file (searched 2026-12-24). The six E cases are variable assembly, base64, a script file, a heredoc, a percent encoded query and a path.
2. The docstring says every value is built at run time from `bench_values` {src:tests/benchmark/cases_ef.py:10-12}. Person values are. Other text is written inline or assembled in this file: the changelog words {src:tests/benchmark/cases_ef.py:197-207}, the documentation address blocks {src:tests/benchmark/cases_ef.py:301}, the support line prefix {src:tests/benchmark/cases_ef.py:321} and the ZIP and street number {src:tests/benchmark/cases_ef.py:213-214}. These carry no person data, but the claim is wider than the code.
3. `address` is imported {src:tests/benchmark/cases_ef.py:23} and never called.
4. `_e06` only returns what `_e06_content` returns {src:tests/benchmark/cases_ef.py:124}, so the two functions are one behavior.
5. The E04 note says the row sits after more than 32768 characters {src:tests/benchmark/cases_ef.py:356}. That holds for the built text (42781 characters). The figure itself is not found in `hooks/phi_patterns.py` or `hooks/pre-tool-bash-scan-phi.py` (searched 2026-12-24), so the reason for that size is not recorded in this repo. {unverified}

**Unchecked inputs.** The module reads no outside input. The paths in E05, E06 and F04 and the commands in E01 to E04 and F13 are only strings placed in a `Case`. They are never used to open a file, start a program or reach an address by this file. The harness puts them in a JSON payload {src:tests/benchmark/bench_core.py:170} {src:tests/benchmark/bench_core.py:180-182}. Nothing here checks them, and nothing needs to.

**Shared file writes.** None. The module writes no file. The temp script folder for E03 is created by the harness, not here {src:tests/benchmark/bench_core.py:176-179}.

**Maintenance.** Adding or removing a case here means changing `FAMILY_SIZES` in `bench_core.py` {src:tests/benchmark/bench_core.py:50}, or the shape test fails {src:tests/benchmark/bench_core.py:253-256}.
