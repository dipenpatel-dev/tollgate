---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/vault_commit.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [argparse, os, re, subprocess, sys, time, pathlib, close_rules, close_scan, trajectory_sweep, session_log, close_outcome, _common, core.paths]
exports: [plan, stage_and_commit, push_if_rule, main]
tags: []
links: []
---

## Purpose

The only committer of the close. It commits the files a close wrote to the vault, by explicit path, and pushes by a stored rule. It has no message, repo or flag surface, so a model cannot steer it.

## Usage

```
vault_commit.py --key KEY|session [--sweep] PATH...
```

- The vault is always the one from `core.paths`. It must be its own git repo. Git runs as `git -C <vault> --literal-pathspecs`, with every `GIT_*` variable removed.
- Unknown options (`--message`, `--repo`, `-C`, `-a`, abbreviations) exit 2 before any git call.
- Each PATH must be inside the allowed roots (the ticket folder of KEY, the session log and its archive, the trajectories, conversations and knowledge folders), with no `..`, glob character or symlink on the way, and be a file or a tracked file that was deleted. The folder `specs/<KEY>` of the ticket is allowed too (where the retire step moves logs). With `--key session` a file named `KEY-session-...` may sit in the folder of ticket KEY, and only there (`AA-2/AA-2-state.md`, or a `ZZ-1-session-...` file in the `AA-2` folder, is refused as `outside`). A refused path prints `refused <vault relative path> reason=<label>` (labels: `outside`, `symlink`, `directory`, `bad_chars`, `parent_ref`, `vanished`), never file text. The other paths still commit and the exit code is 1.
- `--sweep` adds other sessions' finished trajectory files from `trajectory_sweep`.
- `close_scan` runs on every file before staging. A hit in a file named on the command line prints `blocked <path> reason=scan`, then `path:line label` for each hit, and exits 1 with nothing staged. The check compares the vault relative name, so the same file given as an absolute path, `./path` or a plain relative path is still the session's own file. A hit in another session's swept trajectory file drops that file with `unswept <path> reason=scan` (`unswept` is used only for this) and the rest commit.
- Commit: `git add -- PATH` per path (`add -u` for a deleted one), then `git commit --only -- PATHS`. Subject: `INITIALS | KEY | Close, N files`. After the commit, the file names in `HEAD` must be inside the set.
- Mode `none`: no git process, the files are listed. `local`: one commit. `remote`: one commit, then one `git push` only when the stored vault push rule is `auto` and commits are ahead; otherwise the push command is printed.
- A held `index.lock` gets one retry after one second, then `vault busy`. A push failure exits 0 with `push failed, run the printed command`. The push rule is read in remote mode only; a corrupt rules file prints `corrupt rules file` and counts as no rule. A written file hidden by `.gitignore` prints `ignored by git: <path>`. A git failure prints a fixed label (`git add failed`, `git commit failed`), never git's own text.

Exit codes: 0 done or nothing to commit, 1 refused or failed, 2 bad arguments or not set up.

## Tests

`tests/scripts/close/test_vault_commit.py` (script rows 10 to 12 and the modes) and `tests/hooks/test_commit_hook_close.py` (rows 1 to 9 against the real commit guard hook, which is unchanged).

Round 2 notes: the list of other dirty paths now reads `other dirty: ...` (it was `unswept:`), so `unswept` means only a dropped sweep file. Tests added in `tests/scripts/close/test_vault_commit.py`: the own file in an absolute or `./` spelling stays a hard stop, the `KEY-session-` rule, and the `other dirty:` word.
