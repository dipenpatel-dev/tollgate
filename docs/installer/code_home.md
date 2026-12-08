---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "installer/code_home.py"
status: ACTIVE
last_updated: 2026-12-08
scores: []
language: "python"
imports: [argparse, os, shutil, sys, time, pathlib, typing]
exports: [stage, swap, rollback, main]
tags: [installer, code-home]
links: []
---

## Purpose

Gives Tollgate one fixed code folder, `<base>/tollgate-dotfiles`. The installer calls this script to copy the code there, to keep the previous copy for a rollback, and to put the previous copy back. {src:installer/code_home.py:4-5}

## Dependencies

**Depends on.** Standard library only: `argparse`, `os`, `shutil`, `sys`, `time`, `pathlib`, `typing`. {src:installer/code_home.py:25-32}

**Used by.** Product code: `install.sh` runs `stage` and `swap` when it is started from a folder other than the code folder, and `rollback` for `--rollback`. {src:install.sh:405-437} Tests: `tests/installer/test_code_home.py` and `tests/installer/test_code_home.sh`. Page for the installer as a whole: [install](../install.md).

## Behavior

Code from the new layout is recognized by the file `installer/code_home.py` inside it. Older code lacks it. {src:installer/code_home.py:16} {src:installer/code_home.py:62-63}

Each command prints one line and returns an exit code. {src:installer/code_home.py:22-23}

**`stage(src, dest)`** copies `src` to `<dest>.new`, so the final rename stays on one disk. It removes an old `.new` first. The top level of `src` drops `.git` and `memory`. Every level drops `__pycache__` and `.DS_Store`. Links are copied as links. {src:installer/code_home.py:38-41} {src:installer/code_home.py:66-74} {src:installer/code_home.py:110-124} It then checks that every file and link has a copy of the same size. On any failure it deletes the `.new` folder and returns 1. {src:installer/code_home.py:77-107}

**`swap(dest, backups)`** needs the staged folder. It makes the `backups` folder, then moves the old `dest` aside, then renames `<dest>.new` to `dest`. {src:installer/code_home.py:152-170}
- When the old `dest` holds the new-layout marker, it becomes `backups/code/previous`. The old `previous` is set aside first and deleted only after the move worked, so there is always a rollback copy. {src:installer/code_home.py:127-149}
- When the old `dest` lacks the marker, it becomes `backups/legacy-code-<time>`. A legacy copy is never used for a rollback.
- When `dest` is missing (a first install, or a run stopped between the two renames), nothing is moved.
- When the final rename fails, the old folder is renamed back and the command returns 1.

**`rollback(dest, backups)`** needs `backups/code/previous` to hold the marker. Without it, it prints `no backup from the new layout; nothing changed` and returns 3. It refuses a `dest` that is a link or holds `.git`, and returns 1. Otherwise it renames `dest` to `backups/code/rolled-back-<time>`, renames `previous` to `dest`, then renames the rolled back folder to `previous`. A second rollback therefore goes forward again. State is not touched. {src:installer/code_home.py:173-206}

**Command line.** `code_home.py stage --src S --dest D`, `swap --dest D --backups B`, `rollback --dest D --backups B`. {src:installer/code_home.py:209-228}

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Start["install.sh started from another folder"] --> Stage["stage: copy to dest.new and check sizes"]
  Stage -->|fail| Stop["Delete dest.new, exit 1"]
  Stage -->|ok| Swap["swap"]
  Swap --> Old{"Old dest has the marker?"}
  Old -->|yes| Prev["Old dest becomes backups/code/previous"]
  Old -->|no| Legacy["Old dest becomes backups/legacy-code"]
  Old -->|missing| None["Nothing moved"]
  Prev --> Rename["dest.new becomes dest"]
  Legacy --> Rename
  None --> Rename
  Rename --> Run["install.sh runs again from dest"]
  Back["--rollback"] --> RB["rollback: dest and previous trade places"]
  RB --> Run
```

## Diagram: function level (L3, optional)

None: no function has branching that the signature does not show.

## Notes

- **A git clone or a link at `dest` is never replaced.** `install.sh` checks this before it calls `stage`, and `rollback` checks it again. {src:install.sh:422-430} {src:installer/code_home.py:177-178}
- **Only sizes are compared.** `stage` does not compare file bytes. A copy with the right size and wrong content would pass. {src:installer/code_home.py:90-97}
- **A run stopped between the two renames** leaves no `dest`. The next run finds `dest` missing, moves nothing, and renames `.new` into place. {src:installer/code_home.py:127-129}
- **No lock.** Two installers at once could trade places with the same folder.
- The old `previous` is replaced on every update, so only one earlier copy is kept.
