---
doc_type: shell
catalog_type: code_doc
doc_role: shell
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/worktree_sweep.sh"
status: ACTIVE
last_updated: 2026-12-31
scores: []
entry_point: "main"
requires: [bash, git, gh, python3]
tags: []
links: []
update_needed: 2026-12-31
---

## Purpose

Cleans up finished git worktrees at the end of a ticket. It looks at every folder directly under the worktrees root and removes only the ones whose work is proven done. A dry run is the default; nothing is removed without `--apply`.

## Usage

```
worktree_sweep.sh                 dry run, one REMOVE or KEEP line per worktree
worktree_sweep.sh --apply         remove the REMOVE ones, then delete their branch with branch -d
worktree_sweep.sh --root DIR      sweep DIR instead of the configured worktrees root
worktree_sweep.sh --ticket KEY    only worktrees whose branch is KEY or starts with KEY/, or whose folder name is KEY or has KEY as a whole dash separated part (TG-2 never matches TG-21)
```

Exit 0 when done, 2 for an unknown option or a root that is missing or not configured.

## The checks

A worktree is removed only when all five pass, in this order:

1. The branch has a merged pull request (`gh pr list --state merged --head <branch>`). A failed lookup keeps the worktree. This is what protects a fresh branch with no commits, which git alone would call merged.
2. After one `git fetch origin <base>` per repo, the branch tip is an ancestor of `origin/<base>`. The base is the first of `TOLLGATE_PROTECTED_BRANCHES` (default `main master`, commas allowed) that exists on the remote. A stale local main plays no part.
3. `git status --porcelain` in the worktree is empty.
4. `git status --porcelain --ignored` shows no ignored entries, except real folders named in the constant `REGENERABLE` (`__pycache__`, `.pytest_cache`, `.mypy_cache`, `.ruff_cache`), which are rebuilt on demand and do not block removal. Env files, local notes and other build output sit in the other ignored entries, and a plain `git worktree remove` would delete them, so a worktree with any is kept: `KEEP ... (ignored files)`. A link named like a cache folder counts as an other ignored entry. Git removes the cache folders with the worktree and never follows a link (checked: no `--force` is needed).
5. The worktree is not the one holding the caller's current directory (or a folder inside it). Removing it would pull the floor from under the session: `KEEP ... (current worktree)`.

A symlink inside the sweep root is kept (`KEEP ... (symlink)`) and never followed. A folder that is not a git worktree, and a detached head, are always kept. With no remote base branch the worktree is kept. Removal uses plain `git worktree remove` and `git branch -d`, never `--force` or `branch -D`. If git refuses a removal the line becomes `KEEP ... (git worktree remove refused)` and the sweep goes on.

## Root lookup

With no `--root` the script asks `core.paths.worktree_root()`. `worktrees` is not in `NAMES`, so `tg_path` cannot print it. Output is plain labelled lines and a count summary.

## Hooks

The close runs the sweep as one script command, so `guard_worktree_remove.sh` (which reads only the command text for `git worktree remove`) and the code folder guard do not see a removal and do not block it. `tests/hooks/test_sweep_not_blocked.py` pins this.

## Tests

`tests/scripts/close/test_worktree_sweep.py` builds the six fixtures (merged and clean, merged but dirty, unmerged, detached head, merged but not pushed, fresh branch with no pull request) in a scratch repo with a bare origin and a fake `gh`. Two more cases add a seventh merged and clean worktree: one with an ignored file (kept, file still on disk) and one swept from inside itself and from a subfolder (kept). Further cases: a worktree with only cache folders is removed, a cache folder next to an env style ignored file is kept whole, a link named `__pycache__` pointing outside is kept and its target untouched, a link inside a cache folder is not followed, `--ticket TG-2` skips `TG-21` (folder and branch forms), and a symlink in the root is kept.
