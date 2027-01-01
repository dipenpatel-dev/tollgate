---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/close_evidence.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [argparse, json, re, subprocess, sys, dataclasses, pathlib, _common, state_close, status_words, core.paths]
exports: [decide, infer_key, merged_pr_found, main]
tags: []
links: []
---

## Purpose

Decides whether a close is a ticket close or only a session close, from evidence. Unclear evidence never produces a terminal word, so a session in the middle of a ticket is never marked finished by mistake.

## Usage

```
close_evidence.py [KEY] [--word ticket] [--cwd DIR]
```

Run through `tg-close-tool close_evidence`. With no KEY the script reads the branch name (`KEY/...`) in the folder. Output is one line:

```
ticket KEY terminal=WORD source=state|board
ticket KEY terminal=SHIPPED source=pr pr=NUMBER
ticket KEY terminal=unreadable choices=A,B
session reason=TEXT
```

Exit 0 when a line is printed, 2 when not set up or the arguments are bad.

## Evidence order, first match wins

1. The state file front matter `terminal_status` is set: its first word (a legacy word such as SUPERSEDED is replaced by CLOSED), `source=state`. A word that is not a terminal word is no evidence.
2. A merged pull request has a branch starting `KEY/` and a base branch in `TOLLGATE_PROTECTED_BRANCHES` (default `main master`, the variable `hooks/guard_worktree_remove.sh` reads) (`gh pr list --state merged --json headRefName,baseRefName,mergedAt,number`, 20 second limit): the shipped word, `source=pr`, with the pull request number. gh output that is not a list is a failed lookup.
3. The front matter `status` maps to a terminal word through the board map (`status_words.board_to_word`): `source=board`. An active or unmapped status continues.
4. The word `ticket` was given (`--word ticket`) and nothing above matched: `terminal=unreadable` with the board's own terminal choices, so the close asks once.
5. Otherwise a session close. A failed lookup (no `gh`, timeout, non zero exit, bad output) adds `lookup=failed` and never raises.

The script only reads. It writes no file. An unexpected failure prints `error NAME` and exits 2; the close treats that as a session close.

## Tests

`tests/scripts/close/test_evidence.py`: every step of the order, the failed lookups, a branch that only shares a prefix, the inferred key, bad arguments and a fake `gh` first on `PATH`.

The argument parser has abbreviations off (`allow_abbrev=False`): an abbreviated option such as `--wor` exits 2. Test: `tests/scripts/close/test_abbreviations.py`.
