---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "scripts/search/eval_rag.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [argparse, json, os, pathlib, sys, typing, config, core.paths]        # modules this file imports, as written in the import statement
exports: [default_retrieve, default_questions_file, first_rank, outranks, verdict, evaluate, summarize, print_report, main, ENV_CASES, RETURN_LIMIT, DEFAULT_QUESTIONS_PARTS]        # public functions and classes; constants per the doc-gen exports rule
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

Scores the search index against a file of known questions, each with the files that should come back. It is meant to be run before and after any change to the index or the ranking, so a regression shows up as a lower hit rate or a flagged miss. The retrieval step can be swapped for a fake, which lets the scoring be tested without an index. When no question file is named, it reads the owner's own file from a fixed place in the state folder, so the check can run with no arguments.

## Dependencies

**Depends on:**
- [[config]] (no doc yet): `config.index_root` {src:scripts/search/eval_rag.py:42}, and `config.get_path`, re-exported from the paths module, for the state folder {src:scripts/search/eval_rag.py:50} {src:scripts/search/config.py:25}
- [[paths]] / [paths](../core/paths.md): `NotSetUp` {src:scripts/search/eval_rag.py:29}
- [[embedder]] (no doc yet) and [[router]] (no doc yet), imported inside `default_retrieve` only {src:scripts/search/eval_rag.py:40-41}
- Standard library: `argparse`, `json`, `os`, `pathlib`, `sys`, `typing`
- Environment variable `TOLLGATE_EVAL_CASES`, the second choice for the question file {src:scripts/search/eval_rag.py:31} {src:scripts/search/eval_rag.py:122}

**Used by:**
- Product code: [eval_retrieval](eval_retrieval.md) / [[eval_retrieval]] calls `eval_rag.evaluate` and `eval_rag.print_report` {src:scripts/search/eval_retrieval.py:39} {src:scripts/search/eval_retrieval.py:46}
- Tests: [[test_golden]] (no doc yet), `tests/scripts/search/test_golden.py`, which calls `evaluate`, `default_retrieve` and `summarize` and runs the command line {src:tests/scripts/search/test_golden.py:37} {src:tests/scripts/search/test_golden.py:58} {src:tests/scripts/search/test_golden.py:77} {src:tests/scripts/search/test_golden.py:89}; [[test_screen_tg7]] (no doc yet), whose `TestQuestionHome` class checks the fixed question file, the missing file message with its full path, and that the flag and the variable win over the fixed place {src:tests/scripts/search/test_screen_tg7.py:151} {src:tests/scripts/search/test_screen_tg7.py:157} {src:tests/scripts/search/test_screen_tg7.py:162}
- No command file, hook or installer line names it (searched with `git grep` excluding `docs/`, 2026-11-20).

## Behavior

**Question file.** A JSON list. Each item needs `id` and `question` {src:scripts/search/eval_rag.py:81} {src:scripts/search/eval_rag.py:83}; it may carry `expected` (list of file keys) {src:scripts/search/eval_rag.py:84}, `must_outrank` {src:scripts/search/eval_rag.py:85}, `critical` {src:scripts/search/eval_rag.py:86} and `expect_none` {src:scripts/search/eval_rag.py:87}.

**Where the question file comes from.** The order is: `--golden`, then the environment variable, then a fixed place, `<state>/eval/questions.json` {src:scripts/search/eval_rag.py:13} {src:scripts/search/eval_rag.py:122} {src:scripts/search/eval_rag.py:127-137}. `default_questions_file()` builds that path from the state folder and the two parts held in `DEFAULT_QUESTIONS_PARTS` {src:scripts/search/eval_rag.py:33} {src:scripts/search/eval_rag.py:48-50}. It raises `NotSetUp` when there is no state folder {src:scripts/search/eval_rag.py:49}. In `main`, that case prints `not set up` and exits 2 {src:scripts/search/eval_rag.py:129-132}. If the state folder exists but the file does not, it prints one line to standard error that names the full path it looked at, and exits 2 {src:scripts/search/eval_rag.py:133-136}. If the file is there, its path is used as the question file {src:scripts/search/eval_rag.py:137}.

**Retrieval.** `default_retrieve` opens the index, builds the embedder that made it {src:scripts/search/eval_rag.py:42-43}, asks the router for at most `RETURN_LIMIT` (5) results with an equal-weight intent {src:scripts/search/eval_rag.py:32} {src:scripts/search/eval_rag.py:44}, and returns the file keys of those scoring at or above the embedder's base floor {src:scripts/search/eval_rag.py:45}. It does not go through the patient-data screen: it returns file keys only, and no passage text.

**Ranking helpers.** `first_rank` returns the 1-based position of the first result that is in `expected`, or None {src:scripts/search/eval_rag.py:53-57}. `outranks` is true when no distractor is named or it is not in the results {src:scripts/search/eval_rag.py:61-62}; otherwise it is true only when an expected file appears strictly before the distractor {src:scripts/search/eval_rag.py:63-64}.

