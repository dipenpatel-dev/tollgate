---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/scratch_cleanup.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [os, re, shutil, sys, dataclasses, pathlib, _common, session_record, core.paths]
exports: [decide, folder_birth, session_start, evaluate, remove, run, main]
tags: []
links: []
---

## Purpose

Clears scratch folders at the end of a ticket close. A folder is deleted only when all three hold: this session built it, the ticket is terminal, and the ticket's state file does not name the folder (by full path or by folder name). Anything else is kept with a reason.

## Usage

```
scratch_cleanup.py KEY [--apply]
```

Run through `tg-close-tool scratch_cleanup`. It prints one line per folder in the scratch root: `DELETE name` or `KEEP name (reason)`. Without `--apply` nothing is deleted (a dry run); the close always passes `--apply`. Exit 0 done, 2 bad arguments or no `scratch` line in the paths file.

## The rules

1. Session start comes from the record of `TG_SESSION_ID`. No id, no record, or a record from a different folder means `session start unknown`, and nothing is deleted. The same holds when the current folder no longer exists (the sweep just removed it): every folder prints `KEEP ... (session start unknown)` and the exit code is 0.
2. Built this session: the birth time is after the session start (the oldest modified time of the folder and its files where the platform has no birth time), and no file inside has a modified time older than the start. The second part is the same on macOS and Linux. At most 5000 entries are looked at; more means keep.
3. Terminal: the state file front matter has a non empty `terminal_status`. A missing file counts as not terminal.
4. Symlinks, plain files and anything whose real path is outside the scratch root are kept. Delete is `shutil.rmtree` on a real folder only, checked again just before. A failure on one folder prints `KEEP name (error)` and the run goes on.

## Known limit

The scratch root can be shared. A folder that a parallel session builds in it after this session started, and that the state file does not cite, meets all three delete conditions and is deleted. Accepted by the owner on 2026-12-31 because narrowing it needs a design change. Keep work that another session needs inside a folder the state file names.

## Tests

`tests/scripts/close/test_scratch_cost.py`: the four folder case, cited by name and by full path, not terminal, unknown start, record from another folder, symlink, path escape, per folder error, birth time fallback, real folders with real file times (old folder with new files kept, old file in a new folder kept, new folder deleted), a removed current folder.
