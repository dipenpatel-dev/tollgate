---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/trajectory_sweep.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [datetime, os, re, secrets, subprocess, sys, time, pathlib, _common, core.paths]
exports: [short_id, finished, main]
tags: []
links: []
---

## Purpose

Gives each session its own trajectory file name so two sessions never write the same file, and lists other sessions' finished trajectory files that git shows as uncommitted, so the close can commit them.

## Usage

```
trajectory_sweep.py name --skill session|ticket [--key KEY] [--session ID] [--day YYYY-MM-DD]
trajectory_sweep.py finished [--min-age SECONDS] [--session ID]
```

`name` prints `<trajectories>/YYYY-MM-DD-<skill>-<id8>.md`, where id8 is the first eight characters of the session id (`--session` or `TG_SESSION_ID`), else six random hex digits. `finished` prints vault relative paths of regular, non symlink files that are changed in git, not this session's, and at least `FINISHED_AFTER_SECONDS` (one hour) old. With vault mode `none` it prints nothing. Git runs with every `GIT_*` variable removed and literal pathspecs, like `vault_commit`.

## Tests

`tests/scripts/close/test_trajectory_sweep.py`.