**Verdict.** For an `expect_none` question the test is "nothing returned"; for any other the test is "rank found and no worse than `top_k`" {src:scripts/search/eval_rag.py:68-71}. A question passes only if that test and the outrank test both hold {src:scripts/search/eval_rag.py:72-73}. A failure is labelled `HALLUCINATION_RISK` for a `critical` question and `MISS` otherwise {src:scripts/search/eval_rag.py:74}. So a failed outrank check on a critical question is also reported as a risk, not only a missing file.

**Summary.** `hit_rate` counts every question whose rank test holds, including `expect_none` ones, over all questions {src:scripts/search/eval_rag.py:96-99} {src:scripts/search/eval_rag.py:102}; it ignores the outrank test, so it can be higher than the pass count {src:scripts/search/eval_rag.py:98}. `hit_at_1` and `mrr` use only the non-`expect_none` questions {src:scripts/search/eval_rag.py:97} {src:scripts/search/eval_rag.py:103-104}. It also counts critical misses and outrank failures {src:scripts/search/eval_rag.py:106-107}. With no questions the hit rate is 0.0 {src:scripts/search/eval_rag.py:102}.

**Command line.** Options: `--golden` (default from the environment variable) {src:scripts/search/eval_rag.py:122}, `--top-k 3` {src:scripts/search/eval_rag.py:123}, `--min-hit-rate 0.8` {src:scripts/search/eval_rag.py:124}, `--json` {src:scripts/search/eval_rag.py:125}. With none of the three sources, the fixed place is tried as described above {src:scripts/search/eval_rag.py:127-137}. `NotSetUp` or `ImportError` during the run prints `not set up` and exits 2 {src:scripts/search/eval_rag.py:141-143}. The exit is 0 only when the hit rate meets the minimum, there are no critical misses and no outrank failures {src:scripts/search/eval_rag.py:149-150}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Pick["Pick question file"] --> Cases["Question file"]
  Cases --> Loop["Run each question"]
  Loop --> Fetch["Ask the search"]
  Fetch --> Floor["Drop weak scores"]
  Floor --> Rank["Find expected rank"]
  Rank --> Out["Check outranking"]
  Out --> Verdict["Pass or miss"]
  Verdict --> Sum["Hit rate and MRR"]
  Sum --> Code["Exit code"]
```

## Diagram: function level (L3, optional)

```mermaid
flowchart TD
  Start["Question row"] --> Exp{"Expect nothing?"}
  Exp -- yes --> Zero["Pass if no results"]
  Exp -- no --> Rk["Pass if rank in range"]
  Zero --> Ou{"Outrank holds?"}
  Rk --> Ou
  Ou -- no --> Cr{"Critical?"}
  Ou -- yes --> Ok["Pass"]
  Cr -- yes --> Risk["Hallucination risk"]
  Cr -- no --> Miss["Miss"]
```

## Notes

**Code versus its own description.**
- The header says the exit is 0 "when the hit rate meets --min-hit-rate and no critical question missed" {src:scripts/search/eval_rag.py:16}. The code also requires zero outrank failures {src:scripts/search/eval_rag.py:149}. A run with a good hit rate and one outrank failure exits 1.
- The header says a `critical` miss is flagged {src:scripts/search/eval_rag.py:15}. The code applies the flag to any failure of a critical question, including an outrank failure {src:scripts/search/eval_rag.py:72-74}.
- The header says retrieval is injectable {src:scripts/search/eval_rag.py:9}. That is true for `evaluate` {src:scripts/search/eval_rag.py:77-78} but the command line never passes a replacement {src:scripts/search/eval_rag.py:140}.
- The header says exit 2 means "not set up" {src:scripts/search/eval_rag.py:16}. Exit 2 also covers a missing question file, which prints a different message to standard error {src:scripts/search/eval_rag.py:133-136}.

**Behavior worth knowing.**
- A result list is never longer than 5 {src:scripts/search/eval_rag.py:44}, so `--top-k` above 5 behaves like 5.
- File keys in `expected` must equal the router's `file` value exactly {src:scripts/search/eval_rag.py:54-56}.
- A malformed question row (no `id` or `question`) or a bad JSON file is not caught and ends in a traceback {src:scripts/search/eval_rag.py:81} {src:scripts/search/eval_rag.py:138}.
- `ImportError` is reported as `not set up` {src:scripts/search/eval_rag.py:141-143}.
- The fixed question place is checked only when neither `--golden` nor the variable is set; an empty variable counts as unset {src:scripts/search/eval_rag.py:122} {src:scripts/search/eval_rag.py:127}.
- The question text is embedded and searched on the local machine; this file makes no network call.

**Unchecked inputs.** The `--golden` path (or the environment variable) is read as given {src:scripts/search/eval_rag.py:138}. The fixed path is built from the state folder with no further check {src:scripts/search/eval_rag.py:50}. The question text goes to the embedder and the index with no check {src:scripts/search/eval_rag.py:81}. No input reaches a shell command or network address.

**Shared files.** This file writes no file. With `--json` it prints rows to standard output {src:scripts/search/eval_rag.py:145}.
