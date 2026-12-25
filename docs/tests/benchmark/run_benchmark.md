---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/run_benchmark.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [argparse, json, os, subprocess, sys, collections, bench_core]        # modules this file imports, as written in the import statement
exports: [git_sha, run, summarize, scorecard_markdown, check_baseline, main, HERE, BASELINE, RESULTS_DIR, MIN_PYTHON, BAD_OUTCOMES]        # public functions and classes; constants per the doc-gen exports rule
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

This file is the command line runner for the PHI benchmark. It loads the cases, delivers each one to the real PHI hooks through [[bench_core]] ([bench_core](bench_core.md)), turns the outcomes into one net score plus per family and per identifier tables, prints a scorecard, and can save the result or compare it against a saved baseline so a worse hook fails the build. It exists so the benchmark can be run by hand and by CI with one command.

## Dependencies

**Depends on.**
- [[bench_core]] ([bench_core](bench_core.md)), imported as `bc` {src:tests/benchmark/run_benchmark.py:36}. The folder is put first on the import path so the import works from any directory {src:tests/benchmark/run_benchmark.py:33-34}.
- `baseline.json` and the `results` folder next to this file {src:tests/benchmark/run_benchmark.py:38-39}, and `SCORECARD.md` in the same folder {src:tests/benchmark/run_benchmark.py:186}.
- The program `git`, called for the short commit id {src:tests/benchmark/run_benchmark.py:46-47}.
- Standard library: argparse, json, os, subprocess, sys, collections.

**Used by.**
- CI: both workflows run `python3 tests/benchmark/run_benchmark.py --check` {src:.github/workflows/tests.yml:57}, {src:.github/workflows/tests-macos.yml:60}.
- Tests: `tests/benchmark/test_benchmark.py` imports it and calls `summarize` {src:tests/benchmark/test_benchmark.py:90}, {src:tests/benchmark/test_benchmark.py:93}.
- Product code: none. Other mentions are prose in `tests/benchmark/README.md` and `tests/benchmark/GAPS.md`. Searched 2026-12-24 across the repo except `.git`, `docs/` and `__pycache__`.

## Behavior

**Command line.** The flags are `--ids` (comma separated case ids), `--check` and `--write-baseline` {src:tests/benchmark/run_benchmark.py:169-171}. With a Python older than 3.12 it prints a message and returns 3 {src:tests/benchmark/run_benchmark.py:165-167}. `--ids` together with either of the other two flags is refused with 3 {src:tests/benchmark/run_benchmark.py:174-176}.

**`run`.** It loads every case, runs the shape check, and exits 2 with the problem list if there is any {src:tests/benchmark/run_benchmark.py:54-60}. Unknown ids in `--ids` exit 3 {src:tests/benchmark/run_benchmark.py:61-65}. It then delivers each selected case and returns the selected cases and their outcomes {src:tests/benchmark/run_benchmark.py:66-70}.

**`summarize`.** Positive cases are those whose ideal is not pass; clean cases are the rest {src:tests/benchmark/run_benchmark.py:74-75}.
- Recall is the average credit over positive cases, as a percent {src:tests/benchmark/run_benchmark.py:76}.
- False alarms are clean cases that ended blocked or asked {src:tests/benchmark/run_benchmark.py:41}, {src:tests/benchmark/run_benchmark.py:79}. Noise is clean cases that ended flagged {src:tests/benchmark/run_benchmark.py:80}.
- The net score is recall times one minus the false alarm rate, rounded to one decimal {src:tests/benchmark/run_benchmark.py:82}, {src:tests/benchmark/run_benchmark.py:91}. A tool that blocks everything gets full recall but a false alarm rate of 1, so a net score of 0.
- "Stopped before seen" counts only blocked outcomes among block cases {src:tests/benchmark/run_benchmark.py:77-78}.
- It also returns per family outcome counts, the average credit per HIPAA identifier group, the error ids, and the ids of positive cases with less than full credit {src:tests/benchmark/run_benchmark.py:83-89}, {src:tests/benchmark/run_benchmark.py:98-101}.

**`scorecard_markdown`.** It builds the Markdown report: the commit id and Python version {src:tests/benchmark/run_benchmark.py:111}, the headline lines {src:tests/benchmark/run_benchmark.py:113-116}, a fixed paragraph on the credit ladder {src:tests/benchmark/run_benchmark.py:118-119}, a table per family {src:tests/benchmark/run_benchmark.py:121-127}, a table per identifier group {src:tests/benchmark/run_benchmark.py:128-129}, and one row per case with its outcome and its one line description {src:tests/benchmark/run_benchmark.py:130-132}. No fake value is printed, since the build text is never read here.

**`check_baseline`.** With no baseline file it prints a message and returns 3 {src:tests/benchmark/run_benchmark.py:137-139}. Otherwise, for each case id in the baseline that still exists {src:tests/benchmark/run_benchmark.py:144-147}: a clean case that is now blocked or asked, and was not before, is a new false alarm {src:tests/benchmark/run_benchmark.py:148-150}; a positive case with lower credit than before is worse {src:tests/benchmark/run_benchmark.py:151-152}. A net score below the baseline is also worse {src:tests/benchmark/run_benchmark.py:153-154}. Any worse item returns 1 {src:tests/benchmark/run_benchmark.py:155-159}; none returns 0 {src:tests/benchmark/run_benchmark.py:160-161}.

