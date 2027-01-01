---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/retire.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [argparse, os, subprocess, sys, pathlib]
exports: [main]
tags: []
links: []
---

## Purpose

Lets the close retire a ticket's session logs through the one dispatcher, so one permission rule covers every close step. It parses the five options itself with abbreviations off (`--tr` is a usage error, exit 2), so the check sees exactly the values the retire script gets. Its only check: every `--tree` (also the `--tree=PATH` form) must resolve, symlinks included, to a folder strictly inside the vault. Otherwise it prints `refused: tree is outside the vault` and exits 2 before anything moves.

## Usage

```
retire.py --ticket KEY --terminal-status "WORD DATE" --close-date DATE --outcome-sentence TEXT --tree PATH [--tree PATH]
```

Run through `tg-close-tool retire`. The five arguments go on, written with their full names, to `scripts/state/retire_session_logs.py`, and its output and exit code come back. That script moves `*-session-*.md` files into an `archive` folder and writes one archive summary.

## Tests

`tests/scripts/close/test_dispatch.py`: the route moves one log, prints the retire line, returns exit 2 for missing arguments, and refuses trees outside the vault (a plain folder, the vault itself, a symlink into the vault, a `..` path). `tests/scripts/close/test_abbreviations.py`: `--tr`, `--tre` (both forms) and `--tick` exit 2 and move nothing.
