---
doc_type: shell
catalog_type: code_doc
doc_role: shell
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/tg-close-tool"
status: ACTIVE
last_updated: 2026-12-31
scores: []
entry_point: "main"
requires: [bash, python3]
tags: []
links: []
---

## Purpose

One fixed command that runs every close tool, so a single permission rule covers them all. It is the same pattern as `tg-search`.

## Usage

```
tg-close-tool <tool> [args...]
```

Arguments and input pass through unchanged and the tool's exit code is returned. The tool name must be on the fixed list in the script, match `^[a-z_]+$`, not start with an underscore, and be a file named `<tool>.py` or `<tool>.sh` in the same folder. Anything else, including a path, a name with a dot, or a listed tool whose file does not exist yet, exits 2 with a line on stderr. A `.sh` tool runs under `bash`. A `.py` tool runs under `$TOLLGATE_PYTHON`, else the state folder venv, else `python3`.

The `retire` route is a thin script, `scripts/close/retire.py`, that runs `scripts/state/retire_session_logs.py` with the same arguments and returns its exit code. The command uses it for step 15 so the whole close goes through one allow rule.

## Tests

`tests/scripts/close/test_dispatch.py`.
