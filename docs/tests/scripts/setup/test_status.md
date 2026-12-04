---
doc_type: test
catalog_type: code_doc
doc_role: test
indexable: true
indexed: null
repo: "tollgate"
source_file: "tests/scripts/setup/test_status.py"
status: ACTIVE
last_updated: 2026-11-30
scores: []
tags: []
links: []
---

## Purpose

Tests for [status.py](../../../scripts/setup/status.md). Every run uses a throwaway home. Run with `python3 -m unittest discover -s tests/scripts/setup`.

## What it covers

The Jira states, including a project level server that does not count and `CLAUDE_CONFIG_DIR`; exactly three output lines on an empty home with nothing written; no value from a fake config in the output; the search and nightly states; and exit 2 for bad arguments.

This page was written without running the tests.
