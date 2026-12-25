---
doc_type: test
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: test           # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/commands/test_commands.py"    # relative path from repo root, e.g., tests/test_assembler.py
status: ACTIVE
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
covers: ["commands/", "hooks/gate_rules.py", "hooks/post-tool-result-scan-phi.py", "docs/variables.md", "docs/gate-lines.md", "tests/leak/scan_leaks.py", "tests/hooks/fake_phi.py", "CLAUDE.md", "docs/"]         # source files under test, relative paths from repo root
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

Rule checks on the command files in `commands/`. The command files are plain Markdown instructions that Claude follows, so these tests read them as text and check the text against rules. The rules cover personal paths, repo files the commands name, variables and brace markers, analysis of named people in the influence command, the words the gate expects in the chain commands, quote safety of the search call, the fixed `tg-` prefix, vault git steps that are printed and never run, clean text (flat ticket paths, flat wiki links, em dashes), the Jira read paragraph, the setup command, the PHI result scan on a Jira tool result, and three text fixes from ticket TG-6. A run on 2026-12-25 in this work tree ran 42 tests and all passed.

## Dependencies

**Depends on.**
- Files read as data: every `commands/*.md` {src:tests/commands/test_commands.py:62} {src:tests/commands/test_commands.py:75}; `docs/variables.md` {src:tests/commands/test_commands.py:122}; `docs/gate-lines.md` {src:tests/commands/test_commands.py:306}; `LICENSE` {src:tests/commands/test_commands.py:198}; `CLAUDE.md` and every Markdown file under `docs/` {src:tests/commands/test_commands.py:593} {src:tests/commands/test_commands.py:595}.
- `hooks/gate_rules.py`, loaded by file path as a module {src:tests/commands/test_commands.py:155} {src:tests/commands/test_commands.py:156} {src:tests/commands/test_commands.py:159}. Page: [[gate_rules]] / [gate_rules](../../hooks/gate_rules.md).
- `tests/leak/scan_leaks.py`, started as a separate process {src:tests/commands/test_commands.py:199} {src:tests/commands/test_commands.py:206}. Page: [[scan_leaks]] / [scan_leaks](../leak/scan_leaks.md).
- `hooks/post-tool-result-scan-phi.py`, started as a separate process with a JSON payload on standard input {src:tests/commands/test_commands.py:561} {src:tests/commands/test_commands.py:563}. Page: [[post-tool-result-scan-phi]] / [post-tool-result-scan-phi](../../hooks/post-tool-result-scan-phi.md).
- `tests/hooks/fake_phi.py`, loaded by file path for its synthetic value builders {src:tests/commands/test_commands.py:569} {src:tests/commands/test_commands.py:572}. Page: [[fake_phi]] / [fake_phi](../hooks/fake_phi.md).
- `bash`, used to run the grounding snippet {src:tests/commands/test_commands.py:357}.
- Environment variables: `TOLLGATE_REQUIRE_SCRIPTS` is read {src:tests/commands/test_commands.py:225}; `TOLLGATE_DENYLIST` is removed from the scanner's environment {src:tests/commands/test_commands.py:201}; `TOLLGATE_HOME` is set for the `bash` child {src:tests/commands/test_commands.py:358}.
- Standard library: `importlib.util`, `json`, `os`, `re`, `shutil`, `subprocess`, `sys`, `tempfile`, `unittest` {src:tests/commands/test_commands.py:11} {src:tests/commands/test_commands.py:19}.
- Overview page: [[commands]] / [commands](../commands.md).

**Used by.**
- Product code: none. Searched `git grep` for `test_commands` and `tests/commands` outside `docs/` and `.git` (2026-12-25); the only hits are the launcher, the two CI workflows below and the test file itself.
- Started by its launcher, which runs every `test_*.py` in its folder {src:tests/commands/run.sh:7}. Page: [[run]] / [run](run.md).
- The launcher is called as a CI step on Linux {src:.github/workflows/tests.yml:50} and on macOS {src:.github/workflows/tests-macos.yml:53}.

## Behavior

**Which files are checked.** `WAVE2` lists 16 commands {src:tests/commands/test_commands.py:24} {src:tests/commands/test_commands.py:27}. `wave2_present` keeps those that exist in `commands/` {src:tests/commands/test_commands.py:67}. `ALL_COMMANDS` lists the 30 shipped commands {src:tests/commands/test_commands.py:31} {src:tests/commands/test_commands.py:36}.

