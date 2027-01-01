---
doc_type: python
catalog_type: code_doc
doc_role: python
indexable: true
indexed: null
repo: "tollgate"
source_file: "hooks/session-start-record.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
entry_point: "main"
requires: [python3]
tags: [hooks, session-start, close]
links: []
---

## Purpose

A SessionStart hook that records, with no output, what the close needs later: when the session started, the dead link count at the start, and the open cost line. It replaces the parts of `/tg-start` the close depended on.

## Dependencies

`scripts/close/session_record.py`, `scripts/close/health_baseline.py`, `scripts/core/session_cost.py`, `scripts/search/vault_health.py` (standard library only, no search model). Tests: `tests/hooks/test_session_start_record.py`.

## Behavior

Reads one JSON object from stdin (`session_id`, `cwd`). It drops an id that does not match `^[A-Za-z0-9_-]{1,64}$`. Then in order: writes the session record (first write wins, so a `resume` keeps the old baseline), appends one `export TG_SESSION_ID='<id>'` line to `CLAUDE_ENV_FILE` when set (a failed write there is skipped, so the cost start and the link count still run), changes into `cwd`, adds the open cost stub, starts the dead link count in a detached child, and deletes record files older than 30 days. Each step is guarded so a failure skips only that step.

Silence: stdout and stderr are pointed at `/dev/null` before anything else, no JSON is ever printed, and the process ends with `os._exit(0)`, so the exit code is 0 on every path. No `onFailure` is set in `settings.json`.

Options for tests: `--foreground` counts in the same process; `--count ID` is the child mode.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  A["SessionStart payload on stdin"] --> B{"Valid session id?"}
  B -- no --> Z["Exit 0, nothing written"]
  B -- yes --> C["Write session record"]
  C --> D["Append TG_SESSION_ID to env file"]
  D --> E["Add cost start stub"]
  E --> F["Start dead link count in child"]
  F --> G["Prune old records"]
  G --> Z2["Exit 0"]
```

Tests also pin the silence: a child run replaces `session_cost.run_start` with a function that writes to stdout and stderr (raw file descriptors and Python streams) and the hook output must stay empty; two mutant copies of the hook, each missing one `os.dup2` line, must be audible.
