---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "scripts/search/ground.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [pathlib, sys, config, screen]        # modules this file imports, as written in the import statement
exports: [ground, main, TOP]        # public functions and classes; constants per the doc-gen exports rule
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

The search lookup that six commands (support, spec, arch, whiteboard, dev and qa) run before they start work. Given a command name and a question, it searches the index and prints a short, fixed-shape answer: a state word, which collections were searched, an optional reason, and the passages found. The fixed shape lets a calling command read the result without parsing JSON and without ever failing on a missing index. Before the passages print, they pass through the patient-data screen, so a passage that holds a flagged pattern is never handed to the calling command as text.

## Dependencies

**Depends on:**
- [[config]] (no doc yet): `config.index_root`, `config.ALL_COLLECTION_NAMES`, `config.COLLECTION_NAMES` {src:scripts/search/ground.py:40} {src:scripts/search/ground.py:43} {src:scripts/search/ground.py:54-55}
- [[embedder]] (no doc yet): `embedder_for_index`, and the `base_floor` of the embedder {src:scripts/search/ground.py:46} {src:scripts/search/ground.py:56}
- [[router]] (no doc yet): `router.query_all` {src:scripts/search/ground.py:50-51}
- [intent](intent.md) / [[intent]]: `map_skill` {src:scripts/search/ground.py:49}
- [screen](screen.md) / [[screen]]: `screen.screen_passages`, which every printed passage passes through {src:scripts/search/ground.py:30} {src:scripts/search/ground.py:79}
- The index folder on disk, and `routing.yaml` through `intent.map_skill` {src:scripts/search/intent.py:55}
- Standard library: `pathlib`, `sys`

**Used by:**
- Product code: `scripts/search/tg-search`, which runs it for the `ground` sub-command {src:scripts/search/tg-search:30}; see [tg-search](tg-search.md) / [[tg-search]]. The commands `commands/tg-dev.md`, `tg-qa.md`, `tg-support.md`, `tg-spec.md`, `tg-arch.md` and `tg-whiteboard.md` call it through `tg-search ground '{skill}' -`, passing the query on standard input {src:commands/tg-dev.md:120} {src:commands/tg-qa.md:90} {src:commands/tg-support.md:63} {src:commands/tg-spec.md:67} {src:commands/tg-arch.md:71} {src:commands/tg-whiteboard.md:62}.
- Tests: [[test_ground]] (no doc yet) {src:tests/scripts/search/test_ground.py:39} {src:tests/scripts/search/test_ground.py:48} {src:tests/scripts/search/test_ground.py:56}; [test_tg_search](../../tests/scripts/search/test_tg_search.md) / [[test_tg_search]] {src:tests/scripts/search/test_tg_search.py:23}; [[test_screen_tg7]] (no doc yet), which checks that a flagged passage prints as withheld and that every excerpt is withheld when the screen cannot load {src:tests/scripts/search/test_screen_tg7.py:61} {src:tests/scripts/search/test_screen_tg7.py:82}

## Behavior

**`ground(skill, query, top=5, emb=None, index_root=None)`** returns `(state, collections line, detail, passages)`, in this order of checks:
1. If importing the embedder and router, or finding the index folder, raises anything, the state is `unavailable` with detail `not set up (<ErrorName>)` {src:scripts/search/ground.py:37-42}.
2. If the index folder is missing, or none of the known collection folders exists inside it, the state is `unavailable` with detail `not set up (no index)` {src:scripts/search/ground.py:43-44}.
3. It builds the embedder that made the index (unless one was passed in), turns the skill name into an intent with `map_skill`, falling back to `ambiguous`, and queries all collections, recording which ones failed and how many chunks each holds {src:scripts/search/ground.py:46-51}. The skill name is cut at its last hyphen and the last part is looked up in `skill_map`, so `x-dev` and `dev` both resolve like `dev` {src:scripts/search/intent.py:56-58}. Any exception here gives `unavailable` with detail `index error (<ErrorName>)` {src:scripts/search/ground.py:52-53}.
4. The collections line is `name=count` for the three core collections, always, with `none` for one that was not opened, plus the optional ones only if they were opened {src:scripts/search/ground.py:54-55}.
5. Passages scoring under the embedder's base floor are dropped {src:scripts/search/ground.py:56}.
6. If every opened collection failed, the state is `unavailable`, detail `every collection failed` {src:scripts/search/ground.py:57-58}.
7. If no passage is left, the state is `empty`; the detail is `no passage above the score floor` when something was queried and `index has no chunks` otherwise {src:scripts/search/ground.py:59-60}.
8. If some collection failed but passages exist, the state is `partial` and the detail names the failed collections {src:scripts/search/ground.py:61-62}.
9. Otherwise the state is `ok` {src:scripts/search/ground.py:63}.

