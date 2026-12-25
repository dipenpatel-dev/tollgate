---
doc_type: shell
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: shell          # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: tollgate
source_file: tests/installer/run.sh    # relative path from repo root, e.g., scripts/setup.sh
status: ACTIVE
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
entry_point: "top-level script body: loads helpers, sets WORK and the exit trap, runs cases t1 to t4, sources eight test files, then runs the docs check, the unit tests and the forbidden stub check"    # function or line that executes when the script runs
requires:          # external commands or tools this script depends on
  - bash
  - dirname
  - mktemp
  - mkdir
  - chmod
  - rm
  - awk
  - find
  - sort
  - xargs
  - cksum
  - grep
  - ls
  - head
  - cat
  - python3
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

The runner for the installer safety tests. It makes a throwaway work folder and a throwaway home, runs four first-party cases that check backup, clean, dry-run and secret handling in `install.sh`, then sources eight larger test files, runs a docs check and the Python unit tests, and prints a pass and fail count. It exits 0 only when nothing failed.

## Dependencies

**Depends on.**
- `tests/installer/helpers.sh`, sourced first; it supplies `clean_inherited_env` and `make_stubs` {src:tests/installer/run.sh:9} {src:tests/installer/run.sh:10} {src:tests/installer/run.sh:39}. Vault copy: [[helpers]]. Repo copy: [helpers](helpers.md).
- `install.sh` at the repo root {src:tests/installer/run.sh:13}. Vault copy: [[install]]. Repo copy: [install](../../install.md).
- Sourced test files, in order. Existing pages are linked:
  - [[test_ins]] ([test_ins](test_ins.md)) {src:tests/installer/run.sh:105}
  - [[test_lifecycle]] ([test_lifecycle](test_lifecycle.md)) {src:tests/installer/run.sh:109}
  - [[test_short_install]] ([test_short_install](test_short_install.md)) {src:tests/installer/run.sh:113}
  - [[test_add_jira]] ([test_add_jira](test_add_jira.md)) {src:tests/installer/run.sh:115}
  - [[test_vault_git]] ([test_vault_git](test_vault_git.md)) {src:tests/installer/run.sh:119}
  - [[test_code_home]] (no doc yet) {src:tests/installer/run.sh:123}
  - [[test_migrate_state]] (no doc yet) {src:tests/installer/run.sh:127}
  - [[test_command_keep]] (no doc yet) {src:tests/installer/run.sh:131}
- `tests/installer/test_docs.sh`, run as a separate process {src:tests/installer/run.sh:136}. Vault copy: [[test_docs]]. Repo copy: [test_docs](test_docs.md).
- Python unit tests found by `unittest discover` in the same folder with the pattern `test_*.py` {src:tests/installer/run.sh:145}. Today that is seven files: `test_code_home.py`, `test_manifest.py`, `test_mcp_pins.py`, `test_merge_settings.py`, `test_migrate_state.py`, `test_python_hint.py` and `test_requirements.py` (listed with `ls` on 2026-12-25). Pages that exist: [[test_manifest]] ([test_manifest](test_manifest.md)), [[test_mcp_pins]] ([test_mcp_pins](test_mcp_pins.md)), [[test_merge_settings]] ([test_merge_settings](test_merge_settings.md)), [[test_python_hint]] ([test_python_hint](test_python_hint.md)), [[test_requirements]] ([test_requirements](test_requirements.md)). `test_code_home.py` and `test_migrate_state.py` share a page name with their `.sh` partners, which have no doc yet.
- Programs listed in `requires`. The unit tests run under `python3 -I` {src:tests/installer/run.sh:145}.

