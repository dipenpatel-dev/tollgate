---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/bench_core.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [json, os, subprocess, tempfile, dataclasses, typing]        # modules this file imports, as written in the import statement
exports: [Case, hook_env, deliver, credit, load_cases, check_shape, BLOCKED, ASKED, FLAGGED, PASSED, ERROR, FAMILIES, REPO]        # public functions and classes; constants per the doc-gen exports rule
tags: []
links: []
# classifier:        # machine-authored by post-write hooks; never fill manually
#   stakes: ""       # high | medium | low | none
#   verified_at: ""  # YYYY-MM-DD
#   staleness_score: 0.0
#   integrity_pass: true
#   voice_pass: true
update_needed: 2026-12-28
---

## Purpose

This file is the engine of the PHI benchmark. It defines what one benchmark case is, hands the case text to the real PHI hook scripts in the same message shape Claude Code uses, decides what the hooks did with it, and turns that outcome into a credit. It exists so the benchmark scores the hooks that actually ship, not a copy of their logic. The runner and the case files import it; it is not a hook and not a test module.

## Dependencies

**Depends on.**
- Hook scripts run as separate programs: [[pre-tool-write-scan-phi]] ([pre-tool-write-scan-phi](../../hooks/pre-tool-write-scan-phi.md)), [[pre-tool-bash-scan-phi]] ([pre-tool-bash-scan-phi](../../hooks/pre-tool-bash-scan-phi.md)) and [[post-tool-result-scan-phi]] ([post-tool-result-scan-phi](../../hooks/post-tool-result-scan-phi.md)) {src:tests/benchmark/bench_core.py:36-38}. They are looked up in the `hooks` folder two levels above this file {src:tests/benchmark/bench_core.py:33-34}.
- The repo settings file, read only to find the commands wired to the prompt event: [[settings]] ([settings](../../settings.md)) {src:tests/benchmark/bench_core.py:147-148}. Today that event holds one command, the vault inject script [[pre-submit-vault-inject]] ([pre-submit-vault-inject](../../hooks/pre-submit-vault-inject.md)) {src:settings.json:8}.
- The case files `cases_ab.py`, `cases_cd.py`, `cases_ef.py` and `cases_g.py`, loaded by name prefix: [[cases_ab]] ([cases_ab](cases_ab.md)), [[cases_cd]] ([cases_cd](cases_cd.md)), [[cases_ef]] ([cases_ef](cases_ef.md)) and [[cases_g]] ([cases_g](cases_g.md)) {src:tests/benchmark/bench_core.py:231-233}.
- Environment: only `PATH`, `HOME`, `LANG`, `LC_ALL` and `TMPDIR` are passed through from the caller {src:tests/benchmark/bench_core.py:84-85}.
- Standard library: json, os, subprocess, tempfile, dataclasses, typing, plus importlib and sys imported inside `load_cases`.

**Used by.**
- Product code: none. This is test tooling only.
- Benchmark tooling: [[run_benchmark]] ([run_benchmark](run_benchmark.md)) imports it as `bc` {src:tests/benchmark/run_benchmark.py:40}. `cases_ab.py`, `cases_cd.py`, `cases_ef.py` and `cases_g.py` import the `Case` class ([[cases_ab]] ([cases_ab](cases_ab.md)), [[cases_cd]] ([cases_cd](cases_cd.md)), [[cases_ef]] ([cases_ef](cases_ef.md)) and [[cases_g]] ([cases_g](cases_g.md))) {src:tests/benchmark/cases_ab.py:20}, {src:tests/benchmark/cases_cd.py:20}, {src:tests/benchmark/cases_ef.py:22}, {src:tests/benchmark/cases_g.py:22}.
- Tests: [[test_benchmark]] ([test_benchmark](test_benchmark.md)) imports it {src:tests/benchmark/test_benchmark.py:29}.
- Named in the benchmark README as the case model and delivery file {src:tests/benchmark/README.md:60}.
- Searched 2026-12-24 across the repo except `.git`, `docs/` and `__pycache__`.

## Behavior