**`main`.** It needs exactly two arguments. With any other number it prints `STATE: unavailable`, `COLLECTIONS: none` and a usage detail, and returns 0 {src:scripts/search/ground.py:68-72}. A query of `-` is read from standard input with whitespace collapsed to single spaces {src:scripts/search/ground.py:73}. It prints the `STATE:` and `COLLECTIONS:` lines, a `DETAIL:` line only when the detail is non-empty, then for each passage a line `[n] file | heading | collection | score` followed by the excerpt and a blank line {src:scripts/search/ground.py:75-82}. The passages are first passed through `screen.screen_passages` {src:scripts/search/ground.py:79}. A passage with a finding prints with an empty heading and the withheld text in place of the excerpt; when the screen cannot load, every excerpt prints as the unavailable text instead {src:scripts/search/screen.py:18-19} {src:scripts/search/screen.py:44-60}. The state and collections lines are not changed by the screen. It returns 0 {src:scripts/search/ground.py:83}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Args["Skill and query"] --> Read["Read query"]
  Read --> Check["Check index exists"]
  Check --> Intent["Pick intent"]
  Intent --> Query["Search collections"]
  Query --> Floor["Drop weak scores"]
  Floor --> State["Choose state word"]
  State --> Screen["Screen passages"]
  Screen --> Print["Print state and passages"]
```

## Diagram: function level (L3, optional)

```mermaid
flowchart TD
  Start["Call ground"] --> Imp{"Setup loads?"}
  Imp -- no --> Un1["Unavailable"]
  Imp -- yes --> Idx{"Index folders exist?"}
  Idx -- no --> Un2["Unavailable"]
  Idx -- yes --> Qry{"Query raised?"}
  Qry -- yes --> Un3["Unavailable"]
  Qry -- no --> All{"All failed?"}
  All -- yes --> Un4["Unavailable"]
  All -- no --> Res{"Any passages?"}
  Res -- no --> Emp["Empty"]
  Res -- yes --> Fl{"Some failed?"}
  Fl -- yes --> Par["Partial"]
  Fl -- no --> Okk["Ok"]
```

## Notes

**Code versus its own description.**
- The header says "Read only" {src:scripts/search/ground.py:13}. This file writes nothing itself. But the query path opens each collection with `get_or_create_collection` {src:scripts/search/router.py:57}, which can create a collection record, and the database files that go with it, inside an index folder that already exists. It does not create an index folder {src:scripts/search/router.py:53-55}.
- The header says "Always exits 0 so a caller never breaks on it" {src:scripts/search/ground.py:13}. Every path in `main` returns 0 {src:scripts/search/ground.py:72} {src:scripts/search/ground.py:83}, but three places sit outside any `try`: the index folder check {src:scripts/search/ground.py:43}, the result handling {src:scripts/search/ground.py:54-63} and the standard input read {src:scripts/search/ground.py:73}. An error raised in any of those (for example standard input that is not valid text) would not be caught here and would end in a traceback with a non-zero exit. [uncertain: not run]
- The header lists "missing package" under `unavailable` {src:scripts/search/ground.py:21}. A missing search package is reported as `unavailable`, but the detail depends on where it surfaces: from the imports at the top of `ground` it reads `not set up (ImportError)` {src:scripts/search/ground.py:41-42}; from inside the query it reads `index error (ImportError)` {src:scripts/search/ground.py:52-53}.
- The header says `partial` means passages found and a collection failed {src:scripts/search/ground.py:20}. That holds, but when a collection failed and no passage remains, the `empty` check runs first {src:scripts/search/ground.py:59-62}, so the failure is not mentioned in the output.
- The header says "No network" {src:scripts/search/ground.py:13}. The code in this file makes no network call. The model embedder is told to stay offline {src:scripts/search/embedder.py:97-98} and the vector store has telemetry switched off {src:scripts/search/config.py:253-257}.

**Behavior worth knowing.**
- The router is asked for at most 5 passages {src:scripts/search/ground.py:32} {src:scripts/search/ground.py:50-51} and the floor is applied afterwards {src:scripts/search/ground.py:56}, so fewer than 5 can come back even when more would pass.
- If the routing file or its YAML reader is missing, the skill map is empty and every skill resolves to `ambiguous` with no message {src:scripts/search/config.py:169-178} {src:scripts/search/intent.py:55-58}.
- Unlike `query_index.py`, the standard input query has no length cap {src:scripts/search/ground.py:73} {src:scripts/search/query_index.py:51}.

**Unchecked inputs.**
- The skill name is only lower-cased and used as a dictionary key {src:scripts/search/intent.py:56-57}. No check on its value, and it reaches no path, command or address.
- The query text goes to the local embedder and the index with no check on its value or length {src:scripts/search/ground.py:73-74}.
- Passage text (file path, heading, excerpt) from the index is printed as stored {src:scripts/search/ground.py:80-81}, except that the heading and excerpt of a passage with a finding are replaced first {src:scripts/search/ground.py:79}. The file path and the collection name are not screened. What is printed lands in the calling command's context.
- No input reaches a shell command or network address.

**Shared files.** This file writes none directly (see the first note for the router side effect). Nothing stops two runs at once, and nothing needs to for a read.
