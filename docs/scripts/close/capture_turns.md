---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/capture_turns.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [datetime, hashlib, json, re, sys, pathlib, _common, core.paths, phi_guard]
exports: [capture, Counts, main]
tags: []
links: []
---

## Purpose

Writes the session turns to the daily conversation file. A turn with PHI or with no text is dropped whole and counted. A turn already in the file is skipped, so a rerun adds nothing. It prints counts only.

## Usage

```
capture_turns.py [--day YYYY-MM-DD] < turns.json
```

Stdin is a JSON list of `role` and `text` objects. The folder comes from the path loader key `conversations`. A missing folder prints `capture folder missing, nothing written` and exits 0. Output is `kept=N dropped=M`, then `wrote <vault relative file>` when N is above 0 (the close scans and commits that file), plus `duplicate=K` when K is above 0. Running totals go to `<state>/close/capture-counter.json`. Exit 1 on bad JSON (nothing echoed), 2 when not set up.

## Tests

`tests/scripts/close/test_capture.py`.
