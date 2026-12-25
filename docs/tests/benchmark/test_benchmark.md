---
doc_type: test
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: test           # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/test_benchmark.py"    # relative path from repo root, e.g., tests/test_assembler.py
status: ACTIVE
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
covers: [tests/benchmark/bench_core.py, tests/benchmark/bench_values.py, tests/benchmark/run_benchmark.py, tests/benchmark/cases_ab.py, tests/benchmark/cases_cd.py, tests/benchmark/cases_ef.py, tests/benchmark/cases_g.py, hooks/phi_patterns.py]         # source files under test, relative paths from repo root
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

These are the unit tests for the PHI benchmark itself, not for the hooks. They check that the instrument is sound: the list of 60 records is well formed {src:tests/benchmark/bench_core.py:50}, every record builds the same text each time, the invented people come from ranges that cannot belong to a real person, the scoring rules give the credit the README promises, the baseline check stops when the baseline and the case list disagree, and no file in the benchmark folder holds PHI shaped text. The file header says a low benchmark score never fails these tests {src:tests/benchmark/test_benchmark.py:9} {src:tests/benchmark/test_benchmark.py:10}.

## Dependencies

**Depends on.**
- Standard library: `json`, `os`, `sys`, `tempfile`, `unittest` and `unittest.mock` {src:tests/benchmark/test_benchmark.py:18} {src:tests/benchmark/test_benchmark.py:19} {src:tests/benchmark/test_benchmark.py:20} {src:tests/benchmark/test_benchmark.py:21} {src:tests/benchmark/test_benchmark.py:22} {src:tests/benchmark/test_benchmark.py:23}.
- `bench_core` and `bench_values` from this folder: [[bench_core]] and [bench_core](bench_core.md), [[bench_values]] and [bench_values](bench_values.md) {src:tests/benchmark/test_benchmark.py:29} {src:tests/benchmark/test_benchmark.py:30}.
- `run_benchmark`, imported inside two tests: [[run_benchmark]] and [run_benchmark](run_benchmark.md) {src:tests/benchmark/test_benchmark.py:95} {src:tests/benchmark/test_benchmark.py:105}.
- `scan_levels` from the hook folder, which the file puts on the import path {src:tests/benchmark/test_benchmark.py:27} {src:tests/benchmark/test_benchmark.py:31}: [[phi_patterns]] and [phi_patterns](../../hooks/phi_patterns.md).
- All case files, through `load_cases`: [[cases_ab]] and [cases_ab](cases_ab.md), [[cases_cd]] and [cases_cd](cases_cd.md), [[cases_ef]] and [cases_ef](cases_ef.md), [[cases_g]] and [cases_g](cases_g.md) {src:tests/benchmark/bench_core.py:223-225}.

**Used by.** Only people. The README gives the command `python3 -m unittest discover -s tests/benchmark -p 'test_*.py'` {src:tests/benchmark/README.md:51}. Searched the whole repo except `.git`, `docs/` and `__pycache__` for `test_benchmark` and `check_source_clean` (2026-12-24): no workflow or runner script names either. The two CI workflows run only `run_benchmark.py --check` for this folder {src:.github/workflows/tests.yml:57} {src:.github/workflows/tests-macos.yml:60}, and their unit test steps point at `tests/hooks` {src:.github/workflows/tests.yml:35} {src:.github/workflows/tests-macos.yml:38}.

## Behavior

The file has five test classes and a `unittest.main` entry {src:tests/benchmark/test_benchmark.py:139-140}. It puts its own folder and the hook folder at the front of the import path {src:tests/benchmark/test_benchmark.py:26} {src:tests/benchmark/test_benchmark.py:27}. There are 17 tests in all.

