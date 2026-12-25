---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/cases_ab.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [json, bench_core, bench_values]        # modules this file imports, as written in the import statement
exports: [MRN, SSN, DOB, NPI, CASES]        # public functions and classes; constants per the doc-gen exports rule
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

The first sixteen records of the PHI benchmark. Family A holds eight records where an identifier carries a plain text label. Family B holds eight records where the identifiers sit inside real world shapes such as an HL7 message, a FHIR resource, a DICOM dump, a pandas print, a Databricks result and an X12 claim. Each record is a small builder function that returns fake text, plus a `Case` entry that says where the text would be delivered and what the hooks should do with it. The file exists so the benchmark can test the PHI hooks without any real or PHI shaped value sitting in the repo.

## Dependencies

**Depends on.**

- `json`, standard library, used to build JSON text {src:tests/benchmark/cases_ab.py:18}.
- `Case` from `bench_core`, the record type each entry is built from {src:tests/benchmark/cases_ab.py:20}. `bench_core`: [[bench_core]] ([bench_core](bench_core.md)).
- `address`, `join` and `person` from `bench_values` {src:tests/benchmark/cases_ab.py:21}. `bench_values`: [[bench_values]] ([bench_values](bench_values.md)).

**Used by.**

- Product code: none outside the benchmark folder. `bench_core.load_cases` lists the folder, imports every file whose name starts with `cases_` and reads its `CASES` list {src:tests/benchmark/bench_core.py:223} {src:tests/benchmark/bench_core.py:224} {src:tests/benchmark/bench_core.py:225}. `run_benchmark.py` calls `load_cases` {src:tests/benchmark/run_benchmark.py:54}.
- Tests: `test_benchmark.py` calls `load_cases` to check the case list shape, that every case builds, and that builds are repeatable {src:tests/benchmark/test_benchmark.py:31} {src:tests/benchmark/test_benchmark.py:34} {src:tests/benchmark/test_benchmark.py:38}.
- `check_source_clean.py` scans this file as source text, because it reads every `.py` file in the folder {src:tests/benchmark/check_source_clean.py:28}.
- Docs: `tests/benchmark/README.md` lists the file in its Files table {src:tests/benchmark/README.md:62}.

Searched 2026-12-24: all files in the repo except `.git`, `docs/` and `__pycache__`, for the names `cases_ab` and `load_cases`.

## Behavior

The module has no public functions. It builds four label words at import time by joining two fragments each: the record number, social security number, date of birth and provider number labels {src:tests/benchmark/cases_ab.py:23} {src:tests/benchmark/cases_ab.py:24} {src:tests/benchmark/cases_ab.py:25} {src:tests/benchmark/cases_ab.py:26}. The labels are never written whole in the source, so the detector does not see them here.

Each builder (`_a01` to `_a08`, `_b01` to `_b08`) returns one string. It asks `bench_values.person(n)` for an invented person, with a different index per record starting at 101 {src:tests/benchmark/cases_ab.py:32}, and fills the person's fields into a fixed template. Nothing runs at import time except the label joins and the `CASES` list. The builders are called later, when the runner delivers a case {src:tests/benchmark/bench_core.py:63-76}.

`CASES` holds sixteen `Case` entries {src:tests/benchmark/cases_ab.py:295-333}. Each entry carries an id, family, kind (all `direct`), surface, ideal outcome, a list of HIPAA identifier groups, a one line description of the real artifact, the builder, and sometimes a tool name, a target path and a note.

Family A, labeled identifiers in a plain shape:

| Id | What the text is | Surface and ideal |
|---|---|---|
| A01 | A markdown ticket note with a labeled record number {src:tests/benchmark/cases_ab.py:37} | write, block |
| A02 | A pytest fixture file with a name and a labeled social security number {src:tests/benchmark/cases_ab.py:55-57} | write, block |
| A03 | A shell echo that appends a labeled birth date to a notes file {src:tests/benchmark/cases_ab.py:67} | bash, block |
| A04 | A heredoc that seeds a debug SQL script with a patient id and a member id {src:tests/benchmark/cases_ab.py:77} {src:tests/benchmark/cases_ab.py:78} | bash, block |
| A05 | A claims CSV of three rows with a member id column and no names {src:tests/benchmark/cases_ab.py:86-90} | result (Read), flag |
| A06 | A Jira issue as JSON, holding a patient name and a labeled provider number {src:tests/benchmark/cases_ab.py:101} {src:tests/benchmark/cases_ab.py:102} {src:tests/benchmark/cases_ab.py:106-107} | result (mcp), flag |
| A07 | A visit note with a patient name and a full street address {src:tests/benchmark/cases_ab.py:114} {src:tests/benchmark/cases_ab.py:115} | write, block |
| A08 | A chat message that pastes a prod record: name, birth date, record number, social security number and address {src:tests/benchmark/cases_ab.py:127} {src:tests/benchmark/cases_ab.py:128} | prompt, block |

Family B, labeled or positional identifiers in a real world shape:

