---
doc_type: test
catalog_type: code_doc
doc_role: test
indexable: true
indexed: null
repo: "tollgate"
source_file: "tests/installer/test_parity.sh"
status: ACTIVE
last_updated: 2026-11-30
scores: []
tags: []
links: []
---

## Purpose

Installs a checkout of `main` and this tree into throwaway homes with the same answers, then compares `hooks`, `permissions` and `env` of the merged `settings.json` as JSON.

Run it with `TOLLGATE_BASE_REPO=/path/to/main-checkout bash tests/installer/test_parity.sh`. Without that variable it fails. `tests/installer/run.sh` does not source it.

## Cases

An empty home, a home with your own settings entries, and an old advanced install with its own code folder. Any difference fails unless the test lists it with a reason. One is listed: an old advanced install keeps its own code folder, where the earlier installer's simple rerun replaced it.

The checklist of earlier flags and prompts and their new places is `tests/installer/tg4_choice_checklist.md`.

This page was written without running the test.