**Used by.** Searched with `git grep` outside `docs/` on 2026-12-25 for `tests/installer/run.sh` and `installer/run`.
- CI: the Ubuntu workflow runs `bash tests/installer/run.sh` on every push and pull request {src:.github/workflows/tests.yml:41} {src:.github/workflows/tests.yml:4} {src:.github/workflows/tests.yml:5} {src:.github/workflows/tests.yml:17}. The macOS workflow runs it on pull requests and by hand {src:.github/workflows/tests-macos.yml:44} {src:.github/workflows/tests-macos.yml:10} {src:.github/workflows/tests-macos.yml:11}.
- `CONTRIBUTING.md` lists it as a command to run before a pull request {src:CONTRIBUTING.md:21}.
- A comment in `install.sh` tells the reader to re-run it after bumping a pinned package version {src:install.sh:2024}. This names the file; nothing calls it.
- No product code calls it (the search above found no other hit).

## Behavior

**Setup.** `set -uo pipefail` without `-e`, so a failing command does not stop the run; failures are counted by `check` {src:tests/installer/run.sh:6}. After `helpers.sh` is sourced, `clean_inherited_env` unsets every inherited `CLAUDE*` and `TOLLGATE_*` variable and a few others {src:tests/installer/run.sh:10} {src:tests/installer/helpers.sh:18} {src:tests/installer/helpers.sh:19}. `TOLLGATE_DIR` is two folders above this file {src:tests/installer/run.sh:12}. `WORK` is a `mktemp -d` folder {src:tests/installer/run.sh:14}, and on exit the trap runs `chmod -R u+rwx` and then `rm -rf` on it so read-only test folders can go {src:tests/installer/run.sh:15}. The script then exports `HOME` as a folder inside `WORK`, so anything that does not set its own home gets a throwaway one {src:tests/installer/run.sh:18} {src:tests/installer/run.sh:19}, and sets `GIT_CONFIG_GLOBAL` and `GIT_CONFIG_NOSYSTEM` so no real git config is read {src:tests/installer/run.sh:20}.

**Helpers.** `check DESC COND` prints PASS or FAIL and bumps a counter; the condition passes only when it is the text `true` {src:tests/installer/run.sh:25-32}. `new_home NAME` makes a fake `~/.claude` with a `CLAUDE.md` and a command file, then calls `make_stubs` {src:tests/installer/run.sh:36} {src:tests/installer/run.sh:37} {src:tests/installer/run.sh:38} {src:tests/installer/run.sh:39}. `make_stubs` writes a `security` stub that logs its arguments, and `node`, `npm`, `npx` and `code` stubs that log to `forbidden.log` and exit 97 {src:tests/installer/helpers.sh:29} {src:tests/installer/helpers.sh:36} {src:tests/installer/helpers.sh:37}.

**Case t1, failed backup in clean mode.** A `bash -c` child pulls `_count_all_files`, `backup_claude_dir` and `clean_claude_dir` out of `install.sh` with `awk` and evaluates them {src:tests/installer/run.sh:53}. It replaces `cp` with a function that fails {src:tests/installer/run.sh:54}, runs the backup, then runs clean {src:tests/installer/run.sh:56} {src:tests/installer/run.sh:57}. The case expects a non-zero result and the fake `~/.claude` files still there {src:tests/installer/run.sh:59} {src:tests/installer/run.sh:60}. This follows `install.sh`: the real backup first tries `cp -rL` {src:install.sh:672}, then a Python fallback that exits 1 unless it found a broken link {src:install.sh:675} {src:install.sh:697}. A failed copy removes the partial backup, blanks `BACKUP_DIR` and returns 1 {src:install.sh:710} {src:install.sh:711} {src:install.sh:712}. The clean function refuses to run without a verified backup {src:install.sh:723} {src:install.sh:724} {src:install.sh:725}. The shell function `cp` does not reach the Python fallback, so t1 depends on that fallback also failing when there is no broken link.

