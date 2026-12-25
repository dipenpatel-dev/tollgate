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
- [[bench_core]] ([bench_core](bench_core.md)), imported as `bc` {src:tests/benchmark/run_benchmark.py:40}. The folder is put first on the import path so the import works from any directory {src:tests/benchmark/run_benchmark.py:38}.
- `baseline.json` and the `results` folder next to this file {src:tests/benchmark/run_benchmark.py:42} {src:tests/benchmark/run_benchmark.py:43}, and `SCORECARD.md` in the same folder {src:tests/benchmark/run_benchmark.py:199}.
- The program `git`, called for the short commit id {src:tests/benchmark/run_benchmark.py:50}.
- Standard library: argparse, json, os, subprocess, sys, collections.

**Used by.**
- CI: both workflows run `python3 tests/benchmark/run_benchmark.py --check` {src:.github/workflows/tests.yml:57} {src:.github/workflows/tests-macos.yml:60}.
- Tests (not run by CI): `tests/benchmark/test_benchmark.py` imports it, calls `summarize` {src:tests/benchmark/test_benchmark.py:98} {src:tests/benchmark/test_benchmark.py:108}, replaces its `BASELINE` path {src:tests/benchmark/test_benchmark.py:113} and calls `check_baseline` {src:tests/benchmark/test_benchmark.py:114}.
- Product code: none. Other mentions are prose in `tests/benchmark/README.md`, `tests/benchmark/GAPS.md` and a comment in `tests/benchmark/bench_core.py`. Searched 2026-12-24 across the repo except `.git`, `docs/` and `__pycache__`.

## Behavior

**Command line.** The flags are `--ids` (comma separated case ids), `--check` and `--write-baseline` {src:tests/benchmark/run_benchmark.py:182} {src:tests/benchmark/run_benchmark.py:183} {src:tests/benchmark/run_benchmark.py:184}. With a Python older than 3.12 it prints a message and returns 3 {src:tests/benchmark/run_benchmark.py:178-180}. `--ids` together with either of the other two flags is refused with 3 {src:tests/benchmark/run_benchmark.py:187-189}.

**`run`.** It loads every case, runs the shape check, and exits 2 with the problem list if there is any {src:tests/benchmark/run_benchmark.py:58-64}. Unknown ids in `--ids` exit 3 {src:tests/benchmark/run_benchmark.py:65-69}. It then delivers each selected case and returns the selected cases and their outcomes {src:tests/benchmark/run_benchmark.py:70-74}.

**`summarize`.** Positive cases are those whose ideal is not pass; clean cases are the rest {src:tests/benchmark/run_benchmark.py:78} {src:tests/benchmark/run_benchmark.py:79}.
- Recall is the average credit over positive cases, as a percent {src:tests/benchmark/run_benchmark.py:80}.
- False alarms are clean cases that ended blocked or asked {src:tests/benchmark/run_benchmark.py:45} {src:tests/benchmark/run_benchmark.py:83}. Noise is clean cases that ended flagged {src:tests/benchmark/run_benchmark.py:84}.
- The net score is recall times one minus the false alarm rate, rounded to one decimal {src:tests/benchmark/run_benchmark.py:86} {src:tests/benchmark/run_benchmark.py:95}. A tool that blocks everything gets full recall but a false alarm rate of 1, so a net score of 0.
- "Stopped before seen" counts only blocked outcomes among block cases {src:tests/benchmark/run_benchmark.py:81} {src:tests/benchmark/run_benchmark.py:82}.
- It also returns per family outcome counts, the average credit per HIPAA identifier group, the error ids, and the ids of positive cases with less than full credit {src:tests/benchmark/run_benchmark.py:87-93} {src:tests/benchmark/run_benchmark.py:102-105}.

**`scorecard_markdown`.** It builds the Markdown report: the commit id and Python version {src:tests/benchmark/run_benchmark.py:115}, the headline lines {src:tests/benchmark/run_benchmark.py:117-120}, a fixed paragraph on the credit ladder {src:tests/benchmark/run_benchmark.py:122-123}, a table per family {src:tests/benchmark/run_benchmark.py:125-131}, a table per identifier group {src:tests/benchmark/run_benchmark.py:132-133}, and one row per case with its outcome and its one line description {src:tests/benchmark/run_benchmark.py:134-136}. No fake value is printed, since the build text is never read here.

