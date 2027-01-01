---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/state_close.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [argparse, datetime, re, sys, pathlib, gate_rules, state_file_io, status_words, _common, core.paths]
exports: [apply, new_text, front_value, state_path, main]
tags: []
links: []
---

## Purpose

Writes the terminal status of a ticket into its state file, so the board, the tracker sync and the arch gate all read the same word.

## Usage

```
state_close.py KEY --terminal WORD --date YYYY-MM-DD
```

Run through `tg-close-tool state_close`. WORD is `SHIPPED`, `CLOSED` or `ABANDONED` (any case). The two older words `SUPERSEDED` and `CANCELLED` are read elsewhere but never written. Output is one line, never file text:

- `terminal written: WORD DATE` (exit 0)
- `terminal already set: WORD DATE` (exit 0, nothing written)
- `invalid terminal word`, `invalid date`, `bad status lines`, `bad front matter` (exit 1, nothing written)
- `no state file`, `not set up`, `bad ticket key` (exit 2)

## What it writes

In one atomic write (`state_file_io.write_state_atomic` under `locked_state`):

1. Front matter `status:` becomes the word.
2. Front matter `terminal_status:` becomes `WORD YYYY-MM-DD`. A missing key is added before the closing `---`; an empty, `null` or `~` value is replaced.
3. The body `Status:` line (the one the gate reads, outside code fences) becomes the bare word. When there is none, one is added after the first heading. Two different `Status:` lines are refused.

A ticket whose `terminal_status` is already set is left alone, so running it twice leaves a byte identical file. The check runs before the word is validated, so a recorded legacy word never turns a re run into `invalid terminal word`. Line endings are kept, including for an inserted `Status:` line.

## Tests

`tests/scripts/close/test_state_close.py`: the three places, byte identical second run, `ticket_state_check` and `gate_rules.read_status` accept the result, the arch gate rejects it, refusals write nothing.

The argument parser has abbreviations off (`allow_abbrev=False`): an abbreviated option such as `--wor` exits 2. Test: `tests/scripts/close/test_abbreviations.py`.
