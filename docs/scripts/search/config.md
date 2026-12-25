---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "scripts/search/config.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [os, pathlib, re, sys, core.paths]        # modules this file imports, as written in the import statement
exports: [COLLECTION_NAMES, OPTIONAL_COLLECTIONS, QUERY_ONLY_COLLECTIONS, BUILT_COLLECTION_NAMES, ALL_COLLECTION_NAMES, CODE_SKIP_DIRS, STANDARDS_SKIP_DIRS, MODEL_NAME, RERANK_MODEL, NORMALIZE_EMBEDDINGS, ENV_EMBEDDER, ENV_QUERY_PROMPT, ENV_TRUST_REMOTE_CODE, ENV_RERANK, MIN_CHUNK_CHARS, MAX_CHUNK_CHARS, OVERLAP_CHARS, CUTTING_VERSION, TOP_K_RETRIEVE, TOP_K_RERANK, TOP_K_RETURN, EXCERPT_CHARS, TIER_ADJUST, INTENT_TILT, ID_MATCH_BONUS, RERANK_BLEND, CONTEXT_PROVIDER, CLAUDE_CONTEXT_MODEL, CLAUDE_CONTEXT_EFFORT, OLLAMA_CONTEXT_MODEL, OLLAMA_BASE_URL, OLLAMA_NUM_CTX, OLLAMA_DOC_WORKERS, OLLAMA_MAX_CONCURRENT, OLLAMA_KEEP_ALIVE, OLLAMA_CALL_TIMEOUT_SECONDS, CONTEXT_DOC_WORKERS, CONTEXT_SAVE_EVERY_CALLS, CONTEXT_MAX_OUTPUT_TOKENS, CONTEXT_MAX_CONCURRENT, CONTEXT_MAX_DOC_CHARS, STAKES, STAKES_FLOOR_SHIFT, index_root, collection_dir, context_cache_file, extra_skip_dirs, skip_dirs, load_routing, tier_words, vault_skip_paths, tier_rules, tier_for, chroma_client, folder_name]        # public functions and classes; constants per the doc-gen exports rule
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

The one place for search settings: collection names, folders to skip, chunk sizes and the cutting version, how many results to fetch, how results are re-weighted, which models and providers to use, and small helpers that depend on them (index folder, confidence tier of a file, database client). Folder locations are not written here; they come from the path loader so that nothing is tied to one machine. Nearly every search script imports this file.

## Dependencies

**Depends on.**
- Repo file: paths (no doc yet), for `NotSetUp`, `folder_name` and `get_path` {src:scripts/search/config.py:25}.
- Routing file `scripts/search/routing.yaml`, next to this module {src:scripts/search/config.py:34}.
- Outside packages: `yaml` (optional, loaded only when the routing file exists) {src:scripts/search/config.py:174} and `chromadb` {src:scripts/search/config.py:255}.
- When the module loads it also sets `SENTENCE_TRANSFORMERS_HOME` to `<state>/cache/models` unless it is already set; with no state folder it leaves the library default alone {src:scripts/search/config.py:27-31}.
- Environment variables read when the module loads: `TOLLGATE_EMBED_MODEL` {src:scripts/search/config.py:65}, `TOLLGATE_RERANK_MODEL` {src:scripts/search/config.py:66}, `TOLLGATE_CONTEXT_PROVIDER` {src:scripts/search/config.py:123}, `TOLLGATE_CONTEXT_MODEL` {src:scripts/search/config.py:124}, `TOLLGATE_OLLAMA_MODEL` {src:scripts/search/config.py:126}, `TOLLGATE_OLLAMA_URL` {src:scripts/search/config.py:127}. Read when a function runs: `TOLLGATE_INDEX_SKIP` {src:scripts/search/config.py:161}. Only the names are stored here, and read by the callers: `TOLLGATE_EMBEDDER` {src:scripts/search/config.py:68}, `TOLLGATE_EMBED_QUERY_PROMPT` {src:scripts/search/config.py:71}, `TOLLGATE_EMBED_TRUST_REMOTE_CODE` {src:scripts/search/config.py:73}, `TOLLGATE_RERANK` {src:scripts/search/config.py:74}.

