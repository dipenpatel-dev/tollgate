---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "scripts/search/screen.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [pathlib, sys, typing]        # modules this file imports, as written in the import statement
exports: [load_scan_levels, screen_passages, WITHHELD_TEXT, UNAVAILABLE_TEXT, HOOKS_DIR]        # public functions and classes; constants per the doc-gen exports rule
tags: []
links: []
# classifier:        # machine-authored by post-write hooks; never fill manually
#   stakes: ""       # high | medium | low | none
#   verified_at: ""  # YYYY-MM-DD
#   staleness_score: 0.0
#   integrity_pass: true
#   voice_pass: true
---

## Purpose

The patient-data screen for search output. The three search commands that print passages (`ground.py`, `query_index.py` and `reference_query.py`) hand their results to it just before printing. A passage whose text holds a pattern the repo's patient-data rulebook recognises is printed with its excerpt replaced by a fixed notice and its heading blanked, so the text itself never reaches the calling command or the screen. If the rulebook cannot be loaded, or a scan fails, the excerpt is withheld rather than shown. The screen therefore fails closed: when it is unsure, it hides the text.

## Dependencies

**Depends on:**
- [phi_patterns](../../hooks/phi_patterns.md) / [[phi_patterns]]: `scan_levels`, the rulebook function that returns the findings for a list of texts. It is loaded at run time, not at import {src:scripts/search/screen.py:32} {src:hooks/phi_patterns.py:547}
- The `hooks` folder at the top of the repo, found from this file's own location {src:scripts/search/screen.py:20}
- Standard library: `pathlib`, `sys`, `typing`

**Used by:**
- Product code: [ground](ground.md) / [[ground]] {src:scripts/search/ground.py:79}; [query_index](query_index.md) / [[query_index]] {src:scripts/search/query_index.py:75}; [reference_query](reference_query.md) / [[reference_query]] {src:scripts/search/reference_query.py:76}
- Tests: [[test_screen_tg7]] (no doc yet), `tests/scripts/search/test_screen_tg7.py`. The output tests run each of the three commands and check that exactly one passage is withheld {src:tests/scripts/search/test_screen_tg7.py:61} {src:tests/scripts/search/test_screen_tg7.py:67} {src:tests/scripts/search/test_screen_tg7.py:77}. The fail-closed test removes the rulebook and checks that every excerpt is replaced {src:tests/scripts/search/test_screen_tg7.py:82}. The unit tests cover a scan that raises, an input that must not change, the real rulebook, and a failed load {src:tests/scripts/search/test_screen_tg7.py:112} {src:tests/scripts/search/test_screen_tg7.py:124} {src:tests/scripts/search/test_screen_tg7.py:131} {src:tests/scripts/search/test_screen_tg7.py:136}

## Behavior

**Constants.** `WITHHELD_TEXT` is the notice for a passage with a finding {src:scripts/search/screen.py:18}. `UNAVAILABLE_TEXT` is the notice used when the screen could not run {src:scripts/search/screen.py:19}. `HOOKS_DIR` is the `hooks` folder two levels above this file {src:scripts/search/screen.py:20}.

**`load_scan_levels()`** returns the rulebook's `scan_levels` function, or `None` {src:scripts/search/screen.py:25-35}.
1. It adds `HOOKS_DIR` to the end of the module search path if it is not there already {src:scripts/search/screen.py:27-30}. It appends and never inserts, so the name `config` keeps pointing at the search folder's own `config.py` {src:scripts/search/screen.py:29-30}.
2. It imports `scan_levels` from `phi_patterns`. Any exception during the import, not only a missing module, gives `None` {src:scripts/search/screen.py:31-34}.
3. Otherwise it returns the function {src:scripts/search/screen.py:35}.