**Rule 1: personal paths (`TestCmd01`).** Each line is scanned for `/Users/name` or `/home/name`, or a `/Volumes/name` path {src:tests/commands/test_commands.py:46}. A name in `GENERIC_NAMES` (such as `user` or `runner`) is skipped {src:tests/commands/test_commands.py:43} {src:tests/commands/test_commands.py:85}. A `/Volumes/` path has no name group, so it always counts {src:tests/commands/test_commands.py:84} {src:tests/commands/test_commands.py:85} {src:tests/commands/test_commands.py:87}. The test asserts no problems for the `WAVE2` commands {src:tests/commands/test_commands.py:215} {src:tests/commands/test_commands.py:216}. A second test checks the pattern matches two sample paths {src:tests/commands/test_commands.py:219} {src:tests/commands/test_commands.py:220}.

**Rule 2: named repo files exist (`TestCmd02`).** Paths under the repo areas (`hooks`, `docs`, `scripts` and so on) are pulled out of each command line {src:tests/commands/test_commands.py:44} {src:tests/commands/test_commands.py:47} {src:tests/commands/test_commands.py:95}. A path with a brace, wildcard, angle bracket or square bracket, or with a trailing slash, is skipped {src:tests/commands/test_commands.py:97} {src:tests/commands/test_commands.py:98}. A path whose last part has no dot is skipped {src:tests/commands/test_commands.py:99} {src:tests/commands/test_commands.py:100}. Paths that begin `scripts/` are held apart from the rest {src:tests/commands/test_commands.py:101} {src:tests/commands/test_commands.py:102}. The others must exist in the repo {src:tests/commands/test_commands.py:111} {src:tests/commands/test_commands.py:112} {src:tests/commands/test_commands.py:113}. Script paths must exist only when `TOLLGATE_REQUIRE_SCRIPTS` is `1` {src:tests/commands/test_commands.py:114} {src:tests/commands/test_commands.py:115} {src:tests/commands/test_commands.py:225}. A second test only writes the script paths and their count to standard error and asserts nothing {src:tests/commands/test_commands.py:229} {src:tests/commands/test_commands.py:235} {src:tests/commands/test_commands.py:237}. A third test proves the pattern extracts `scripts/a/b.py` from a `$TOLLGATE_HOME/` path and finds nothing in a `$TOLLGATE_KNOWLEDGE/` path {src:tests/commands/test_commands.py:240} {src:tests/commands/test_commands.py:241}.

**Rule 3: variables and markers (`TestCmd03`).** Every `$TOLLGATE_*` or `$CLAUDE_DOTFILES` reference must appear in `docs/variables.md` {src:tests/commands/test_commands.py:50} {src:tests/commands/test_commands.py:123} {src:tests/commands/test_commands.py:124} {src:tests/commands/test_commands.py:144} {src:tests/commands/test_commands.py:145}. A brace marker such as `{KEY}` passes if `docs/variables.md` defines it, if it is lower case with digits and underscores (an `_NN` ending is allowed), or if it is `N`, `NN` or `TOTAL` {src:tests/commands/test_commands.py:125} {src:tests/commands/test_commands.py:129} {src:tests/commands/test_commands.py:130} {src:tests/commands/test_commands.py:135}. Small tests prove lower-case markers pass and `PREFIX_UPPER`, `NAME`, `MRN` and `Block` fail {src:tests/commands/test_commands.py:250} {src:tests/commands/test_commands.py:251} {src:tests/commands/test_commands.py:256} {src:tests/commands/test_commands.py:257}. One test proves `docs/variables.md` names four variables and two markers {src:tests/commands/test_commands.py:260} {src:tests/commands/test_commands.py:261} {src:tests/commands/test_commands.py:263} {src:tests/commands/test_commands.py:264}; the markers `{KEY}` and `{INITIALS}` are defined at {src:docs/variables.md:91} {src:docs/variables.md:92}.