**CaseList.** Works on every case loaded from the case files.
- The shape check must return no problems {src:tests/benchmark/test_benchmark.py:36}. That check looks for duplicate ids, a family that does not match the id, bad surface, ideal or kind values, a clean case without ideal pass, a flag ideal on a surface other than a tool result, a positive case with no identifier list, and a family with the wrong number of cases {src:tests/benchmark/bench_core.py:229-257}.
- Every case must build non empty text {src:tests/benchmark/test_benchmark.py:40}.
- Building twice must give the same text {src:tests/benchmark/test_benchmark.py:44}.
- For every case whose ideal is not pass, the text must not contain a seven letter placeholder {src:tests/benchmark/test_benchmark.py:49} {src:tests/benchmark/test_benchmark.py:50}.

**FakeValues.** Works on invented people 1 to 89.
- All full names are different {src:tests/benchmark/test_benchmark.py:55} {src:tests/benchmark/test_benchmark.py:56}.
- The middle group of every SSN shape is zero {src:tests/benchmark/test_benchmark.py:60}.
- Every ZIP code lies between 00100 and 00499 as a string comparison {src:tests/benchmark/test_benchmark.py:64}.
- Every VIN has a correct check digit, recomputed with the weights and values from `bench_values` {src:tests/benchmark/test_benchmark.py:68-71}.
- The test card number passes the Luhn check {src:tests/benchmark/test_benchmark.py:74-76}.

**Scoring.** Uses one fake case built by a helper {src:tests/benchmark/test_benchmark.py:80} {src:tests/benchmark/test_benchmark.py:81}.
- For a block ideal, the credit for blocked, asked, flagged, passed and error is 1.0, 0.75, 0.5, 0.0 and 0.0 {src:tests/benchmark/test_benchmark.py:85-86}. This matches the credit table in `bench_core` {src:tests/benchmark/bench_core.py:60}.
- For a flag ideal, blocked, asked and flagged all earn 1.0 and passed earns 0.0 {src:tests/benchmark/test_benchmark.py:90-91}. The helper builds a write surface case with ideal flag, which the shape check would reject, but `credit` is called directly so no shape check runs {src:tests/benchmark/test_benchmark.py:81} {src:tests/benchmark/bench_core.py:211-212}.
- Blocking every case gives a recall score of 100.0 but a net score under 5.0, so a tool that blocks everything cannot win {src:tests/benchmark/test_benchmark.py:97-100}.

**BaselineCheck.** Tests `check_baseline` from `run_benchmark` against a baseline file written to a temporary folder.
- The helper scores every real case as passed, writes a baseline with a net score of 0 and the given ids, all marked passed, and calls `check_baseline` with the file path and `print` both replaced {src:tests/benchmark/test_benchmark.py:107} {src:tests/benchmark/test_benchmark.py:108} {src:tests/benchmark/test_benchmark.py:110-112} {src:tests/benchmark/test_benchmark.py:113} {src:tests/benchmark/test_benchmark.py:114}. The helper returns the exit code.
- When the baseline holds exactly the case ids, the code is 0 {src:tests/benchmark/test_benchmark.py:117}.
- When the baseline lacks the first case id, the code is 3 {src:tests/benchmark/test_benchmark.py:120}.
- When the baseline holds one extra id that has no case, the code is 3 {src:tests/benchmark/test_benchmark.py:123}.

**SourceCheck.** Uses the real detector the hooks use.
- A labeled number built here at run time and put through `scan_levels` must produce at least one finding, which proves the check can fail {src:tests/benchmark/test_benchmark.py:129} {src:tests/benchmark/test_benchmark.py:130}.
- Every `.py`, `.md` and `.json` file in the benchmark folder, run through `scan_levels`, must give no findings, and the failing file name is the failure message {src:tests/benchmark/test_benchmark.py:133-136}.

## Diagram

```mermaid
flowchart TD
  Helper["Test helper"] --> Cases["Real case list"]
  Helper --> Temp["Temporary baseline file"]
  Temp --> Patch["Path and print replaced"]
  Patch --> Check["Baseline check"]
  Check --> Code["Exit code compared"]
```

## Notes

