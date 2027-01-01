---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/close/close_scan.py"
status: ACTIVE
last_updated: 2026-12-31
scores: []
language: "python"
imports: [re, sys, pathlib, _common, vault_write_scan]
exports: [scan_file, Finding, main]
tags: []
links: []
---

## Purpose

Scans the files a close wrote for secrets and blocking PHI before anything is committed. It uses the shared scanner in [[vault_write_scan]] plus two word bounded patterns (a `xoxb-` style token and `MRN` with digits). The weak label list is ignored, so the bare word "patient" is never a finding. Output never holds the matched text.

## Usage

```
close_scan.py FILE...
```

Run through `tg-close-tool close_scan`. Prints `PATH:LINE LABEL` per finding. Exit 0 clean, 1 a finding or an unreadable file, 2 no files.

## Tests

`tests/scripts/close/test_scan.py`.