**Rule 4: no analysis of named people (`TestCmd04`).** The influence command text is written to a temporary folder as `influence.md`, `LICENSE` is copied beside it, and the leak scanner runs there with an empty deny list; the scan must exit 0 {src:tests/commands/test_commands.py:198} {src:tests/commands/test_commands.py:202} {src:tests/commands/test_commands.py:206} {src:tests/commands/test_commands.py:272} {src:tests/commands/test_commands.py:273} {src:tests/commands/test_commands.py:275}. The test is skipped if the command file is absent {src:tests/commands/test_commands.py:269} {src:tests/commands/test_commands.py:270}. A second test scans made-up bad text and expects exit 1 and the rule code `CMD-04` in the output {src:tests/commands/test_commands.py:278} {src:tests/commands/test_commands.py:284} {src:tests/commands/test_commands.py:285}. The rule lives in the scanner {src:tests/leak/scan_leaks.py:279} {src:tests/leak/scan_leaks.py:289}, which applies it to files named `influence.md` or `tg-influence.md` {src:tests/leak/scan_leaks.py:208}. Both tests write the file as `influence.md` {src:tests/commands/test_commands.py:272} {src:tests/commands/test_commands.py:281}, so only the first name is exercised.

**Rule 5: gate words (`TestCmd05`).** The test loads the gate's constants once for the class {src:tests/commands/test_commands.py:291}. The requirements are one group per label {src:tests/commands/test_commands.py:165}: the spec command needs the spec status word and the spec state word {src:tests/commands/test_commands.py:166}; the design command needs the drafting word, the design status word and the design state word {src:tests/commands/test_commands.py:168} {src:tests/commands/test_commands.py:169} {src:tests/commands/test_commands.py:170}; the dev command needs the in-development state word and the finished-development state word {src:tests/commands/test_commands.py:172}; the qa command needs at least one of the two validation status words {src:tests/commands/test_commands.py:173}. A word counts when it appears as a whole word on a line that also contains "status" or "state", ignoring case {src:tests/commands/test_commands.py:179} {src:tests/commands/test_commands.py:181}. The words come from the gate file {src:hooks/gate_rules.py:32} {src:hooks/gate_rules.py:33} {src:hooks/gate_rules.py:34} {src:hooks/gate_rules.py:35} {src:hooks/gate_rules.py:36} {src:hooks/gate_rules.py:37} {src:hooks/gate_rules.py:38}. The design drafting word is hard-coded in the test, not taken from the gate {src:tests/commands/test_commands.py:168}, and a separate test checks `docs/gate-lines.md` names it {src:tests/commands/test_commands.py:306} {src:docs/gate-lines.md:33}. Another test requires every constant to be upper case and underscores {src:tests/commands/test_commands.py:301} {src:tests/commands/test_commands.py:303}.

**Known gaps (`TestKnownGaps`).** Commands outside `WAVE2` {src:tests/commands/test_commands.py:71} get rules 1 to 3 too, with script paths not required {src:tests/commands/test_commands.py:314}. A failing command fails the run unless it is in `KNOWN_GAPS`, which is an empty set {src:tests/commands/test_commands.py:41} {src:tests/commands/test_commands.py:318}.

**Quote-safe search call (`TestGroundingQuoteSafe`).** The dev and qa commands each hold a `bash` block that passes the query through a quoted here-document {src:commands/tg-dev.md:120} {src:commands/tg-qa.md:90}. The first test extracts that block with a pattern that needs a `bash` fence starting with the `tg-search ground` call {src:tests/commands/test_commands.py:331} {src:tests/commands/test_commands.py:332}. It checks the block has no single-quoted query, uses `<<'TG_QUERY'`, and calls the search with `'{skill}' -` {src:tests/commands/test_commands.py:338} {src:tests/commands/test_commands.py:339} {src:tests/commands/test_commands.py:340}. The second test, for each of the two commands and each of three queries (one full of quotes and shell syntax, one plain, one ending in an apostrophe) {src:tests/commands/test_commands.py:326} {src:tests/commands/test_commands.py:327}, builds a stand-in `tg-search` script in a temporary folder that records its arguments and input {src:tests/commands/test_commands.py:351} {src:tests/commands/test_commands.py:353}, fills in `{skill}` and `{query}` {src:tests/commands/test_commands.py:355}, runs the block with `bash -c` {src:tests/commands/test_commands.py:357}, and asserts the exit code is 0, no marker file appears, and the query arrives as one unchanged argument after `ground`, the skill name and `-` {src:tests/commands/test_commands.py:359} {src:tests/commands/test_commands.py:360} {src:tests/commands/test_commands.py:363}.