**Case t2, good backup then clean.** Runs both functions in order {src:tests/installer/run.sh:66}; expects exit 0, a backup folder holding the original files, and an empty `~/.claude` {src:tests/installer/run.sh:69} {src:tests/installer/run.sh:70} {src:tests/installer/run.sh:71}. `install.sh` compares file counts in source and copy {src:install.sh:701} {src:install.sh:702} {src:install.sh:703}, and the clean function then deletes and recreates the folder {src:install.sh:727} {src:install.sh:728}.

**Case t2b.** Greps `install.sh` for the sentence "Clean mode needs a backup" {src:tests/installer/run.sh:75} {src:tests/installer/run.sh:76}. That sentence is printed when the full backup fails {src:install.sh:1045}, followed by `exit 1` {src:install.sh:1046}.

**Case t3, dry run.** Takes a checksum of every file under the fake home except its `bin` folder {src:tests/installer/run.sh:80}, pipes two input lines (an empty line, then `c`) into the whole installer run with `--advanced --dry-run` {src:tests/installer/run.sh:81}, takes the checksum again {src:tests/installer/run.sh:82}, and checks exit 0, no change, no `Developer` folder and no `.claude.backup.*` folder, the stub keychain never called, and that the output holds the dry-run "would delete" and "would copy" lines {src:tests/installer/run.sh:83} {src:tests/installer/run.sh:84} {src:tests/installer/run.sh:85} {src:tests/installer/run.sh:86} {src:tests/installer/run.sh:87}. `install.sh` prints those lines in dry-run mode {src:install.sh:720} {src:install.sh:662}.

**Case t4, secret never on the command line.** Three checks. First, no `security add-generic-password` line in `install.sh` has `-w` followed by a value {src:tests/installer/run.sh:90} {src:tests/installer/run.sh:91}. Second, some such line ends with `-w` {src:tests/installer/run.sh:92} {src:tests/installer/run.sh:93}; the line in `cred_store` does {src:install.sh:519}. Third, `cred_store` is extracted and run as `cred_store svc SECRET_VALUE_123` with the stub `security` first on the path and `OS=Darwin`, and the stub log must not contain the secret text {src:tests/installer/run.sh:95} {src:tests/installer/run.sh:96} {src:tests/installer/run.sh:98} {src:tests/installer/run.sh:100} {src:tests/installer/run.sh:101}. `install.sh` explains that a value after `-w` would sit in the process list {src:install.sh:517}.

**Then.** Eight test files are sourced in the order listed under Dependencies {src:tests/installer/run.sh:105} {src:tests/installer/run.sh:109} {src:tests/installer/run.sh:113} {src:tests/installer/run.sh:115} {src:tests/installer/run.sh:119} {src:tests/installer/run.sh:123} {src:tests/installer/run.sh:127} {src:tests/installer/run.sh:131}. `test_docs.sh` runs as its own process; on failure its output is printed and one failing check is counted {src:tests/installer/run.sh:136} {src:tests/installer/run.sh:139}. The unit tests run with standard output discarded and standard error saved, printed only on failure {src:tests/installer/run.sh:145} {src:tests/installer/run.sh:148}. A last check fails if any `forbidden.log` exists anywhere under `WORK` {src:tests/installer/run.sh:152} {src:tests/installer/run.sh:153}. The script prints the counts and exits 0 only when `FAIL` is 0 {src:tests/installer/run.sh:157} {src:tests/installer/run.sh:158}.

## Diagram

```mermaid
flowchart TD
    Start["Set up work folder"] --> Own["Run four own cases"]
    Own --> Files["Source eight test files"]
    Files --> Docs["Run docs check"]
    Docs --> Unit["Run unit tests"]
    Unit --> Stubs["Check forbidden stubs"]
    Stubs --> Count["Print counts"]
    Count --> Zero["Exit 0"]
    Count --> One["Exit 1"]
```

## Notes

