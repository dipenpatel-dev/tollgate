---
doc_type: test
catalog_type: code_doc
doc_role: test
indexable: true
indexed: null
repo: "tollgate"
source_file: "tests/installer/test_short_install.sh"
status: ACTIVE
last_updated: 2026-11-30
scores: []
tags: []
links: []
update_needed: 2026-12-03
---

## Purpose

Installer tests TG4-01 to TG4-10 for the short install and safe reruns. `tests/installer/run.sh` sources the file. Every install runs in a throwaway home.

## What it covers

The question count in empty and signed-in homes; the `CLAUDE.md` question, decline, unattended and dry run cases; linked and dangling `CLAUDE.md` files; the kept `pre-tollgate` copy and hash record; saved code folders across reruns; disabled Cursor rules; the short setup messages and ending; no service, search environment or job in the short setup; and the advanced questions, a clean start included.

This page was written without running the tests.