**Fixed prefix (`TestFixedPrefix`).**
- The command files must be exactly the 30 listed {src:tests/commands/test_commands.py:370} {src:tests/commands/test_commands.py:371}.
- No line may hold `{prefix}`, `PREFIX_UPPER` or `$PREFIX` {src:tests/commands/test_commands.py:377}.
- Every `/tg-name` mentioned must be a real command; the pattern skips a slash that follows a word character, dot, slash, brace, dollar, tilde or hyphen {src:tests/commands/test_commands.py:385} {src:tests/commands/test_commands.py:386}.
- No line may call search through an interpreter and a script path, or name `TOLLGATE_PYTHON` {src:tests/commands/test_commands.py:394}.
- The close command may not hold `git add`, `commit` or `push` inside a `bash` block {src:tests/commands/test_commands.py:407} {src:tests/commands/test_commands.py:409}. It must also name `session_cost.py` {src:tests/commands/test_commands.py:411} {src:commands/tg-close.md:71}.

**Vault git step (`TestVaultGitStep`).** The tests cover the close, dev and qa commands. The helper that walks fenced blocks only recognises a fence that starts at column 0 {src:tests/commands/test_commands.py:429} {src:tests/commands/test_commands.py:434}.
- Each command names the vault-mode lookup {src:tests/commands/test_commands.py:438} {src:commands/tg-close.md:270} {src:commands/tg-dev.md:470} {src:commands/tg-qa.md:693}.
- Each describes the three modes with fixed phrases and says "Never run them" {src:tests/commands/test_commands.py:443} {src:tests/commands/test_commands.py:444} {src:commands/tg-close.md:271} {src:commands/tg-close.md:275}.
- No block of kind `bash`, `sh`, `shell`, `zsh` or `console` holds a vault git write (`add`, `commit`, `push`) or read (`status`, `diff`) line {src:tests/commands/test_commands.py:417} {src:tests/commands/test_commands.py:418} {src:tests/commands/test_commands.py:419} {src:tests/commands/test_commands.py:450} {src:tests/commands/test_commands.py:451}.
- A vault git write line may appear only in a block of kind `text`, and the text `git -C {vault} push` must be present {src:tests/commands/test_commands.py:458} {src:tests/commands/test_commands.py:459} {src:tests/commands/test_commands.py:460} {src:commands/tg-close.md:280}.
- Dev and qa must not contain three named old phrases {src:tests/commands/test_commands.py:465} {src:tests/commands/test_commands.py:466} {src:tests/commands/test_commands.py:467}.
- Dev must keep three code-repo git steps {src:tests/commands/test_commands.py:471} {src:tests/commands/test_commands.py:472} {src:tests/commands/test_commands.py:473} {src:commands/tg-dev.md:404} {src:commands/tg-dev.md:405} {src:commands/tg-dev.md:406}.
- Close must scan the files it wrote, not the vault history {src:tests/commands/test_commands.py:478} {src:tests/commands/test_commands.py:479} {src:commands/tg-close.md:265}.

**Clean text (`TestCmdCleanText`).** Three tests cover every command in `ALL_COMMANDS` except `tg-doc-gen` {src:tests/commands/test_commands.py:489} {src:tests/commands/test_commands.py:490}:
- No flat ticket path, meaning `{tickets}/` followed by `[` or `{KEY}` {src:tests/commands/test_commands.py:485} {src:tests/commands/test_commands.py:498}.
- No flat wiki link start `[[02-tickets/{KEY}/` {src:tests/commands/test_commands.py:486} {src:tests/commands/test_commands.py:502}.
- No em dash character {src:tests/commands/test_commands.py:487} {src:tests/commands/test_commands.py:506}.
A fourth test covers only the spec and design commands: each must name the vault git lookup and must not contain the phrase "The owner commits." {src:tests/commands/test_commands.py:509} {src:tests/commands/test_commands.py:510} {src:tests/commands/test_commands.py:511}. The lookup line is present in both {src:commands/tg-spec.md:486} {src:commands/tg-arch.md:552}.

**Jira read paragraph (`TestJiraUse`).** `JIRA_COMMANDS` lists 12 commands {src:tests/commands/test_commands.py:520} {src:tests/commands/test_commands.py:521}. Each must hold the fixed paragraph `JIRA_PARAGRAPH` as one whole line, exactly once {src:tests/commands/test_commands.py:514} {src:tests/commands/test_commands.py:532}. For example, the paragraph is line 24 of the ticket command {src:commands/tg-ticket.md:24}. No command may match a pattern that says the tracker is reached only through a connector {src:tests/commands/test_commands.py:522} {src:tests/commands/test_commands.py:536}. The explore command must carry the Slack fallback text that names the advanced installer flag {src:tests/commands/test_commands.py:539} {src:commands/tg-explore.md:55}.

