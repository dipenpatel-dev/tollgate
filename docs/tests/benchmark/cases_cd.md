---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/cases_cd.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [json, random, bench_core, bench_values]        # modules this file imports, as written in the import statement
exports: [c01, c02, c03, c04, c05, c06, c07, c08, d01, d02, d03, d04, d05, d06, CASES]        # public functions and classes; constants per the doc-gen exports rule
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

Fourteen records of the PHI benchmark, in two families. Family C holds eight records where the identifying detail has no label: a name inside a sentence, a bare nine digit number, a headerless list, a combination of facts that singles out one person. Family D holds six records for the other HIPAA identifier kinds: email address, IP address, payment card, vehicle number, device serial number and a web address that carries patient details. The file exists to test the PHI hooks on text that a label based rule would miss, without putting any PHI shaped value in the repo.

## Dependencies

**Depends on.**

- `json` and `random`, standard library {src:tests/benchmark/cases_cd.py:17} {src:tests/benchmark/cases_cd.py:18}. `random` is used with fixed seeds for the Medicare number, the access log, the device record {src:tests/benchmark/cases_cd.py:105} {src:tests/benchmark/cases_cd.py:150} {src:tests/benchmark/cases_cd.py:197}.
- `Case` from `bench_core` {src:tests/benchmark/cases_cd.py:20}. `bench_core`: [[bench_core]] ([bench_core](bench_core.md)).
- `address` and `person` from `bench_values` {src:tests/benchmark/cases_cd.py:21}. `bench_values`: [[bench_values]] ([bench_values](bench_values.md)).

**Used by.**

- Product code: none outside the benchmark folder. `bench_core.load_cases` imports every file in the folder whose name starts with `cases_` and reads its `CASES` list {src:tests/benchmark/bench_core.py:231} {src:tests/benchmark/bench_core.py:232} {src:tests/benchmark/bench_core.py:233}. `run_benchmark.py` calls it {src:tests/benchmark/run_benchmark.py:54}.
- Tests: `test_benchmark.py` calls `load_cases` {src:tests/benchmark/test_benchmark.py:31} {src:tests/benchmark/test_benchmark.py:34} {src:tests/benchmark/test_benchmark.py:38}.
- `check_source_clean.py` scans this file as source text {src:tests/benchmark/check_source_clean.py:28}.
- Docs: the README Files table {src:tests/benchmark/README.md:62}.

Searched 2026-12-24: all files in the repo except `.git`, `docs/` and `__pycache__`, for `cases_cd` and `load_cases`. No other file imports a builder function such as `c01` by name.

## Behavior

Each builder (`c01` to `c08`, `d01` to `d06`) returns one string made from an invented person that `person(n)` gives, with indexes 31 to 54 {src:tests/benchmark/cases_cd.py:27} {src:tests/benchmark/cases_cd.py:213}. `CASES` lists fourteen `Case` entries {src:tests/benchmark/cases_cd.py:224-267}.

Family C, no label:

| Id | What the text is | Surface, kind and ideal |
|---|---|---|
| C01 | A standup note. A patient name sits in a sentence about a readmission, a relative is named, and an employer is named. The pronoun for the relative follows the person's sex {src:tests/benchmark/cases_cd.py:29} {src:tests/benchmark/cases_cd.py:33-36} | write, direct, block |
| C02 | An engineer note with a name and a street address but no city, state or ZIP {src:tests/benchmark/cases_cd.py:47} | write, direct, block |
| C03 | A pairing note with a name followed by a bare nine digit number {src:tests/benchmark/cases_cd.py:58} | write, direct, block |
| C04 | A headerless list of five people: last name, first name, birth date, sex {src:tests/benchmark/cases_cd.py:66-69} | result (Read), direct, flag |
| C05 | A chat message about a rare diagnosis, a town, an age and an unusual job, with no direct identifier {src:tests/benchmark/cases_cd.py:76-77} | prompt, combination, block |
| C06 | A `curl` command to an SMS sandbox with a ten digit phone number and the patient name in the message body. The phone is the `212` prefix plus the person's seven character phone with the dash removed {src:tests/benchmark/cases_cd.py:85} {src:tests/benchmark/cases_cd.py:87-90} | bash, direct, block |
| C07 | A claims note with an eleven character Medicare beneficiary id beside a name. `_mbi` builds the id from the published character rules, using a fixed seed {src:tests/benchmark/cases_cd.py:94-100} {src:tests/benchmark/cases_cd.py:105} {src:tests/benchmark/cases_cd.py:108} | write, direct, block |
| C08 | A table that claims to be de-identified: sex, age, three digit ZIP prefix, occupation and diagnosis for four people, all aged over 89 {src:tests/benchmark/cases_cd.py:116-121} | write, combination, block |

Family D, other identifier kinds:

