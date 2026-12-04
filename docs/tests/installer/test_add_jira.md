---
doc_type: test
catalog_type: code_doc
doc_role: test
indexable: true
indexed: null
repo: "tollgate"
source_file: "tests/installer/test_add_jira.sh"
status: ACTIVE
last_updated: 2026-11-30
scores: []
tags: []
links: []
update_needed: 2026-12-03
---

## Purpose

Installer tests TG4-11 for `install.sh --add jira`. `tests/installer/run.sh` sources the file after `test_short_install.sh`, which supplies `tree_hash`. Every run uses a throwaway home with a stub `claude`, so no real registration or sign-in is tested.

## What it covers

A config where Jira is absent or unreadable, one where it is already added, a failed add, a missing `claude` command, a dry run, a bad `--add` value, and no call to Node, npm, npx or VS Code. It checks that no fake config value is printed and that the home is unchanged apart from stub logs.

This page was written without running the tests.