**Used by.**
- Product code, each by `import config`: `scripts/search/build_index.py` {src:scripts/search/build_index.py:50}, `check_index_health.py` {src:scripts/search/check_index_health.py:24}, `context_generator.py` {src:scripts/search/context_generator.py:22}, `download_model.py` {src:scripts/search/download_model.py:18}, `embedder.py` {src:scripts/search/embedder.py:24}, `eval_judge.py` {src:scripts/search/eval_judge.py:24}, `eval_rag.py` {src:scripts/search/eval_rag.py:28}, `ground.py` {src:scripts/search/ground.py:29}, `intent.py` {src:scripts/search/intent.py:19}, `query_index.py` {src:scripts/search/query_index.py:27}, `reference_add.py` {src:scripts/search/reference_add.py:26}, `reference_query.py` {src:scripts/search/reference_query.py:29}, `refstore.py` {src:scripts/search/refstore.py:18}, `router.py` {src:scripts/search/router.py:23}, `vault_health.py` {src:scripts/search/vault_health.py:25}.
- `scripts/sync/sweep` imports it as `search_config` and uses `NORMALIZE_EMBEDDINGS` and `chroma_client` {src:scripts/sync/sweep:231} {src:scripts/sync/sweep:233} {src:scripts/sync/sweep:238}.
- `CUTTING_VERSION` is read by `build_index.py`, which compares it with the version the index records {src:scripts/search/build_index.py:472} {src:scripts/search/build_index.py:475} {src:scripts/search/build_index.py:644}.
- Tests: `tests/scripts/search/test_internals.py`, `tests/scripts/search/test_review_fixes.py`, `tests/scripts/search/test_embedder_profile.py`, `tests/scripts/search/test_cutting_version.py` (which pins the cutting digest to the version) and others under `tests/scripts/search/`.
- Searched `git grep "config\."` and `git grep "import config"` over `scripts/` and `tests/` on 2026-11-20, and `git grep CUTTING_VERSION` on 2026-12-25.

## Behavior

The file has 57 module-level constants. The frontmatter lists the 43 that another file reads by attribute (tests included). The other 14 are used only inside this file, or by nobody: `HERE`, `ROUTING_FILE`, `DEFAULT_SKIP_DIRS`, `VAULT_SKIP_TOP_NAMES`, `VAULT_SKIP_LAYOUT_KEYS`, `ENV_EXTRA_SKIP`, `MIN_SCORE`, `TIER_LABELS`, `DEFAULT_TIER_WORDS`, `TIER_FOLDER_KEYS`, `TIER1_KNOWLEDGE_SUBDIRS`, `TIER1_SEGMENT_NAMES`, `DEFAULT_TIER`, `CONTEXT_CACHE_NAME`. `folder_name` is a re-exported name that `vault_health.py` reads through this module {src:scripts/search/vault_health.py:58}.

**Collections.** Three built collections, two optional ones that are off until their folder is set, and one query-only collection written by `sweep` and never rebuilt here {src:scripts/search/config.py:38-45}. `build_index` uses the list to decide what to build {src:scripts/search/build_index.py:304-307} and `router` to decide what to open {src:scripts/search/router.py:34}.

**Skip lists.** Folder names left out of every walk {src:scripts/search/config.py:46-48}, top-level vault folders left out of the vault walk {src:scripts/search/config.py:51}, layout keys whose folders are also left out {src:scripts/search/config.py:53}, and extra skip names for the code and standards collections {src:scripts/search/config.py:55-59}. `vault_skip_paths` joins the fixed names with the layout folders that resolve {src:scripts/search/config.py:197-205}; a layout key that does not resolve is skipped quietly {src:scripts/search/config.py:203-204}. `skip_dirs` is the default set plus names from `TOLLGATE_INDEX_SKIP`, comma separated {src:scripts/search/config.py:160-166}.

