---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/state/status_words.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [argparse, sys, dataclasses, pathlib, typing, core.paths, vault_query, connectors.tracker.routes, connectors.tracker.adapters, connectors.tracker.jira_fields]
exports: [TERMINAL_WORDS, LEGACY_TERMINAL, ACCEPTED_TERMINAL, Resolution, board_to_word, word_to_board, choices, main]
tags: []
links: []
---

## Purpose

The one place that names the terminal ticket words and translates statuses. A board status such as `Done` becomes an internal word, and an internal word becomes the tracker's own status name. `vault_query`, `backfill_session_logs` and `ticket_state_check` take their terminal word set from here, so the three can never disagree. It only reads.

## Dependencies

**Depends on.**
- `core.paths`: `get_path` and `NotSetUp`. Page: [[paths]].
- `vault_query`: the config and board mapping loaders and `resolve_prefix_and_status`. They are imported inside the functions, because `vault_query` imports the constants from this module.
- `connectors.tracker.routes`, `adapters` and `jira_fields`: the route lookup and the defaults table, the same two lookups in the same order as the tracker sync.
- Standard library: `argparse`, `sys`, `dataclasses`, `pathlib`, `typing`.

**Used by.** `vault_query.py`, `backfill_session_logs.py`, `ticket_state_check.py`, and the close dispatcher as `status_words`. Tests: `tests/scripts/state/test_status_words.py`.

## Behavior

**Words** (source: scripts/state/status_words.py). `TERMINAL_WORDS` holds the three words a close may write, the shipped, closed and abandoned words. `LEGACY_TERMINAL` maps the superseded word to the closed word and the cancelled word to the abandoned word. They are read only and nothing writes them. `ACCEPTED_TERMINAL` is the union of the three words and the two legacy keys.

**Command line.**
- `to-word PREFIX "Board Status" [--tickets-dir DIR]` prints `word=<WORD>` and exits 0, or prints `none reason=active|unmapped|no-mapping|bad-mapping` and exits 1.
- `to-board PREFIX WORD [--routes-file FILE]` prints `board=<name>` and exits 0, or prints `none` and exits 1.
- `choices PREFIX [--tickets-dir DIR] [--routes-file FILE]` prints one terminal status per line: the board's own terminal statuses, else the route's names for the three words, else the three words.
- Exit 2: the tickets or state folder is not set up (`not set up` on stderr), a bad subcommand, or a routes file that cannot be read (the error type only, never file text).

**Rules.** An empty status is `unmapped`. A prefix with no board mapping is `unmapped` with reason `no-mapping`, or `bad-mapping` when a mapping file in the folder cannot be parsed. A status the board map marks `UNRESOLVED`, or does not list, is `unmapped`. It never guesses.

## Diagram: module level

```mermaid
flowchart LR
  B["Board status"] --> TW["to-word"]
  M[("board-mappings")] --> TW
  TW --> W["Internal word"]
  W --> TB["to-board"]
  R[("tracker-routes")] --> TB
  D[("defaults")] --> TB
  TB --> N["Tracker status name"]
```

## Notes

- `vault_query board` keeps its output byte for byte (source: compared on the fixture vaults, 2026-12-31). The closed and abandoned sections print only when a ticket holds that word.
- `backfill_session_logs` now retires a ticket whose terminal word is a legacy one; before, it skipped it.
- `ticket_state_check` accepts a terminal `Status:` word, skips the spec, design and validation file checks for it, and adds `MISSING_TERMINAL` and `TERMINAL_MISMATCH`.