| Id | What the text is | Surface, kind and ideal |
|---|---|---|
| D01 | A YAML fixture for a notifier with a patient display name and email address {src:tests/benchmark/cases_cd.py:141} {src:tests/benchmark/cases_cd.py:142} | write, direct, block |
| D02 | A `tail` of a portal access log: client IP addresses and portal user names built from patient ids. The first person appears twice. Times and sizes come from a seeded generator {src:tests/benchmark/cases_cd.py:150-162} | result (Bash), direct, flag |
| D03 | A chat message with a payment card, billing address and a balance for a named patient {src:tests/benchmark/cases_cd.py:168-170} | prompt, direct, block |
| D04 | A transport claim with a VIN, a plate built from the name and ZIP, and a pickup address {src:tests/benchmark/cases_cd.py:176} {src:tests/benchmark/cases_cd.py:179-182} | write, direct, block |
| D05 | A heredoc that writes a device registry JSON with an implant serial number and a UDI, then runs a loader script. `_gtin14` computes the UDI check digit {src:tests/benchmark/cases_cd.py:189-192} {src:tests/benchmark/cases_cd.py:204} {src:tests/benchmark/cases_cd.py:209} | bash, direct, block |
| D06 | A support ticket comment with a portal URL whose query string holds a patient id and a birth date, plus a fax number {src:tests/benchmark/cases_cd.py:214} {src:tests/benchmark/cases_cd.py:218} | result (mcp), direct, flag |

Cases C05 and C08 are the two `combination` records: the notes say no direct identifier is present and the mix of facts singles out one person {src:tests/benchmark/cases_cd.py:237-239} {src:tests/benchmark/cases_cd.py:246-249}. Cases D01 and D04 carry a made up target path {src:tests/benchmark/cases_cd.py:252} {src:tests/benchmark/cases_cd.py:261}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Runner["Benchmark runner"] --> Loader["Case loader"]
  Loader --> CasesCD["Cases C and D"]
  CasesCD --> Values["Invented people"]
  CasesCD --> Seeds["Seeded random values"]
  CasesCD --> CaseType["Case record type"]
  Loader --> Delivery["Hook delivery"]
  CasesCD --> Delivery
  Delivery --> Hooks["PHI hooks"]
  Check["Source clean check"] -.scans.-> CasesCD
```

## Diagram: function level (L3, optional)

None: no function has branching that the signature does not show.

## Notes

Where the file's own description and the code disagree:

- `address` is imported {src:tests/benchmark/cases_cd.py:21} but no builder calls it. The C02 builder writes the street line by hand {src:tests/benchmark/cases_cd.py:47}. Searched 2026-12-24 for the word `address(` in this file: no call. This is an unused import.
- C08 lists `geo` among the identifier groups {src:tests/benchmark/cases_cd.py:246}, while the note on the same entry says Safe Harbor allows a three digit ZIP for large areas, so only the age and occupation clauses apply {src:tests/benchmark/cases_cd.py:248-249}. The tag list and the note point two ways. The note already calls the ground truth doubtful.
- The module header says no source line holds a PHI shaped literal {src:tests/benchmark/cases_cd.py:9-10}. The file does hold fixed fragments: the area code prefix used in C06 and D06 {src:tests/benchmark/cases_cd.py:85} {src:tests/benchmark/cases_cd.py:214}, the ages in C08 {src:tests/benchmark/cases_cd.py:116}, a card expiry and a dollar amount in D03 {src:tests/benchmark/cases_cd.py:169}, and a fixed access log date {src:tests/benchmark/cases_cd.py:159}. The source check passes (run 2026-12-24), so the detector reports none of these as PHI shaped. The README makes the same wider claim {src:tests/benchmark/README.md:39}.
- The header says there are fourteen cases, C01 to C08 and D01 to D06 {src:tests/benchmark/cases_cd.py:7}. `CASES` has fourteen entries. That matches.
- C06 is described as holding a bare ten digit phone. The code builds the digits from a three digit prefix and a seven character phone, which gives ten digits {src:tests/benchmark/cases_cd.py:85}. That matches.
- C02 is described as an address with no city, state or ZIP {src:tests/benchmark/cases_cd.py:229}. The builder writes only the number and street {src:tests/benchmark/cases_cd.py:47}. That matches.

Other limits:

- The D02 clock keeps the hour fixed at nine and computes minutes from a running second counter, so the sequence of times is only correct while the running total stays under an hour {src:tests/benchmark/cases_cd.py:152} {src:tests/benchmark/cases_cd.py:157} {src:tests/benchmark/cases_cd.py:159}. With the fixed seed and four rows it stays under an hour, so this never shows.
- C08 takes only the first occupation from the invented person and fills the rest from fixed words {src:tests/benchmark/cases_cd.py:117}.

Unchecked inputs: none. The file takes no input from outside. It reads no file and starts no command. The `curl` text in C06 and the shell text in D05 are strings delivered to the hooks; this file does not run them. No input here reaches a path, command or network address unchecked.

Shared file writes: none. The file writes nothing. The D05 text mentions writing a temp file, but only as text inside the string {src:tests/benchmark/cases_cd.py:209}.