**Chunk sizes and the cutting version.** Pieces under 80 characters are dropped, over 2000 are cut, and 200 characters of overlap are added {src:scripts/search/config.py:78-80}. `build_index` applies them {src:scripts/search/build_index.py:83} {src:scripts/search/build_index.py:108} {src:scripts/search/build_index.py:94}. Beside them sits `CUTTING_VERSION`, a whole number (now 1) that names the current set of cutting rules {src:scripts/search/config.py:84}. It is raised by hand when any of the three sizes or any `chunk_*` function in `build_index.py` changes; the comment beside it says the cutting test fails until that is done {src:scripts/search/config.py:81}. The index records the version it was built with, and a build over an index with a different or missing version rebuilds in full once {src:scripts/search/build_index.py:467-475} {src:scripts/search/build_index.py:552-555}. This file only holds the number. Nothing here checks that it was raised.

**Retrieval and ranking.** 60 candidates are fetched per collection {src:scripts/search/config.py:88}, the best 20 per collection are kept {src:scripts/search/config.py:89} {src:scripts/search/router.py:146}, 5 are returned by default {src:scripts/search/config.py:90} {src:scripts/search/query_index.py:44}, and excerpts are 300 characters {src:scripts/search/config.py:92} {src:scripts/search/router.py:173}. The score is the similarity plus an ID bonus of 0.1 when the query names an ID found in the path as a whole token, times a collection tilt of up to plus or minus 0.1, plus a tier adjustment of minus 0.05 for the observed tier {src:scripts/search/config.py:94-105} {src:scripts/search/router.py:139-141}. With the optional re-ranker the score blends 50-50 {src:scripts/search/config.py:105} {src:scripts/search/router.py:163-164}. `STAKES_FLOOR_SHIFT` moves the score floor by stakes level {src:scripts/search/config.py:143} {src:scripts/search/reference_query.py:48}.

**Tiers.** `tier_for` returns (number, label) for a file path. It checks, in order: observed layout folders, verified folders or a folder segment named like `rca`, `decisions` or `patterns`, observed words, verified words, then the default tier 2 {src:scripts/search/config.py:234-249}. A word matches a whole token of a path segment, with an optional trailing "s" {src:scripts/search/config.py:230-231} {src:scripts/search/config.py:239}. `tier_words` starts from the defaults and replaces entries with the ones under `tiers` in the routing file {src:scripts/search/config.py:181-190}. `tier_rules` gathers everything once so a query does not re-read the layout for each result {src:scripts/search/config.py:208-223} {src:scripts/search/router.py:130}.

**Routing file.** `load_routing` returns an empty dict when the file or PyYAML is missing, and also when the parsed value is not a mapping {src:scripts/search/config.py:169-178}.

**Models and context.** The embedding model defaults to `all-MiniLM-L6-v2` and the re-ranker to a cross-encoder {src:scripts/search/config.py:65-66}. The optional context pass defaults to the `claude` provider with model `claude-haiku-5-5` {src:scripts/search/config.py:123-124}; the Ollama values default to empty {src:scripts/search/config.py:126-127}. The remaining worker, timeout and token numbers are read by `context_generator` {src:scripts/search/context_generator.py:105} {src:scripts/search/context_generator.py:190} {src:scripts/search/context_generator.py:215}.

**Helpers.** `index_root` and `collection_dir` ask the path loader at call time, so importing this file never fails when nothing is set up {src:scripts/search/config.py:148-153}. `chroma_client` sets the telemetry variable to "False" if unset, then opens a persistent local client with telemetry off {src:scripts/search/config.py:252-257}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Env["Environment settings"] --> Config["Search settings"]
  Paths["Path loader"] --> Config
  Routing["Routing file"] --> Config
  Config --> Build["Index build"]
  Config --> Query["Search and ranking"]
  Config --> Embed["Embedder"]
  Config --> Context["Context generator"]
  Config --> Store["Vector store client"]
  Config --> Version["Cutting version"]
  Version --> Build