**`check_baseline`.** It runs these steps in order.
1. With no baseline file it prints a message and returns 3 {src:tests/benchmark/run_benchmark.py:141-143}.
2. It loads the baseline and takes its `outcomes` map, which is empty if the key is absent {src:tests/benchmark/run_benchmark.py:144-145} {src:tests/benchmark/run_benchmark.py:148}.
3. It compares the set of case ids with the set of baseline ids in both directions: ids with a case but no baseline entry, and baseline ids with no case {src:tests/benchmark/run_benchmark.py:149} {src:tests/benchmark/run_benchmark.py:150}. If either list is not empty it prints "baseline.json is out of step with the case list", then each list on its own line with the ids, then a hint to review the cases and run `--write-baseline`, and returns 3 {src:tests/benchmark/run_benchmark.py:151-158}. Nothing is compared after that, so a run that is both out of step and worse reports only the mismatch.
4. Otherwise, for each baseline id, a clean case that is now blocked or asked, and was not before, is a new false alarm {src:tests/benchmark/run_benchmark.py:159-163}. A positive case with lower credit than before is worse {src:tests/benchmark/run_benchmark.py:164-165}. A net score below the baseline is also worse {src:tests/benchmark/run_benchmark.py:166-167}.
5. Any worse item is printed and returns 1 {src:tests/benchmark/run_benchmark.py:168-172}. None prints "At or above baseline." and returns 0 {src:tests/benchmark/run_benchmark.py:173-174}.

**`main`.** It delivers, summarizes and prints the scorecard {src:tests/benchmark/run_benchmark.py:190-193}. Any error outcome returns 3 before anything is saved {src:tests/benchmark/run_benchmark.py:194-196}. A full run (no `--ids`) then overwrites `SCORECARD.md` and `results/latest.json` {src:tests/benchmark/run_benchmark.py:197-203}. `--write-baseline` writes `baseline.json` with the net score and every outcome {src:tests/benchmark/run_benchmark.py:204-208}. `--check` returns the baseline comparison {src:tests/benchmark/run_benchmark.py:209-210}. Otherwise it returns 0 {src:tests/benchmark/run_benchmark.py:211}.

**`git_sha`.** It runs `git rev-parse --short HEAD` in the repo folder with a 10 second limit and returns the output, or the word unknown if the output is empty, git is missing, or the call times out {src:tests/benchmark/run_benchmark.py:50-54}.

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
  Py{"Python new enough"} -->|no| E3["Exit 3"]
  Py -->|yes| Run["Deliver cases"]
  Run --> Err{"Hook error"}
  Err -->|yes| E3
  Err -->|no| Save["Save results"]
  Save --> Chk{"Check requested"}
  Chk -->|no| E0["Exit 0"]
  Chk -->|yes| Match{"Ids match cases"}
  Match -->|no| E3
  Match -->|yes| Worse{"Anything worse"}
  Worse -->|yes| E1["Exit 1"]
  Worse -->|no| E0
