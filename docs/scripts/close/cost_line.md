---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/cost_line.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [glob, os, subprocess, sys, datetime, pathlib, _common]
exports: [fresh_line, find_transcript, run_cost, build_line, main]
tags: []
links: []
---

## Purpose

Prints the session's cost line for the close, and never a stale one. `session_cost.py` prints a saved line again when the session was closed before, and picks the newest file when it is not told which. This wrapper fixes both for the close.

## Usage

```
cost_line.py [--tasks TEXT]
```

Run through `tg-close-tool cost_line`. It reads `TG_SESSION_ID`, finds `$CLAUDE_CONFIG_DIR/projects/*/<id>.jsonl`, runs `session_cost.py --mode close --session-file <that file>`, and prints the first line. If the first field (the date) is not today, or anything is missing or fails, it prints `Cost: not tracked`. A today line is printed unchanged. Exit 0.

## Tests

`tests/scripts/close/test_scratch_cost.py`: stale, today and garbage lines, no session id, the transcript is picked by id, the real `session_cost.py` end to end, a failing cost script.