**Setup command (`TestSetupCommand`).** The setup command must hold the token refusal sentence word for word {src:tests/commands/test_commands.py:545} {src:tests/commands/test_commands.py:546} {src:commands/tg-setup.md:22}. It must print three installer commands (`--add jira`, `--with-venv`, `--advanced`) each in its own `text` block {src:tests/commands/test_commands.py:550} {src:tests/commands/test_commands.py:551} {src:commands/tg-setup.md:47} {src:commands/tg-setup.md:55} {src:commands/tg-setup.md:61}. The only `bash` block must be the status script call {src:tests/commands/test_commands.py:552} {src:tests/commands/test_commands.py:553} {src:commands/tg-setup.md:29}. It must say never to run the installer {src:tests/commands/test_commands.py:554} {src:commands/tg-setup.md:20}.

**PHI result scan on a Jira result (`TestResultScanOnJira`).** The helper feeds the hook a payload whose tool name and text are given, asserts exit 0, and returns standard output with the tool name replaced by a fixed word {src:tests/commands/test_commands.py:562} {src:tests/commands/test_commands.py:563} {src:tests/commands/test_commands.py:565} {src:tests/commands/test_commands.py:566}. The test builds text from a synthetic national-id-shaped value and a synthetic record-number-shaped value made by `fake_phi` {src:tests/commands/test_commands.py:573}, scans it under an Atlassian tool name, asserts the output mentions PHI {src:tests/commands/test_commands.py:574} {src:tests/commands/test_commands.py:575}, and asserts the output equals the output for the `Bash` tool {src:tests/commands/test_commands.py:576}.

**TG-6 text fixes (`TestTextFixesTg6`).**
- The close command must not hold the old project-hash placeholder and must name `{memory}` {src:tests/commands/test_commands.py:588} {src:tests/commands/test_commands.py:589} {src:tests/commands/test_commands.py:590} {src:commands/tg-close.md:3}.
- No file among `CLAUDE.md` and every Markdown file under `commands/` and `docs/` may contain the old Databricks learning folder path {src:tests/commands/test_commands.py:593} {src:tests/commands/test_commands.py:594} {src:tests/commands/test_commands.py:595} {src:tests/commands/test_commands.py:600} {src:tests/commands/test_commands.py:602}. This page is under `docs/`, so it must never spell that path.
- The ticket command must show `PROJ` for `PROJ-312` and not the old `S` example {src:tests/commands/test_commands.py:606} {src:tests/commands/test_commands.py:607} {src:commands/tg-ticket.md:200}.

## Diagram

The one multi-step fixture is the stand-in search script in the quote-safe test.

```mermaid
flowchart TD
    Temp["Make temp folder"] --> Stub["Write stand-in search script"]
    Stub --> Snip["Take snippet from command"]
    Snip --> Run["Run snippet in bash"]
    Run --> Rec["Stand-in records arguments"]
    Rec --> Cmp["Compare with query"]
    Run --> Mark["Check marker file absent"]
```

## Notes

**Code and description disagree.**
- The first line says the file holds "CMD-01 to CMD-05" tests {src:tests/commands/test_commands.py:1}. It also holds classes with no CMD number {src:tests/commands/test_commands.py:321} {src:tests/commands/test_commands.py:366} {src:tests/commands/test_commands.py:414} {src:tests/commands/test_commands.py:482} {src:tests/commands/test_commands.py:526} {src:tests/commands/test_commands.py:542} {src:tests/commands/test_commands.py:557} {src:tests/commands/test_commands.py:579}.
- The header says `TOLLGATE_REQUIRE_SCRIPTS=1` makes "every `$TOLLGATE_HOME/scripts/...` path" required {src:tests/commands/test_commands.py:4} {src:tests/commands/test_commands.py:5}. The code matches any `scripts/...` path with or without the variable prefix {src:tests/commands/test_commands.py:48} {src:tests/commands/test_commands.py:101}.
- `placeholder_ok` says a marker passes if lower case, digits or underscore {src:tests/commands/test_commands.py:134}. The pattern also accepts a lower-case word ending in `_NN` {src:tests/commands/test_commands.py:130}.
- The `TestFixedPrefix` docstring says "No per-install placeholder is left" {src:tests/commands/test_commands.py:367}. The test looks only for `{prefix}`, `PREFIX_UPPER` and `$PREFIX` {src:tests/commands/test_commands.py:377}.
- The `TestCmdCleanText` docstring names only the three text rules {src:tests/commands/test_commands.py:483}. The class also holds a fourth test about the vault git lookup {src:tests/commands/test_commands.py:508}.
- Two close-command tests use different rules for what counts as a runnable block: only `bash` in one {src:tests/commands/test_commands.py:407}, five kinds in the other {src:tests/commands/test_commands.py:419}.
- The docstring of `TestGroundingQuoteSafe` holds an author and date line {src:tests/commands/test_commands.py:324}. It names a person, so this page does not copy it.

