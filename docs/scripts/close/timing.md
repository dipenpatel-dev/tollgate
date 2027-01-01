---
doc_type: reference
catalog_type: code_doc
doc_role: reference
indexable: true
indexed: null
repo: "tollgate"
source_file: "tests/scripts/close/test_full_close.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
tags: []
links: []
---

## Purpose

The measured time of each close tool call in the scripted full close test, plus the wall time of the two closes. The test prints this table every run.

## What was measured

`tests/scripts/close/test_full_close.py` drives the same tool calls, in the same order, as `commands/tg-close.md`, on a fake vault (its own git repo with a fake bare remote), a fake `gh` and a fake tracker adapter. The model written text is stubbed, so the numbers below are the script time only. The time the model spends writing the review, log entry, memory and trajectory text is not in them.

Machine: the local macOS run (Darwin 25.6.0, Python 3.12.7, fake vault of a few files). Run on 2026-12-31. A bigger vault, a real `gh` call over the network and a real tracker call will be slower, so the numbers do not confirm the 60 and 90 second targets. Those stay unconfirmed until the first real close.

## Session close (seconds)

| Call | Seconds |
|---|---|
| close_evidence | 0.297 |
| cost_line | 0.082 |
| trajectory_sweep | 0.083 |
| session_log | 0.076 |
| capture_turns | 0.087 |
| close_scan | 0.120 |
| vault_commit | 0.552 |
| Total wall | 1.357 |

Target: under 60 seconds (the test asserts this).

## Ticket close (seconds)

| Call | Seconds |
|---|---|
| close_evidence | 0.251 |
| cost_line | 0.080 |
| trajectory_sweep | 0.089 |
| session_log | 0.081 |
| capture_turns | 0.081 |
| state_close | 0.099 |
| tracker_close (fake adapter, in process) | 0.062 |
| retire | 0.103 |
| health_baseline check | 0.087 |
| final_state check, stamp, verify | 0.086, 0.089, 0.104 |
| worktree_sweep | 0.052 |
| scratch_cleanup | 0.091 |
| close_scan | 0.116 |
| vault_commit (commit and push) | 0.835 |
| close_outcome | 0.111 |
| Total wall | 2.624 |

Target: under 90 seconds (the test asserts this). No single call came near the 5 second limit set in the design.

## Tests

`tests/scripts/close/test_full_close.py`.
