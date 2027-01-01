---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/session_log.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [re, sys, pathlib, _common, core.paths]
exports: [cap_entries, add_entry, split_log, main]
tags: []
links: []
---

## Purpose

Adds an entry to the session log in the landing folder and keeps the newest 20 entries. The same entry twice changes nothing. An entry with the same header and a new body replaces the old one in place.

## Usage

```
session_log.py append --entry-file FILE
session_log.py cap
```

An entry starts at a `## YYYY-MM-DD` line. Output is `log appended`, `log replaced`, `log unchanged`, `log capped` or `log bad entry`. The file is rewritten with a temp file plus replace.

## Tests

`tests/scripts/close/test_session_log.py`.
