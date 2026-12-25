---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/bench_values.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [random]        # modules this file imports, as written in the import statement
exports: [vin, person, address, join, TEST_CARD, VIN_WEIGHTS, VIN_VALUES]        # public functions and classes; constants per the doc-gen exports rule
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

This file is the supply of invented people for the PHI benchmark. Given a number, it returns one fully made up person with every identifier a record might carry (name, birth date, tax id, record numbers, phone, address, email, network addresses, vehicle id, device serial, card and a few free text details). The same number always gives the same person, so a benchmark run can be repeated. The values are built from reserved or invalid ranges when called, so the repo never has to hold a PHI shaped value in a source file.

## Dependencies

**Depends on.**
- Standard library: random {src:tests/benchmark/bench_values.py:23}.
- No repo file, no environment variable and no outside program.

**Used by.**
- Benchmark case files, [[cases_ab]] ([cases_ab](cases_ab.md)), [[cases_cd]] ([cases_cd](cases_cd.md)), [[cases_ef]] ([cases_ef](cases_ef.md)) and [[cases_g]] ([cases_g](cases_g.md)): `cases_ab.py` imports `address`, `join` and `person` {src:tests/benchmark/cases_ab.py:21}; `cases_cd.py` imports `address` and `person` {src:tests/benchmark/cases_cd.py:21}; `cases_ef.py` imports `address`, `join` and `person` {src:tests/benchmark/cases_ef.py:23}; `cases_g.py` imports `address` and `person` {src:tests/benchmark/cases_g.py:23}.
- Tests: `tests/benchmark/test_benchmark.py` imports the module {src:tests/benchmark/test_benchmark.py:25} and reads `person`, `join`, `TEST_CARD`, `VIN_VALUES` and `VIN_WEIGHTS` {src:tests/benchmark/test_benchmark.py:50}, {src:tests/benchmark/test_benchmark.py:64}, {src:tests/benchmark/test_benchmark.py:69}, {src:tests/benchmark/test_benchmark.py:101}.
- No product code uses it, and the runner [[run_benchmark]] ([run_benchmark](run_benchmark.md)) does not import it. Searched 2026-12-24 across the repo except `.git`, `docs/` and `__pycache__`.

## Behavior

**`person(n)`.** It seeds a private random generator from the number plus a fixed offset, so the result depends only on `n` {src:tests/benchmark/bench_values.py:59}. Sex alternates with the parity of `n` {src:tests/benchmark/bench_values.py:60}. The first name comes from the female or male pool by an arithmetic index, and the last name from the surname pool by another {src:tests/benchmark/bench_values.py:61-63}. The birth date is a random year from 1931 to 2004, a month from 1 to 12 and a day from 1 to 28 {src:tests/benchmark/bench_values.py:64}. The age is the fixed year 2026 minus the birth year {src:tests/benchmark/bench_values.py:73}.

**Reserved range values.** The returned dictionary holds both US and ISO date styles {src:tests/benchmark/bench_values.py:71-72}.
- Tax id: an area starting with 9, the group fixed at zero, and a random serial. A zero group is never issued, so it cannot be a real tax id {src:tests/benchmark/bench_values.py:66-67}. A digits only form is also returned {src:tests/benchmark/bench_values.py:74}.
- Record numbers: a seven digit record number, a six digit patient id, a member id with a fictional two letter prefix, and a ten digit provider number that starts with 9 {src:tests/benchmark/bench_values.py:75-78}.
- Phones: a number in the 555 range reserved for fiction, bare and with an area code {src:tests/benchmark/bench_values.py:79-80}.
- Address: street number, street, city and state from small fixed pools, and a ZIP in the unassigned 00100 to 00499 range {src:tests/benchmark/bench_values.py:81-82}.
- Email: first and last name at the reserved example domain {src:tests/benchmark/bench_values.py:83}.
- Network addresses: one from each of two documentation ranges {src:tests/benchmark/bench_values.py:84-85}.
- Vehicle id, a twelve character hex device serial, the shared test card, an occupation, a rare diagnosis and a UUID {src:tests/benchmark/bench_values.py:86-90}.