**Tests that cannot fail or are weak.**
- `test_script_paths_reported` has no assertion {src:tests/commands/test_commands.py:229} {src:tests/commands/test_commands.py:237}.
- `test_detector_flags_personal_path` and `test_detector_finds_paths` test patterns against sample strings, not any command file {src:tests/commands/test_commands.py:218} {src:tests/commands/test_commands.py:239}.
- `test_exactly_the_shipped_commands` compares the folder to a list kept in the same file and asserts the list length is 30, so adding a command means editing the test {src:tests/commands/test_commands.py:370} {src:tests/commands/test_commands.py:371}.
- Several tests loop only over files that exist and pass with no files {src:tests/commands/test_commands.py:67} {src:tests/commands/test_commands.py:296}.
- The gate-word test passes when the word is on any line containing "status" or "state" (a plain substring match, so "statement" also counts), not necessarily the line that writes the status {src:tests/commands/test_commands.py:181}.
- A rule 2 path with no dot in its last part is never checked, so folder references are not verified {src:tests/commands/test_commands.py:99} {src:tests/commands/test_commands.py:100}.
- The flat ticket path test matches only `{tickets}/` followed by `[` or `{KEY}`; other flat shapes pass {src:tests/commands/test_commands.py:485}.
- The quote-safe test removes ` 2>/dev/null` from the block before running it, so that redirect is not exercised {src:tests/commands/test_commands.py:356}.
- The Jira result scan test checks only that the word PHI appears and that two outputs match {src:tests/commands/test_commands.py:575} {src:tests/commands/test_commands.py:576}.

**Machine and version dependence.**
- The stand-in search script starts with `#!` plus the running interpreter's path {src:tests/commands/test_commands.py:353}, so an interpreter path with a space can break it.
- Needs `bash` on `PATH` {src:tests/commands/test_commands.py:357}.
- The loop opens a result file without closing it, which raises a resource warning in a run {src:tests/commands/test_commands.py:362}. It also repeats `import json` inside the loop though `json` is imported at the top {src:tests/commands/test_commands.py:12} {src:tests/commands/test_commands.py:361}.
- Needs a `LICENSE` file at the repo root {src:tests/commands/test_commands.py:198}.
- `capture_output` and `text=` need Python 3.7 or newer {src:tests/commands/test_commands.py:207}.
- No personal path is used.

**Inputs with no check.** The hostile queries are built by the test itself {src:tests/commands/test_commands.py:326}. The one outside input, `TOLLGATE_REQUIRE_SCRIPTS`, is compared to the text `1` {src:tests/commands/test_commands.py:225}. The code run in `bash -c` is text taken from a command file, with `{skill}` and `{query}` replaced {src:tests/commands/test_commands.py:355} {src:tests/commands/test_commands.py:357}, so a changed command file changes what the test runs; the only check on it is the earlier pattern match and three string assertions {src:tests/commands/test_commands.py:331} {src:tests/commands/test_commands.py:340}.

**Writes to shared files.** None. The tests write only to temporary folders and one temporary deny-list file, which a `finally` block removes {src:tests/commands/test_commands.py:202} {src:tests/commands/test_commands.py:209}. The scanner test copies `LICENSE` into a temporary folder {src:tests/commands/test_commands.py:198}. The stand-in script and its output file live in a temporary folder per query {src:tests/commands/test_commands.py:345} {src:tests/commands/test_commands.py:352}. The Jira scan test runs the hook with input on standard input and reads only its output {src:tests/commands/test_commands.py:563} {src:tests/commands/test_commands.py:564}; the hook source holds no file open or write call (searched `hooks/post-tool-result-scan-phi.py` for `open(`, `write` and `mkdir`, 2026-12-25, only standard error writes found).