**`screen_passages(passages, scan=None)`** returns a new list, one copy per passage, in the same order {src:scripts/search/screen.py:44-60}.
1. With no `scan` given, it calls `load_scan_levels()` once for the whole list {src:scripts/search/screen.py:46-47}.
2. For each passage it makes a shallow copy first, so the caller's passages are never changed {src:scripts/search/screen.py:50}.
3. If there is no scan function, the copy gets the unavailable notice and a blank heading {src:scripts/search/screen.py:51-53}.
4. Otherwise it scans the excerpt and the heading together; a missing or empty value counts as an empty string {src:scripts/search/screen.py:55}. If the scan raises any exception, that passage alone gets the unavailable notice and a blank heading, and the loop goes on to the next passage {src:scripts/search/screen.py:56-58}.
5. If the scan returns any finding, at any level, the copy gets the withheld notice and a blank heading {src:scripts/search/screen.py:59}. A passage with no finding is returned as a plain copy {src:scripts/search/screen.py:59}.

**`_withhold(passage, text)`** sets the excerpt to the given text and the heading to an empty string, and returns the same dictionary {src:scripts/search/screen.py:38-41}. Only the excerpt and the heading change; the file name, collection, score and any other field stay as they were.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  In["Passages from a search"] --> Load["Load rulebook scan"]
  Load --> Each["Take each passage"]
  Each --> Scan["Scan excerpt and heading"]
  Scan --> Found{"Any finding?"}
  Found -- yes --> Hide["Withhold excerpt"]
  Found -- no --> Keep["Keep passage"]
  Load -. "cannot load" .-> Closed["Withhold every excerpt"]
  Scan -. "scan raised" .-> Closed
  Hide --> Out["Screened copies"]
  Keep --> Out
  Closed --> Out
```

## Diagram: function level (L3, optional)

```mermaid
flowchart TD
  Start["Call screen_passages"] --> Has{"Scan given?"}
  Has -- no --> Ld["Load scan_levels"]
  Has -- yes --> Loop["Next passage"]
  Ld --> Loop
  Loop --> Cp["Copy the passage"]
  Cp --> None{"No scan function?"}
  None -- yes --> Un["Unavailable notice"]
  None -- no --> Try{"Scan raised?"}
  Try -- yes --> Un
  Try -- no --> Fi{"Any finding?"}
  Fi -- yes --> Wh["Withheld notice"]
  Fi -- no --> Pl["Plain copy"]
```

## Notes

**Code versus its own description.**
- The header says it "withholds any passage with a finding" {src:scripts/search/screen.py:3}. What it withholds is the excerpt and the heading. The file name, collection and score of that passage are still printed by the three commands, so the name of a flagged file is visible. {src:scripts/search/screen.py:38-41}
- The header says "every passage when the screen cannot load" {src:scripts/search/screen.py:3}. That holds for a failed import. A scan that raises for one passage withholds only that passage {src:scripts/search/screen.py:54-58}.
- The header says a finding "at any level (deny, ask or warn)" withholds the passage {src:scripts/search/screen.py:9}. The code does not look at levels: any non-empty result from the scan counts {src:scripts/search/screen.py:59}.

**Behavior worth knowing.**
- The input list is never changed and the function does not raise. The copy is shallow, which is enough because only the two top level text fields are replaced {src:scripts/search/screen.py:50} {src:scripts/search/screen.py:38-41}.
- The rulebook is loaded again on every call that passes no scan function, and the result is not cached {src:scripts/search/screen.py:46-47}. Each search command calls it once per run, so this costs one import.
- The screen only reads the excerpt and the heading {src:scripts/search/screen.py:55}. Text elsewhere in a passage, such as the file path, is not checked.
- It runs after the score floor and the state decision in each command, so it changes what prints but never the state word, the collections line or the exit code {src:scripts/search/ground.py:75-83}.
- The notices are plain text printed where the excerpt would be, so a caller that reads the excerpt as JSON text or as passage text receives the notice without any error flag {src:scripts/search/screen.py:18-19}.

**Unchecked inputs.** The passages are dictionaries from the router and are used as given. A passage without an excerpt or heading is handled as empty text {src:scripts/search/screen.py:55}. The `scan` argument is called as given. Nothing reaches a file path, shell command or network address in this file.

**Shared files.** This file reads the rulebook module and writes no file. It adds one entry to the module search path of the running process {src:scripts/search/screen.py:30}.
