---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/tracker_close.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [argparse, importlib, re, sys, pathlib, _common, close_rules, status_words, core.paths, connectors.tracker]
exports: [decide_mode, build_draft, run, main]
tags: []
links: []
---

## Purpose

The tracker step of a ticket close. It syncs the closed ticket to its tracker only when both stored rules for the prefix (`tracker_comment` and `tracker_status`) are `auto`. In every other case it prints a copy and paste draft and one report line. TG-20 `tracker sync` is one verb that moves the status and posts the comment together, so the two rules cannot be split: a mix of `auto` and `draft` gives the draft.

## Usage

```
tracker_close.py KEY [--outcome TEXT] [--old WORD]
```

Run through `tg-close-tool tracker_close`. Exit 0 for every valid key, 2 for bad arguments. No Python traceback is printed.

## Behavior

1. `decide_mode(prefix)` reads the two rules through `close_rules`. Only `auto` plus `auto` gives `auto`. A corrupt rules file counts as no rule.
2. A rule with no stored value prints `no rule stored: tg-close-tool close_rules set PREFIX KEY auto`.
3. The draft is `Status: <old> to <WORD> (board: <name>)`, the outcome sentence and the first lines of Current state. The board name comes from `status_words.word_to_board` (the route's own name first, then the defaults). The draft is scanned with `outbound_scan.scan_outbound` before it prints. A hit prints `draft withheld: <label>` and no text.
4. In `auto` mode the script checks the route (a `local` route gives the draft), scans the text, then runs `connectors.tracker.cli.main(["sync", KEY, "--live"])` in process. The tracker is imported inside the function. Exit 0 prints `tracker: posted | KEY | <sync summary line>`.
5. A non zero exit, an exception, an import error, an unregistered tracker, a local route or a scan hit prints the draft and `tracker: draft instead (<reason>)`.

The `draft` path makes no call into the tracker beyond the pure routes lookup. The TG-20 ledger makes a repeat sync a no-op.

The argument parser has abbreviations off (`allow_abbrev=False`): an abbreviated option such as `--wor` exits 2. Test: `tests/scripts/close/test_abbreviations.py`.
