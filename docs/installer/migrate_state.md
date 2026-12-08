---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "installer/migrate_state.py"
status: ACTIVE
last_updated: 2026-12-08
scores: []
language: "python"
imports: [argparse, filecmp, json, os, re, shutil, sys, tempfile, dataclasses, pathlib, typing]
exports: [migrate, merge_memory, find_legacy_code, memory_sources, verify, slug, main]
tags: [installer, state]
links: []
---

## Purpose

One time copy of an older install's state into the state folder, `<base>/tollgate-state`. It copies, never moves and never overwrites, so the older Tollgate keeps working. When every source file has a copy, it writes the marker `config/layout-version`. {src:installer/migrate_state.py:4-6}

## Dependencies

**Depends on.** Standard library only. {src:installer/migrate_state.py:36-46}

**Used by.** Product code: `install.sh` runs `migrate` once, when the marker is missing, and `merge-memory` for a real memory folder found at a link path. {src:install.sh:441-470} {src:install.sh:1582-1584} Tests: `tests/installer/test_migrate_state.py` and `tests/installer/test_migrate_state.sh`. Page for the installer as a whole: [install](../install.md) (see Moved from).

## Behavior

**Rule for every copy.** A same-name file with the same bytes is skipped. A different file is copied as `<stem>.from-legacy<suffix>` and listed under `conflicts` in the report. {src:installer/migrate_state.py:16-20}

**`migrate`** takes the state root, the home folder, the vault, the new code folder, the two model names and an optional old code folder. It runs these steps. {src:installer/migrate_state.py:389-417}
1. The old config folder goes to `<state>/config/`.
2. The old saved-answers file goes to `<state>/config/tollgate-config` when absent. The values of `TOLLGATE_PATHS`, `TOLLGATE_CONNECTORS` and `TOLLGATE_HOME` are then rewritten to the new places. Only lines pointing into the old config folder, or at the old code folder, change.
3. In `paths.yaml`, any value under the old shared folder is rewritten to the same name under the state folder.
4. The old state folder, except its `venv`, goes to `<state>/`. The old `index`, `cache` and `logs` go to `<state>/index`, `<state>/cache` and `<state>/logs`.
5. Memory sources go to `<state>/memory/`: the `memory` folder of the old code folder, each real memory folder of the Claude project folders for the old code folder and the vault, and each real folder given with `--extra-memory` (repeatable; the installer passes the `memory` folder of each `backups/legacy-code-*` and of the folder the run started from). `MEMORY.md` is merged: lines missing from the target are appended in order.
6. The two embedding models go from the Hugging Face cache to `<state>/cache/models/`. A name without `/` gets the `sentence-transformers` organization.
7. Every source file must have a copy under its name or its conflict name. On success it writes `config/layout-version` with `2`. On failure it returns 1 and writes no marker.

The old code folder comes from `--legacy-code`, else from `TOLLGATE_HOME` in the old config, else from `settings.json`. If none is found, its steps are skipped. {src:installer/migrate_state.py:244-250}

**`merge-memory`** copies one more memory folder into `<state>/memory` under the same rules and writes no marker. {src:installer/migrate_state.py:419-440}

**Output.** A JSON report with `ok`, `copied`, `skipped`, `conflicts`, `missing`, `failed` and `legacy_code_found`. It holds names and counts only. File contents are read only to compare bytes, to merge `MEMORY.md` lines and to read `KEY=` config lines. {src:installer/migrate_state.py:21-24} {src:installer/migrate_state.py:403-411}

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Start["install.sh, marker missing"] --> Cfg["Copy config files"]
  Cfg --> Rw["Rewrite paths in the copied config"]
  Rw --> St["Copy state, index, cache, logs"]
  St --> Mem["Copy and merge memory"]
  Mem --> Mod["Copy embedding models"]
  Mod --> Ver{"Every source file has a copy?"}
  Ver -->|yes| Mark["Write layout-version"]
  Ver -->|no| Fail["Return 1, no marker, run stops"]
```

## Diagram: function level (L3, optional)

None: the steps are drawn above.

## Notes

- **Old places are never changed.** The installer lists them at the end as safe to delete. {src:install.sh:2367-2400}
- **The old search environment is not copied.** The installer builds a new one in `<state>/venv`. {src:installer/migrate_state.py:12}
- **Without the marker, nothing is wired.** Memory links are made only when `layout-version` exists. {src:install.sh:1572}
- **The plan text says where memory goes.** Before migration the installer prints that memory files are copied once into the state folder's memory folder and the originals stay where they are. {src:install.sh:1106}