```

## Diagram: function level (L3, optional)

```mermaid
flowchart TD
  Start["File path"] --> Obs{"Observed folder?"}
  Obs -->|yes| Tier3["Observed tier"]
  Obs -->|no| Ver{"Verified folder or name?"}
  Ver -->|yes| Tier1["Verified tier"]
  Ver -->|no| ObsWord{"Observed word?"}
  ObsWord -->|yes| Tier3
  ObsWord -->|no| VerWord{"Verified word?"}
  VerWord -->|yes| Tier1
  VerWord -->|no| Default["Default tier"]
```

The order is in `tier_for` {src:scripts/search/config.py:234-249}.

## Notes

**Code and description disagree.**
- The comment says the extra skip names (`TOLLGATE_INDEX_SKIP`) leave folders out "of the vault walk" {src:scripts/search/config.py:60}. `build_index` merges them into the skip set of every collection {src:scripts/search/build_index.py:345} {src:scripts/search/build_index.py:355}, and `reference_add` uses them too {src:scripts/search/reference_add.py:38}.
- The `version` field now agrees with the change log: both read 1.3.0 {src:scripts/search/config.py:6} {src:scripts/search/config.py:14}. The `date:` field is empty {src:scripts/search/config.py:5}.
- `MIN_SCORE` is defined {src:scripts/search/config.py:91} but nothing reads `config.MIN_SCORE`. `query_index` takes its floor from the embedder or its own argument {src:scripts/search/query_index.py:63}. (`scripts/core/memory/_enums.py` has its own `MIN_SCORE` {src:scripts/core/memory/_enums.py:114}.)
- The header says settings come from the path loader "never from literals" {src:scripts/search/config.py:3}. The skip list names `.venv-inventory`, `.venv-smart` and `.venv-photos` {src:scripts/search/config.py:57}, which look tied to one machine's layout.
- The comment says tier word lists "can be replaced in routing.yaml" {src:scripts/search/config.py:109-110}. Only tiers 1 and 3 are ever read {src:scripts/search/config.py:246}, so a list under another tier number is stored and ignored {src:scripts/search/config.py:185-187}.

**Behavior worth knowing (read from the code, not run).**
- Model names, context settings and the Ollama address are read once at import {src:scripts/search/config.py:65} {src:scripts/search/config.py:127}. Changing the environment later in the same process has no effect on them.
- A routing file that is not valid YAML raises out of `load_routing`, since only a missing package is caught {src:scripts/search/config.py:174-177}.
- `chroma_client` changes the process environment {src:scripts/search/config.py:254}.
- `CUTTING_VERSION` is a plain constant, so a mistake in it is silent: if it is not raised when the cutting changes, old chunks stay in the index until something else rebuilds it. The guard is the pinned test, not this file {src:scripts/search/config.py:81} {src:tests/scripts/search/test_cutting_version.py:48-51}.

**Inputs reaching paths, commands, addresses or outbound text.**
- `TOLLGATE_OLLAMA_URL` becomes a network address with no check on its value {src:scripts/search/config.py:127} {src:scripts/search/context_generator.py:219}.
- `TOLLGATE_EMBED_MODEL` and `TOLLGATE_RERANK_MODEL` are passed to the model loader as names or local paths with no check {src:scripts/search/config.py:65} {src:scripts/search/embedder.py:103}. With `TOLLGATE_EMBED_TRUST_REMOTE_CODE=1` the model's own code runs {src:scripts/search/embedder.py:102-104}.
- The path given to `chroma_client` is turned to text and used as the database folder with no check {src:scripts/search/config.py:257}.
- `TOLLGATE_INDEX_SKIP` is only compared with folder names {src:scripts/search/build_index.py:345}. No shell command is built from input.

**Writes to shared files.** None. This module does not write a file.
