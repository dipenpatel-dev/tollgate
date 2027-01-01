---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/health_baseline.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [os, sys, pathlib, _common, session_record, core.paths, vault_health]
exports: [count_dead_links, record, check, main]
tags: []
links: []
---

## Purpose

Keeps the dead link baseline for a session. The session start hook records the count at the start. The close compares the current count with it, and the check fails when the count rose.

## Usage

```
health_baseline.py record [--session ID]
health_baseline.py check [--session ID]
```

Run through `tg-close-tool health_baseline`. The id comes from `TG_SESSION_ID` unless `--session` is given. `check` prints `ok dead links 5 to 5`, `fail dead links rose from 5 to 7` or `fail no baseline`. A missing record, a null count, or a record whose folder differs from the current folder all give `no baseline`. Exit 0 pass, 1 fail, 2 bad arguments or not set up.

## How it counts

`count_dead_links()` runs `vault_health.check_dead_links()` and returns `total_missing`. It returns nothing when the vault is missing or the scan fails. No search model is loaded.

## Tests

`tests/hooks/test_session_start_record.py` (check and record) and `tests/scripts/close/` for the dispatcher.