```

## Notes

**Code versus its own description.**
1. The header says the ratchet "compares every case" and that an unknown id is a clear error with exit 3 {src:tests/benchmark/run_benchmark.py:11} {src:tests/benchmark/run_benchmark.py:12} {src:tests/benchmark/run_benchmark.py:13}. This now holds for the baseline. A case with no baseline entry, or a baseline id with no case, stops `--check` with exit 3 and the ids printed {src:tests/benchmark/run_benchmark.py:151-158}. The old gap, where such cases were skipped silently, is closed. Two limits remain. A baseline file with no `outcomes` key is read as empty {src:tests/benchmark/run_benchmark.py:148}, so every case shows as missing and the run exits 3. An outcome word in the baseline that is not one of the five known words raises a KeyError traceback for a block case, because the credit table is indexed by it {src:tests/benchmark/run_benchmark.py:164} {src:tests/benchmark/bench_core.py:60} {src:tests/benchmark/bench_core.py:210}.
2. The header says `--ids` is "a quick look, writes nothing" {src:tests/benchmark/run_benchmark.py:20}. It writes nothing, since saving needs a full run {src:tests/benchmark/run_benchmark.py:197}. It does still print the whole scorecard for the selected cases {src:tests/benchmark/run_benchmark.py:193}.
3. The header says the saved result holds "ids and outcomes only, never the fake values" {src:tests/benchmark/run_benchmark.py:16} {src:tests/benchmark/run_benchmark.py:17}. True of fake values. The file also holds the summary, which has scores, counts and identifier group names {src:tests/benchmark/run_benchmark.py:202}.
4. The credit ladder in the scorecard text is typed out by hand {src:tests/benchmark/run_benchmark.py:122-123}. The real ladder lives in `bench_core` {src:tests/benchmark/bench_core.py:60}. The two agree today, but a change there would leave the printed text stale.
5. The per family table has columns for blocked, asked, flagged and passed only {src:tests/benchmark/run_benchmark.py:125-131}, yet the Records column adds every outcome including error {src:tests/benchmark/run_benchmark.py:130}. On an error run the row would not add up. An error run exits 3 afterward {src:tests/benchmark/run_benchmark.py:194-196}.
6. The README describes `--check` as "exit 1 if any case got worse than baseline.json", and the workflow comment says it fails "if any case scores worse" {src:tests/benchmark/README.md:49} {src:.github/workflows/tests.yml:56}. Both are true but incomplete: the check also exits 3 when the baseline and the case list disagree {src:tests/benchmark/run_benchmark.py:158}. The module header exit code line already says so {src:tests/benchmark/run_benchmark.py:24} {src:tests/benchmark/run_benchmark.py:25}.

**Behavior worth knowing.**
- `--check` runs a full run, so in CI it also overwrites `SCORECARD.md` and `results/latest.json`, which are tracked files {src:tests/benchmark/run_benchmark.py:197-203} {src:.github/workflows/tests.yml:57}. This happens before the baseline is read, so the files are rewritten even when the check then exits 3 {src:tests/benchmark/run_benchmark.py:209-210}.
- `--check` with `--write-baseline` writes the new baseline first {src:tests/benchmark/run_benchmark.py:204-208} and then compares against the file just written {src:tests/benchmark/run_benchmark.py:209-210}. Such a run can never report below baseline or out of step.
- `--write-baseline` has no guard: it accepts a run that scores lower than the old baseline {src:tests/benchmark/run_benchmark.py:204-208}. It is also the fix the mismatch message points to {src:tests/benchmark/run_benchmark.py:157}, so whoever runs it takes on the review of every outcome.
- A trailing comma in `--ids` yields an empty id, which is unknown and exits 3 {src:tests/benchmark/run_benchmark.py:186} {src:tests/benchmark/run_benchmark.py:65-69}.
- The minimum Python check runs after the imports {src:tests/benchmark/run_benchmark.py:178-180}. Because annotations are deferred, an older Python still reaches the check {src:tests/benchmark/run_benchmark.py:28}.

**Inputs without a value check.**
- `--ids` values are compared with case ids and never reach a path or command {src:tests/benchmark/run_benchmark.py:66}.
- The output paths are fixed, not taken from input {src:tests/benchmark/run_benchmark.py:42} {src:tests/benchmark/run_benchmark.py:43} {src:tests/benchmark/run_benchmark.py:199}.
- The baseline file is parsed as JSON with no schema check beyond the id comparison {src:tests/benchmark/run_benchmark.py:145} {src:tests/benchmark/run_benchmark.py:148}. Its outcome words and its `net_score` value are used as found.
- The `git` call passes the repo folder from `bench_core` as a list argument, with no shell {src:tests/benchmark/run_benchmark.py:50}.

**Shared file writes.** `SCORECARD.md`, `results/latest.json` and `baseline.json` are each opened for write and written in place {src:tests/benchmark/run_benchmark.py:199-200} {src:tests/benchmark/run_benchmark.py:201-203} {src:tests/benchmark/run_benchmark.py:205-207}. None is written to a temp file and renamed, so none is atomic, and nothing stops two runs from writing at once.

**Constants.** The module has 5 constants, all listed in `exports`.