- **Dead code and a loose comment.** `load_functions` is defined {src:tests/installer/run.sh:44} and never called; `git grep load_functions` outside `docs/` on 2026-12-25 finds only its definition. Cases t1 and t2 repeat the `awk` extraction inline {src:tests/installer/run.sh:53} {src:tests/installer/run.sh:65}, and the comment above it says it loads only the two backup functions {src:tests/installer/run.sh:43} while its `awk` also prints the file-count helper line {src:tests/installer/run.sh:45}.
- **Code versus description.**
  - The banner printed before the unit tests and the check label both say "settings merge" {src:tests/installer/run.sh:144} {src:tests/installer/run.sh:146}, but `unittest discover` with `test_*.py` runs every Python test in the folder, seven files today {src:tests/installer/run.sh:145}. A failure in the code home, manifest, MCP pin, state migration, Python hint or requirements tests is reported under the label `MRG settings merge unit tests` {src:tests/installer/run.sh:148}.
  - The comment above case t2b says it checks that "clean with unwritable source aborts" {src:tests/installer/run.sh:73}, but the case only searches `install.sh` for a sentence {src:tests/installer/run.sh:75} {src:tests/installer/run.sh:76}.
  - The comment before `test_lifecycle.sh` names the topics of its tests {src:tests/installer/run.sh:107}, and that file's header says LIF-01 to LIF-13 {src:tests/installer/test_lifecycle.sh:2}, yet the file holds checks numbered LIF-15 {src:tests/installer/test_lifecycle.sh:324}. That mismatch sits in the sourced file, not in `run.sh`.
  - The earlier version of this page said t3 gets three answers; the code pipes two lines {src:tests/installer/run.sh:81}.
- **Tests that can pass without proving much.** t2b only checks that a sentence exists in the source {src:tests/installer/run.sh:75} {src:tests/installer/run.sh:76}. The first t4 check passes if `install.sh` had no `add-generic-password` line at all {src:tests/installer/run.sh:90} {src:tests/installer/run.sh:91}. The last t4 check passes when `security.log` does not exist {src:tests/installer/run.sh:100} {src:tests/installer/run.sh:101}, for example if the extracted function failed before calling the stub. t4 forces `OS=Darwin` {src:tests/installer/run.sh:95}, so it tests the macOS branch on every host. The final stub check passes when no installer run happened under `WORK` {src:tests/installer/run.sh:152} {src:tests/installer/run.sh:153}.
- **Inputs reaching a path, command, network address or outbound text without a check.** The `eval` calls run text cut from `install.sh` by `awk` {src:tests/installer/run.sh:45} {src:tests/installer/run.sh:53} {src:tests/installer/run.sh:65} {src:tests/installer/run.sh:96}; the source is the repo under test. The output of `mktemp -d` is not checked for failure or emptiness {src:tests/installer/run.sh:14}. With an empty `WORK`, `rm -rf` in the trap would delete nothing {src:tests/installer/run.sh:15}, but the later `mkdir -p` and `HOME` export would point at a folder under the filesystem root {src:tests/installer/run.sh:18} {src:tests/installer/run.sh:19}. `xargs cksum` splits on spaces, so a work folder path with spaces would break the before and after compare {src:tests/installer/run.sh:80} {src:tests/installer/run.sh:82}. No network address or outbound text is built here.
- **Writes to shared files.** Output files `t3.out`, `docs.out` and `unit.err` are written under `WORK` with plain redirection, no lock {src:tests/installer/run.sh:81} {src:tests/installer/run.sh:136} {src:tests/installer/run.sh:145}. The stub keychain log is appended inside each fake home {src:tests/installer/helpers.sh:29}. Nothing is written outside `WORK`, and two runs get separate `mktemp` folders.
- **OS assumptions.** `find`, `xargs` and `cksum` differ slightly between BSD and GNU; CI runs both {src:.github/workflows/tests.yml:17} {src:.github/workflows/tests-macos.yml:18}. `tests/installer/test_parity.sh` is not sourced here; it is run by hand against a main checkout (searched `git grep test_parity` outside `docs/` on 2026-12-25).
