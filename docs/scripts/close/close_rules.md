---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/close_rules.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [json, re, sys, pathlib, _common, core.paths]
exports: [get, get_vault, set, set_vault, list_rules, main]
tags: []
links: []
update_needed: 2026-12-31
---

## Purpose

Stores the answers the close asks only once: for each ticket prefix, whether the tracker comment and the tracker status change are sent (`auto`) or only drafted (`draft`), and for the whole vault whether to push. It also sets the `worktrees` and `scratch` lines of the paths file. A rule changes by running this script, never by editing code.

## Usage

```
close_rules.py get PREFIX tracker_comment|tracker_status
close_rules.py get-vault push
close_rules.py set PREFIX KEY auto|draft
close_rules.py set-vault push auto|draft
close_rules.py list
close_rules.py root get worktrees|scratch
close_rules.py root set worktrees|scratch PATH
```

Run through `tg-close-tool close_rules`. A missing rule prints `none`. Exit 0 done, 1 refused with one label line (`unknown value`, `unknown key`, `bad prefix`, `corrupt rules file`, or the paths loader's refusal), 2 bad arguments or `not set up`.

## The file

`<state>/config/close-rules.json`, for example `{"prefixes": {"TG": {"tracker_comment": "auto"}}, "vault": {"push": "auto"}}`. A prefix is letters only and is upper cased on input. A missing file is an empty rule set. A file with bad JSON, an unknown key or an unknown value is reported as corrupt and is never overwritten. Writes are a whole file temp plus `os.replace`; setting the value already stored writes nothing.

## Roots

`root set` calls `core.paths.set_file_line`, which accepts only `worktrees` and `scratch` and an absolute existing folder. Before that call `root set` refuses the filesystem root, the user's home folder, the vault, any parent of the vault, and any folder inside the vault (exit 1, label `refused: filesystem root`, `refused: home folder`, `refused: the vault or a parent of the vault` or `refused: a folder inside the vault`). Folders are compared with `os.path.samefile`, so a case variant of the home folder on a case insensitive filesystem is refused too. The settings file also lists `close_rules set`, `set-vault` and `root set` under permission `ask`, so the user is asked each time. Page: [[paths]].

## Tests

`tests/scripts/close/test_rules.py`: includes a folder inside the vault and case variants of the home and vault parent folders (skipped on a case sensitive filesystem).

## Known limit

The `ask` entries for `set`, `set-vault` and `root set` in the settings file are a prefix match on the command text. An unusual spelling (two spaces, a tab, or a quoted word) can match the wider allow rule for the dispatcher and skip the question. The script cannot tell who asked, so it checks nothing here. The settings file is unchanged on purpose; narrowing the allow rule is an open design choice.
