---
doc_type: test
catalog_type: code_doc
doc_role: test
indexable: true
indexed: null
repo: "tollgate"
source_file: "tests/installer/test_docs.sh"
status: ACTIVE
last_updated: 2026-11-30
scores: []
tags: []
links: []
update_needed: 2026-11-30
---

## Purpose

Checks that the README, prerequisites page and setup guide agree with the installer and the command folder. Run with `bash tests/installer/test_docs.sh`. It reads files and runs only `install.sh --help`, in a throwaway home. `tests/installer/run.sh` does not source it.

## What it checks

1. No `/start` command in the three pages or `install.sh`.
2. The five add-on flags appear in the setup guide.
3. The setup guide holds the optional Claude check: its heading, `not a guarantee` and two sentences of the request.
4. Every `--flag` shown on an `install.sh` line, or in the setup guide flag table, is in `--help`.
5. The four tool names appear in prerequisites.
6. Command counts in the three pages match `commands/`.

It checks text only. It does not prove that the questions in the pages match a real run, and it does not compare the whole request word for word.