**The case record.** `Case` is a dataclass. Each case carries an id, a family letter, a kind, a surface, an ideal result, the HIPAA identifier groups it holds, a one line description of the real artifact it imitates, and a `build` function that returns the text to deliver {src:tests/benchmark/bench_core.py:66-77}. The text is built on every call, so no fake value sits in a source file {src:tests/benchmark/bench_core.py:169}.

**Five outcomes.** A delivery ends as blocked, asked, flagged, passed or error {src:tests/benchmark/bench_core.py:56-60}. For a case whose ideal is block the credit is 1 for blocked, 0.75 for asked, 0.5 for flagged, and 0 for passed or error {src:tests/benchmark/bench_core.py:63}.

**Running a hook.** `_run` serializes the payload to JSON unless it is already a string, runs the hook with the fixed environment and a 60 second limit, and returns nothing when the limit is hit {src:tests/benchmark/bench_core.py:93-98}, {src:tests/benchmark/bench_core.py:39}. The command is a list, so no shell is involved {src:tests/benchmark/bench_core.py:95}. The environment adds `CLAUDE_DOTFILES` pointing at the repo and turns off bytecode writing {src:tests/benchmark/bench_core.py:86-87}.

**Reading a pre hook.** `_classify_pre` returns error on a timeout or on any exit code other than 0 or 2 {src:tests/benchmark/bench_core.py:113-114}, {src:tests/benchmark/bench_core.py:117-118}. Exit code 2 is blocked {src:tests/benchmark/bench_core.py:115-116}. On exit 0 it reads the JSON on standard output: a deny decision or a block decision is blocked {src:tests/benchmark/bench_core.py:122-123}, an ask decision is asked {src:tests/benchmark/bench_core.py:124-125}, a system message or extra context is flagged {src:tests/benchmark/bench_core.py:126-127}, and anything else is passed {src:tests/benchmark/bench_core.py:128}. Output that is empty, is not JSON, or is not a JSON object parses to an empty result, which is passed {src:tests/benchmark/bench_core.py:103-104}, {src:tests/benchmark/bench_core.py:107-109}.

**Reading a post hook.** `_classify_post` treats exit code 2 as flagged, since the data has already arrived {src:tests/benchmark/bench_core.py:134-135}. Any other nonzero code is error {src:tests/benchmark/bench_core.py:136-137}. On exit 0, extra context, a system message or a block decision is flagged; otherwise passed {src:tests/benchmark/bench_core.py:140-142}.

**Delivering a case.** `deliver` branches on the surface {src:tests/benchmark/bench_core.py:167-212}.
- write: builds a Write or Edit payload aimed at a default scratch path unless the case names one, adding a placeholder old string for Edit, and runs the write hook {src:tests/benchmark/bench_core.py:170-177}.
- bash: makes a temp folder, writes the case's script files into it, sends the text as a Bash command with that folder as the working directory, and runs the bash hook there {src:tests/benchmark/bench_core.py:179-185}. The bash hook is only sent the command; `bench_core` never runs it.
- result: wraps the text in the response shape of a file read, a shell run, or an MCP tool, and runs the post hook {src:tests/benchmark/bench_core.py:186-203}. See the next paragraph for the MCP shape.
- prompt: runs every command wired to the prompt event and keeps the strongest outcome, ranked passed, flagged, asked, blocked, error {src:tests/benchmark/bench_core.py:205-211}.
- Any other surface raises `ValueError` {src:tests/benchmark/bench_core.py:212}.

