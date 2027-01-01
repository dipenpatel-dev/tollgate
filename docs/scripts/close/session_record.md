---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/session_record.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [json, os, sys, time, pathlib, _common, core.paths]
exports: [read, write_new, set_dead_links, record_start, prune_old, main]
tags: []
links: []
---

## Purpose

Keeps one small record per session id: the folder the session started in and the start time. The close reads it to know when a session began. The first write wins, so a second start never changes the record.

## Usage

```
session_record.py read SESSION_ID
session_record.py write-new SESSION_ID CWD
```

Run through `tg-close-tool session_record`. Output is one label: `session found`, `session none`, `session created` or `session exists`. Exit 0 done, 1 not found or already there, 2 bad arguments or not set up.

## Functions added for the session start hook

`record_start(payload)` takes the SessionStart payload, creates the record and appends the `TG_SESSION_ID` export line to `CLAUDE_ENV_FILE` when that is set. A failed env file write is swallowed, so the caller still gets the id and goes on to the cost start and the link count. A bad id writes nothing. `set_dead_links(id, count)` stores the count and the date in an existing record (with `keep_existing` it leaves a stored count alone, which the hook uses so a resume keeps the first baseline). `prune_old()` deletes record files older than 30 days, only plain files named like a record. A new record holds `session_id`, `cwd`, `start_epoch` (also `started`), `start_iso`, `dead_links` and `dead_links_date`.

## How it writes

The record goes to `<state>/close/sessions/<id>.json`. The script writes a temp file and links it into place, which fails if the record exists, so two starts at once cannot overwrite each other. A bad id (not 1 to 64 letters, digits, underscore or hyphen) is refused before any path is built, so an id can never point outside the folder. `read` returns nothing for a missing, bad or non object file.

## Tests

`tests/scripts/close/test_session_record.py`: the id pattern, first write wins, no temp file left, a missing or corrupt file reads as none.
