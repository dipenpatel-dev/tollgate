---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/_common.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [os, re, sys, pathlib, core.paths]
exports: [emit, state_dir, valid_session_id, write_atomic]
tags: []
links: []
---

## Purpose

Small helpers shared by the close scripts, so each script does these four things the same way. It is not a tool and has no command line.

## Functions

- `emit(line)`: the one place a close script prints a line.
- `state_dir()`: the `close` folder inside the state folder. Raises `NotSetUp` when there is no state folder. Page: [[paths]].
- `valid_session_id(text)`: true for 1 to 64 letters, digits, underscore or hyphen. Anything else, including a path, is false.
- `write_atomic(path, text)`: writes a temp file in the same folder, then `os.replace`, creating the folder first. A reader never sees half a file.

## Tests

`tests/scripts/close/test_session_record.py`.