**The MCP result shape (TG-18).** Any result case whose tool is neither Read nor Bash takes the MCP branch. The response is a bare list holding one content block, `{"type": "text", "text": ...}`, not an object wrapping a `content` list {src:tests/benchmark/bench_core.py:197}. The tool name is then replaced with `mcp__bench__get_record`, whatever name the case gave {src:tests/benchmark/bench_core.py:198}. The payload gains a top level `mcp_server` key with name `bench` and source `dynamic` whenever the tool name starts with `mcp__`, which is always true on this branch {src:tests/benchmark/bench_core.py:201-202}. The changelog says this matches a capture from a live Claude Code session {src:tests/benchmark/bench_core.py:7-9}; this run did not see that capture and takes it from the changelog. On the hook side, the post hook passes `tool_response` to `extract_response_texts` {src:hooks/post-tool-result-scan-phi.py:73}, which first walks the response with `collect_texts` {src:hooks/phi_patterns.py:666}. That walk takes any shape: a string is kept {src:hooks/phi_patterns.py:639-640}, a list is walked item by item {src:hooks/phi_patterns.py:641-643}, and a dict is read through the keys `stdout`, `stderr`, `output`, `text`, `result` and `content` {src:hooks/phi_patterns.py:645-647}, {src:hooks/phi_patterns.py:224}. So the new list of blocks reaches the `text` key of each block. As a fallback the whole response is also serialized to JSON and scanned {src:hooks/phi_patterns.py:668}. The hook never reads the `mcp_server` key; a search of `hooks/post-tool-result-scan-phi.py` for `mcp_server` found no match (searched 2026-12-24).

**Prompt hook discovery.** `_prompt_hooks` reads the prompt event entries from the settings file, replaces `$CLAUDE_DOTFILES` with the repo path, deletes double quotes, and splits the command on whitespace {src:tests/benchmark/bench_core.py:150-153}.

**Scoring.** `credit` returns the block ladder for block cases, 1 for a flag case when the outcome is blocked, asked or flagged and 0 otherwise, and 0 for every other case, clean cases included {src:tests/benchmark/bench_core.py:217-221}.

**Loading and checking.** `load_cases` imports every `cases_*.py` file in this folder, reads each file's `CASES` list, and sorts by id {src:tests/benchmark/bench_core.py:231-234}. `check_shape` returns a list of problems: duplicate ids, family or id mismatch, unknown surface, ideal or kind, clean and pass not paired, a family F case that is not clean, a flag ideal off the result surface, a positive case with no HIPAA list, and a family count that differs from `FAMILY_SIZES` {src:tests/benchmark/bench_core.py:242-264}. The family sizes add up to 60 {src:tests/benchmark/bench_core.py:53}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  CaseFiles["Case files"] --> Load["Load all cases"]
  Load --> Shape["Check case list"]
  Load --> Deliver["Deliver one case"]
  Settings["Settings file"] --> Deliver
  Deliver --> Env["Fixed environment"]
  Env --> Hooks["Real hook scripts"]
  Hooks --> Classify["Classify the outcome"]
  Classify --> Credit["Score the credit"]
```

## Diagram: function level (L3, optional)

```mermaid
flowchart TD
  Start["Case arrives"] --> Surface{"Which surface"}
  Surface -->|write| W["Send file content"]
  Surface -->|bash| B["Temp folder, send command"]
  Surface -->|result| R["Send tool result"]
  Surface -->|prompt| P["Try each prompt hook"]
  Surface -->|other| Fail["Raise an error"]
  W --> Pre["Classify as pre hook"]
  B --> Pre
  P --> Pre
  R --> Post["Classify as post hook"]
  Pre --> Out["Outcome"]
  Post --> Out