**`main`.** It delivers, summarizes and prints the scorecard {src:tests/benchmark/run_benchmark.py:177-180}. Any error outcome returns 3 before anything is saved {src:tests/benchmark/run_benchmark.py:181-183}. A full run (no `--ids`) then overwrites `SCORECARD.md` and `results/latest.json` {src:tests/benchmark/run_benchmark.py:184-190}. `--write-baseline` writes `baseline.json` with the net score and every outcome {src:tests/benchmark/run_benchmark.py:191-195}. `--check` returns the baseline comparison {src:tests/benchmark/run_benchmark.py:196-197}. Otherwise it returns 0 {src:tests/benchmark/run_benchmark.py:198}.

**`git_sha`.** It runs `git rev-parse --short HEAD` in the repo folder with a 10 second limit and returns the output, or the word unknown if the output is empty, git is missing, or the call times out {src:tests/benchmark/run_benchmark.py:46-50}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Cmd["Command line"] --> Main["Main entry"]
  Main --> Run["Load and deliver"]
  Run --> Core["Benchmark core"]
  Run --> Sum["Summarize outcomes"]
  Sum --> Card["Scorecard text"]
  Card --> Saved["Saved result files"]
  Sum --> Check["Compare to baseline"]
  Base["Baseline file"] --> Check
  Check --> Exit["Exit code"]
```

## Diagram: function level (L3, optional)

```mermaid
flowchart TD
  Start["Start"] --> Py{"Python new enough"}
  Py -->|no| E3["Exit 3"]
  Py -->|yes| Flags{"Ids with check"}
  Flags -->|yes| E3
  Flags -->|no| Run["Deliver the cases"]
  Run --> Err{"Any hook error"}
  Err -->|yes| E3
  Err -->|no| Full{"Full run"}
  Full -->|yes| Save["Save card and results"]
  Full -->|no| Opt{"Baseline or check"}
  Save --> Opt
  Opt -->|check| Cmp["Compare to baseline"]
  Opt -->|neither| E0["Exit 0"]
```

## Notes

**Code versus its own description.**
1. The header says the ratchet "compares every case" {src:tests/benchmark/run_benchmark.py:8}. It compares every case that is in the baseline file. A case that exists now but is missing from the baseline is never compared, and a baseline id with no matching case is skipped silently {src:tests/benchmark/run_benchmark.py:144-147}. The header says an unknown id is an error with exit 3 {src:tests/benchmark/run_benchmark.py:9-10}; that holds for `--ids` {src:tests/benchmark/run_benchmark.py:62-65} but not for ids inside the baseline.
2. The header says `--ids` is "a quick look, writes nothing" {src:tests/benchmark/run_benchmark.py:17}. It writes nothing, since saving needs a full run {src:tests/benchmark/run_benchmark.py:184}. It does still print the whole scorecard for the selected cases {src:tests/benchmark/run_benchmark.py:180}.
3. The header says the saved result holds "ids and outcomes only, never the fake values" {src:tests/benchmark/run_benchmark.py:14}. True of fake values. The file also holds the summary, which has scores, counts and identifier group names {src:tests/benchmark/run_benchmark.py:189}.
4. The credit ladder in the scorecard text is typed out by hand {src:tests/benchmark/run_benchmark.py:118-119}. The real ladder lives in `bench_core` {src:tests/benchmark/bench_core.py:60}. A change there would leave the printed text stale.
5. The per family table has columns for blocked, asked, flagged and passed only {src:tests/benchmark/run_benchmark.py:121-127}, yet the Records column adds every outcome including error {src:tests/benchmark/run_benchmark.py:126}. On an error run the row would not add up. An error run exits 3 afterward {src:tests/benchmark/run_benchmark.py:181-183}.
6. The README says `--check` "fails if any case earns less credit, any clean case becomes a false alarm, or the net score drops". That matches the code, with the gap in item 1.

**Behavior worth knowing.**
- `--check` runs a full run, so in CI it also overwrites `SCORECARD.md` and `results/latest.json`, which are tracked files {src:tests/benchmark/run_benchmark.py:184-190}, {src:.github/workflows/tests.yml:57}.
- `--check` with `--write-baseline` writes the new baseline first {src:tests/benchmark/run_benchmark.py:191-195} and then compares against the file just written {src:tests/benchmark/run_benchmark.py:196-197}. Such a run can never report below baseline.
- `--write-baseline` has no guard: it accepts a run that scores lower than the old baseline {src:tests/benchmark/run_benchmark.py:191-195}.
- A trailing comma in `--ids` yields an empty id, which is unknown and exits 3 {src:tests/benchmark/run_benchmark.py:173}, {src:tests/benchmark/run_benchmark.py:62-65}.
- The minimum Python check runs after the imports {src:tests/benchmark/run_benchmark.py:165-167}. Because annotations are deferred, an older Python still reaches the check.

**Inputs without a value check.**
- `--ids` values are compared with case ids and never reach a path or command {src:tests/benchmark/run_benchmark.py:62-65}.
- The output paths are fixed, not taken from input {src:tests/benchmark/run_benchmark.py:38-39}, {src:tests/benchmark/run_benchmark.py:186}.
- The baseline file is parsed as JSON with no schema check; a file without an `outcomes` key is treated as empty {src:tests/benchmark/run_benchmark.py:144}.
- The `git` call passes the repo folder from `bench_core` as a list argument, with no shell {src:tests/benchmark/run_benchmark.py:46-47}.

**Shared file writes.** `SCORECARD.md`, `results/latest.json` and `baseline.json` are each opened for write and written in place {src:tests/benchmark/run_benchmark.py:186-187}, {src:tests/benchmark/run_benchmark.py:188-190}, {src:tests/benchmark/run_benchmark.py:192-194}. None is written to a temp file and renamed, so none is atomic, and nothing stops two runs from writing at once.

**Constants.** The module has 5 constants, all listed in `exports`.