**Code and description disagree.**
1. The file header says it checks the harness without asserting what the hooks do {src:tests/benchmark/test_benchmark.py:9} {src:tests/benchmark/test_benchmark.py:10}. Two tests do depend on the hook detector: the planted value must be found, and no file may produce a finding {src:tests/benchmark/test_benchmark.py:130} {src:tests/benchmark/test_benchmark.py:136}. A change to the detector can fail these tests with no benchmark change.
2. The test named `test_positive_cases_carry_a_detectable_or_documented_shape` has a docstring saying every positive text is non empty and is not a placeholder {src:tests/benchmark/test_benchmark.py:47}. The body checks only that one placeholder string is absent for cases that are not clean {src:tests/benchmark/test_benchmark.py:49} {src:tests/benchmark/test_benchmark.py:50}. It does not check detectability, and emptiness is already tested above {src:tests/benchmark/test_benchmark.py:40}.
3. The README says `test_benchmark.py` proves the source check can fail {src:tests/benchmark/README.md:39}. The test plants a value and calls `scan_levels` directly {src:tests/benchmark/test_benchmark.py:129} {src:tests/benchmark/test_benchmark.py:130}. It never calls the `main` function of `check_source_clean.py`. The second source test repeats that script's loop instead {src:tests/benchmark/test_benchmark.py:133-136} {src:tests/benchmark/check_source_clean.py:27-31}.
4. The header's TG-17 line says the tests show that `--check` stops when the baseline and the case list disagree {src:tests/benchmark/test_benchmark.py:7} {src:tests/benchmark/test_benchmark.py:8}. The tests call `check_baseline` directly {src:tests/benchmark/test_benchmark.py:114}. They never run `main` or the `--check` flag, so the wiring from the flag to that function is not tested.
5. The header's scope line names the case list, the scoring and the source check {src:tests/benchmark/test_benchmark.py:4}. It does not name the baseline check that the new class covers.

**Gaps.**
1. The value tests cover persons 1 to 89 {src:tests/benchmark/test_benchmark.py:55} {src:tests/benchmark/test_benchmark.py:59} {src:tests/benchmark/test_benchmark.py:63} {src:tests/benchmark/test_benchmark.py:67}. Family G uses persons 91, 92 and 94 {src:tests/benchmark/cases_g.py:286} {src:tests/benchmark/cases_g.py:287}, so the SSN, ZIP and VIN guarantees are not tested for them. The distinct name test is also limited to 89.
2. These tests are not part of CI (see Used by), so a failure shows up only when someone runs them by hand.
3. `sys.path.insert(0, HERE)` inside the blocking test repeats the one at module load {src:tests/benchmark/test_benchmark.py:26} {src:tests/benchmark/test_benchmark.py:94}.
4. The baseline tests check only the returned code. `print` is replaced {src:tests/benchmark/test_benchmark.py:113}, so the printed ids and the hint text are not checked. The other `check_baseline` paths have no test in this file: no baseline file (code 3), a worse outcome (code 1), a new false alarm, and a net score drop. Searched this file for `check_baseline`: the only call is at line 114.
5. In the baseline tests every outcome is passed and the baseline net score is 0, so the comparison loop never finds a worse case and the net score test never fails {src:tests/benchmark/test_benchmark.py:107} {src:tests/benchmark/test_benchmark.py:112}. The tests prove the mismatch gate and the clean pass, not the ratchet itself.

**Unchecked inputs.** The tests read the benchmark folder and call functions. They run no command from outside input and open no file chosen by a caller. The file listing in the source check comes from the folder the test file sits in {src:tests/benchmark/test_benchmark.py:25} {src:tests/benchmark/test_benchmark.py:133}. The baseline test writes one JSON file inside a folder from `tempfile.TemporaryDirectory`, which is removed afterward {src:tests/benchmark/test_benchmark.py:109} {src:tests/benchmark/test_benchmark.py:110}.

**Shared file writes.** None to repo files. The only write is the temporary baseline file, which is private to one test call {src:tests/benchmark/test_benchmark.py:111}.
