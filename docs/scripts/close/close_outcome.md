---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/close_outcome.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [os, sys, pathlib, dataclasses, gate_rules, health_baseline, state_close, _common, core.paths, status_words]
exports: [Result, check_status, check_shipped, check_logs, check_links, run_checks, main]
tags: []
links: []
---

## Purpose

Runs the four outcome checks after a ticket close and prints one pass or fail line for each. It reads files and writes nothing. It never prints file text.

## Usage

```
close_outcome.py KEY
```

Run through `tg-close-tool close_outcome`. The session id comes from `TG_SESSION_ID`. Exit 0 when all four pass, 1 when any fails, 2 when the ticket folder is missing, the arguments are wrong or the vault is not set up.

## The four checks

1. Status: front matter `status` and `terminal_status` are set, the first word of `terminal_status` equals `status` and is a terminal word, and the body `Status:` line gives the same word.
2. Shipped record: `shipped/KEY-shipped.md` in the ticket folder exists, is not empty and holds a `## What shipped` heading.
3. Session logs: no `*-session-*.md` directly in the ticket folder or in the specs tree of the ticket. Archived logs do not count.
4. Dead links: `health_baseline.check` for the session. No session id, no record or a null count gives `fail 4 no baseline`. A higher count gives `fail 4 dead links rose from 5 to 7`.

An exception inside one check becomes that check's fail line with the exception class name only.

## Output

```
pass 1 status set
pass 2 shipped record found
pass 3 no live session logs
pass 4 dead links 5 to 5
```

## Tests

`tests/scripts/close/test_close_outcome.py`: a clean fixture, one fixture per check that breaks only that check, and the missing folder and bad argument cases.