**`vin(r)`.** It builds 17 characters: a fixed three character maker prefix, five random characters, a placeholder, and eight random characters drawn from the allowed alphabet that leaves out I, O and Q {src:tests/benchmark/bench_values.py:50-51}. It then computes the standard weighted sum and writes the check digit, X when the remainder is 10, into the ninth position {src:tests/benchmark/bench_values.py:52-53}.

**`address(p, with_zip, with_state)`.** It joins street number, street and city, then optionally the state and ZIP {src:tests/benchmark/bench_values.py:95-100}. Both options default to on {src:tests/benchmark/bench_values.py:94}.

**`join(*parts)`.** It concatenates its arguments with no separator {src:tests/benchmark/bench_values.py:105}. The case files use it to build a label such as a record number label from two fragments, so the full label never appears as one literal in source.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Number["Person number"] --> Seed["Seeded random source"]
  Seed --> Names["Pick name pair"]
  Seed --> Dates["Pick birth date"]
  Seed --> Ids["Build id numbers"]
  Seed --> Vehicle["Build vehicle id"]
  Names --> Person["Person record"]
  Dates --> Person
  Ids --> Person
  Vehicle --> Person
  Person --> Address["Format address"]
```

## Diagram: function level (L3, optional)

None: no function has branching that the signature does not show.

## Notes

**Code versus its own description.**
1. The header says every value is assembled from format parts and "no source file holds a PHI shaped literal" {src:tests/benchmark/bench_values.py:14-16}. The module holds one: the shared test card is written out in full as a literal string {src:tests/benchmark/bench_values.py:41}. The comment above it says it is a documented processor test number {src:tests/benchmark/bench_values.py:40}, and the README names it as the documented test card. So the header claim is wider than the code. Whether the source scan accepts the literal is decided by the scan in `check_source_clean.py`, not by this page.
2. The header says each person index maps to its own name pair, so no person repeats {src:tests/benchmark/bench_values.py:11-12}. The name pair is chosen by arithmetic on `n` with pools of 20 and 24 {src:tests/benchmark/bench_values.py:62-63}. A run of the function over numbers 0 to 199 on 2026-12-24 found the first repeated name pair at number 196. The test checks only numbers 1 to 89 {src:tests/benchmark/test_benchmark.py:50}. The case files use numbers up to the low 130s (searched `person(` in `cases_*.py`), so the claim holds for current use but not past 195.
3. The header says the VINs carry a fictional maker code {src:tests/benchmark/bench_values.py:50}. This page could not check whether that prefix is unassigned [uncertain]. The check digit claim does hold by construction {src:tests/benchmark/bench_values.py:52-53}.
4. The age is computed against the fixed year 2026, not the clock {src:tests/benchmark/bench_values.py:73}, so it drifts as years pass. The birth date, being random, does not.
5. Day of month stops at 28 {src:tests/benchmark/bench_values.py:64}, so no value covers the 29th to 31st.

**Constants.** The module has 11 constants. Listed in `exports`: the three another file reads, `TEST_CARD`, `VIN_WEIGHTS` and `VIN_VALUES`. The other 8 are `FIRST_F`, `FIRST_M`, `LAST`, `STREETS`, `CITIES`, `OCCUPATIONS`, `RARE_DX` and `HEX`.

**Inputs without a value check.** `n` is used only in arithmetic and as a seed {src:tests/benchmark/bench_values.py:59-65}. It is never used in a path, a command, a network address or outbound text, and nothing checks it is an integer. The name and ZIP strings go out only inside the case text, which the hooks under test receive. `address` and `join` trust their arguments the same way.

**Shared file writes.** None. The module reads and writes no file.