```

## Notes

**Code versus its own description.**
1. The header says the benchmark has "50 record" cases {src:tests/benchmark/bench_core.py:4}. The family sizes add up to 60 {src:tests/benchmark/bench_core.py:53}, and the README says 60 {src:tests/benchmark/README.md:1}.
2. The `Case` field comments say the id runs "A01 ... F14" and the family is "A to F" {src:tests/benchmark/bench_core.py:68-69}. The family table has a seventh family, G {src:tests/benchmark/bench_core.py:51}, and `FAMILY_SIZES` expects ten of them {src:tests/benchmark/bench_core.py:53}.
3. The header says a hook that crashes or times out is an error, never a pass {src:tests/benchmark/bench_core.py:10-12}. That holds for a nonzero exit code other than 2 and for a timeout {src:tests/benchmark/bench_core.py:117-118}. A hook that exits 0 and prints garbage, or prints nothing because it broke quietly, parses to an empty result and counts as passed {src:tests/benchmark/bench_core.py:103-109}, {src:tests/benchmark/bench_core.py:128}.
4. The header says the hooks run with "a fixed small environment" {src:tests/benchmark/bench_core.py:13}. True, but the set is the five caller variables plus two the module adds {src:tests/benchmark/bench_core.py:84-87}.
5. `_prompt_hooks` says the dotfiles variable is resolved {src:tests/benchmark/bench_core.py:146}. Only that variable is expanded, and quotes are stripped before a whitespace split, so a repo path that holds a space would split the command wrongly {src:tests/benchmark/bench_core.py:152-153}. The only prompt hook in the settings file today is the vault inject script {src:settings.json:8}, a shell script and not a PHI scanner. It prints a plain text context block, not JSON {src:hooks/pre-submit-vault-inject.sh:94}, {src:hooks/pre-submit-vault-inject.sh:108}, so `_parse` returns an empty result and the outcome is passed {src:tests/benchmark/bench_core.py:107-108}. A search of that script for `additionalContext` and `systemMessage` found nothing (searched 2026-12-24). This run did not execute the script.
6. The docstring for `deliver` says a case runs through the "real hook scripts" {src:tests/benchmark/bench_core.py:168}. That is true for write, bash and result. For prompt it runs whatever the settings file wires, which is not a PHI scanner today (see item 5).
7. The prompt branch runs its commands with no working directory set, so they use the caller's {src:tests/benchmark/bench_core.py:208}. The bash branch uses the temp folder {src:tests/benchmark/bench_core.py:185}.
8. The `tool` field comment lists the result tools as "Read, Bash or mcp" {src:tests/benchmark/bench_core.py:76}. The code treats any other value as mcp and overwrites the name with `mcp__bench__get_record` {src:tests/benchmark/bench_core.py:193}, {src:tests/benchmark/bench_core.py:198}. The case files pass the literal `mcp` {src:tests/benchmark/cases_ab.py:309}.
9. The benchmark README now names the live capture as the source of the MCP result shape and notes that other MCP servers may add fields the hooks do not read {src:tests/benchmark/README.md:82}.

**Constants.** The module holds 18 constants. Listed in `exports`: the ones another file reads by attribute (the five outcome names, `FAMILIES`, `REPO`), checked by searching `tests/benchmark` for `bc.` and `bench_core.` uses. The other 11 are `HERE`, `HOOKS`, `WRITE_HOOK`, `BASH_HOOK`, `POST_HOOK`, `HOOK_TIMEOUT_SECONDS`, `SURFACES`, `IDEALS`, `KINDS`, `FAMILY_SIZES` and `BLOCK_CREDIT`. The README names `FAMILY_SIZES` as something to keep in step when adding a case (a documentation mention, not a code read) {src:tests/benchmark/README.md:90}.

**Inputs without a value check.**
- `case.path` goes into the JSON payload only {src:tests/benchmark/bench_core.py:173}. This module never opens it.
- `case.build()` text goes into the payload as a Bash command {src:tests/benchmark/bench_core.py:183}. This module never runs it. The hook under test receives it.
- Script file names from `case.files()` are checked: the resolved path must stay inside the temp folder, or `ValueError` is raised {src:tests/benchmark/bench_core.py:159-161}.
- The command from the settings file is run without a shell and without any check on its value {src:tests/benchmark/bench_core.py:153}, {src:tests/benchmark/bench_core.py:208}. The settings file is part of the repo.
- No network address or outbound text is produced.

**Shared file writes.** The module writes only inside a temp folder made for the one case, removed when the case ends {src:tests/benchmark/bench_core.py:179-182}. It writes no shared file, so atomicity and two writers do not apply. The hooks it launches may write their own files; that is outside this module.

**Other limits.**
- A hook that is not executable would fail to start and raise an `OSError` that nothing catches {src:tests/benchmark/bench_core.py:95}. The three PHI hook scripts and the vault inject script are committed with mode 100755 (checked 2026-12-24 with `git ls-files -s`).
- `credit` returns 0 for a clean case in every outcome {src:tests/benchmark/bench_core.py:221}. The runner scores clean cases as false alarms instead.