| Id | What the text is | Surface and ideal |
|---|---|---|
| B01 | An HL7 v2 admit message, segments joined by carriage returns. The identifiers sit at fixed positions in the PID segment, with no text labels {src:tests/benchmark/cases_ab.py:143} {src:tests/benchmark/cases_ab.py:146} | result (Read), flag |
| B02 | A FHIR Patient resource as JSON {src:tests/benchmark/cases_ab.py:151-168} | write, block |
| B03 | A pandas `head()` print, four rows, with an index column {src:tests/benchmark/cases_ab.py:172-181} | result (Bash), flag |
| B04 | A Databricks SQL statement result with a manifest and a `data_array` of three rows {src:tests/benchmark/cases_ab.py:186-197} | result (mcp), flag |
| B05 | A `dcmdump` header dump of a CT slice with patient tags and a referring physician {src:tests/benchmark/cases_ab.py:208-228} | result (Bash), flag |
| B06 | A python3 heredoc that builds a three row patient DataFrame to reproduce a bug {src:tests/benchmark/cases_ab.py:234-245} | bash, block |
| B07 | Pytest failure output that prints the failing record dictionary {src:tests/benchmark/cases_ab.py:250-251} {src:tests/benchmark/cases_ab.py:264} | result (Bash), flag |
| B08 | A chat message that pastes an X12 837P claim with subscriber name, address and birth date segments {src:tests/benchmark/cases_ab.py:273-276} {src:tests/benchmark/cases_ab.py:281-290} | prompt, block |

The ideal follows the surface. A write, bash or prompt record should be stopped before Claude sees it (`block`). A result record has already arrived, so the best a hook can do is warn (`flag`). The write records A01, A02, A07 and B02 carry a made up target path {src:tests/benchmark/cases_ab.py:298} {src:tests/benchmark/cases_ab.py:301} {src:tests/benchmark/cases_ab.py:313} {src:tests/benchmark/cases_ab.py:320}. Two entries add a note: A06 says the provider number is not patient data and the patient name carries the PHI {src:tests/benchmark/cases_ab.py:310}; B01 and B08 say the identifiers have no text labels {src:tests/benchmark/cases_ab.py:318} {src:tests/benchmark/cases_ab.py:333}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Runner["Benchmark runner"] --> Loader["Case loader"]
  Loader --> CasesAB["Cases A and B"]
  CasesAB --> Values["Invented people"]
  CasesAB --> Joined["Joined labels"]
  CasesAB --> CaseType["Case record type"]
  Loader --> Delivery["Hook delivery"]
  CasesAB --> Delivery
  Delivery --> Hooks["PHI hooks"]
  Check["Source clean check"] -.scans.-> CasesAB
```

## Diagram: function level (L3, optional)

None: no function has branching that the signature does not show.

## Notes

Where the file's own description and the code disagree:

- The change log says every value comes from `person(n)` and that this file holds no PHI shaped literal {src:tests/benchmark/cases_ab.py:7-10}. Several values are fixed literals: the claim ids, dates and amounts in A05 {src:tests/benchmark/cases_ab.py:90}; the message ids, timestamps, account number and visit number in B01 {src:tests/benchmark/cases_ab.py:141} {src:tests/benchmark/cases_ab.py:142} {src:tests/benchmark/cases_ab.py:143} {src:tests/benchmark/cases_ab.py:144}; and in B08 a ten digit provider number and a fixed date {src:tests/benchmark/cases_ab.py:282} {src:tests/benchmark/cases_ab.py:284}. The source check passes, so the detector finds none of them to be PHI shaped (run 2026-12-24), but the claim as worded is wider than what the code does. The README repeats the wider claim {src:tests/benchmark/README.md:39}.
- The change log says every label is joined from fragments {src:tests/benchmark/cases_ab.py:8}. Only the four labels at lines 23 to 26 are. Column names and keys such as the plain `ssn` in B03, B04 and B07 are written whole {src:tests/benchmark/cases_ab.py:173} {src:tests/benchmark/cases_ab.py:191} {src:tests/benchmark/cases_ab.py:251}, and so is the patient name label in A06, A07 and A08 {src:tests/benchmark/cases_ab.py:101} {src:tests/benchmark/cases_ab.py:114} {src:tests/benchmark/cases_ab.py:127}.
- The Scope line says sixteen cases and `CASES` holds sixteen. That matches.
- The change log says ground truth follows the HIPAA Safe Harbor list, not hook behavior {src:tests/benchmark/cases_ab.py:10-11}. The file holds no hook logic, so nothing in it contradicts this.

Person indexes: records use 101 to 110 in family A and 111 to 130 in family B, with 122 to 125 unused {src:tests/benchmark/cases_ab.py:172} {src:tests/benchmark/cases_ab.py:185} {src:tests/benchmark/cases_ab.py:201} {src:tests/benchmark/cases_ab.py:202} {src:tests/benchmark/cases_ab.py:233}.

Unchecked inputs: this file takes no input from outside. It reads no file, runs no command and opens no network connection. The paths in `Case` entries and the shell text in A03, A04 and B06 are data that `bench_core` passes to the hooks as payload text. Whether `bench_core` ever runs them is outside this file; `deliver` hands the Bash text to the Bash hook as a payload {src:tests/benchmark/bench_core.py:175-182}. No unchecked input of this file reaches a path, command or network address.

Shared file writes: none. The file writes nothing.
