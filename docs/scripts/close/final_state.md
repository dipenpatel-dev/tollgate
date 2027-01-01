---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/final_state.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [datetime, os, re, subprocess, sys, pathlib, _common, core.paths, state_file_io]
exports: [has_final_state, stamp, add_open_findings, run_chart_check, finding_labels, main]
tags: []
links: []
---

## Purpose

Looks after the `## Final state` section of a ticket state file during a ticket close. It checks the section exists, stamps the commit the charts were written against, and runs the chart check at most twice.

## Usage

```
final_state.py KEY check
final_state.py KEY stamp [--date YYYY-MM-DD]
final_state.py KEY verify
```

Run through `tg-close-tool final_state`. Exit 0 done, 1 section missing or findings to fix, 2 bad arguments, not set up or no state file.

- `check` prints `final state: present` or `final state: missing`.
- `stamp` adds `Written against commit <sha> of <repo> on <date>.` once, at the end of the section. The short sha comes from the repo named in the state front matter `repo`, under the configured repos folder. When it cannot be found the line says `commit unknown`. A second call changes nothing.
- `verify` runs `scripts/chart/chart_check --role diagram-analyst --ticket KEY --require-chart <state file>`.

## The two run limit

Clean on the first run: done. Findings on the first run: exit 1 with the findings, the command fixes the charts and calls `verify` once more. Findings left after the second run are added under the section as `Open chart findings: <labels>` (chart number, line and the checker's fixed reason text, never document text) and the script exits 0. The count is kept in `<state>/close/sessions/<session id>-charts.count` (the ticket key when there is no session id), so a third call does not run the checker.

If no `## Final state` exists, the first `verify` exits 1 so the command writes it; the next prints `no charts written` and exits 0.

A checker that exits 2, cannot be started or times out prints `chart check unavailable` and exits 0. The close continues. The environment variable `TOLLGATE_CHART_CHECK` names another checker program (the tests use it).

## How it writes

Both writes read the state file under the state file lock and replace the whole file through a temp file. The front matter is never changed. Both lines go at the end of the Final state section.

## Tests

`tests/scripts/close/test_final_state.py`: heading detection (not inside a code fence), stamp once, a real commit sha, unknown repo, the unfixed finding case with the real checker (two runs, finding recorded, exit 0), a fake checker exit 2, a missing checker, a third call that does not run the checker, and separate counts per session.
