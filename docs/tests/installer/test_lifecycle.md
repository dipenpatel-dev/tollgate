---
doc_type: shell
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: shell          # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/installer/test_lifecycle.sh"    # relative path from repo root, e.g., scripts/setup.sh
status: ACTIVE
last_updated: 2026-12-25
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
entry_point: "source of helpers.sh, then make_repo_copy, then the LIF-01 block"    # function or line that executes when the script runs
requires: ["bash", "python3", "grep", "ls", "diff", "sed", "readlink", "uname", "wc", "tr", "cat", "head", "tail", "sort", "dirname", "chmod", "mkdir", "rm"]       # external commands or tools this script depends on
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

This script holds the installer lifecycle tests (LIF-01 to LIF-15): what the installer does on a second run, how it handles dropped or renamed files, uninstall, backup pruning, the Claude Code version check, the Python environment step, the nightly job, the local search model and the upgrade from a skill prefix. It is not run on its own. The installer test runner sources it and supplies the `check` function, `WORK` and `TOLLGATE_DIR` {src:tests/installer/test_lifecycle.sh:2-3}. It prints `PASS` and `FAIL` lines through that runner and writes only under a temporary work folder.

## Dependencies

**Depends on.**
- [[helpers]] ([helpers](helpers.md)): the throwaway-home helpers (`new_world`, `run_install`, `snapshot`, `clone_repo`, `seed_user_settings`, `user_settings_survive`, `state_home`, `code_home`, `bak_prefix`, `make_repo_copy`), sourced on the first line of code {src:tests/installer/test_lifecycle.sh:9}.
- [[run]] ([run](run.md)): the runner that defines `TOLLGATE_DIR`, `WORK` and `check` before it sources this file {src:tests/installer/run.sh:12} {src:tests/installer/run.sh:14} {src:tests/installer/run.sh:25-32}.
- `install.sh` in the repo root, started by `run_install` from a private copy of the repo {src:tests/installer/helpers.sh:87-90}. Its helper programs are also exercised: [[manifest]] ([manifest](../../installer/manifest.md)) {src:install.sh:1684}, [[merge_settings]] ([merge_settings](../../installer/merge_settings.md)) {src:install.sh:2375}, [[setup_venv]] ([setup_venv](../../scripts/core/setup_venv.md)) {src:scripts/core/setup_venv.sh:52} and [[paths]] ([paths](../../scripts/core/paths.md)) {src:install.sh:1465}.
- Commands: `python3` (also with `-I`) {src:tests/installer/test_lifecycle.sh:44}, `grep`, `ls`, `diff` {src:tests/installer/test_lifecycle.sh:40}, `sed` {src:tests/installer/test_lifecycle.sh:160}, `readlink` {src:tests/installer/test_lifecycle.sh:164}, `uname` {src:tests/installer/test_lifecycle.sh:254}, `wc` {src:tests/installer/test_lifecycle.sh:137}, `tr` {src:tests/installer/test_lifecycle.sh:137}, `head`, `tail`, `sort`, `cat`, `dirname`, `chmod`.
- Environment variables it sets for the code under test: `INSTALL_REPO` {src:tests/installer/test_lifecycle.sh:58}, `RUN_PATH` {src:tests/installer/test_lifecycle.sh:193}, `TOLLGATE_BASE_PYTHON` {src:tests/installer/test_lifecycle.sh:234}, `TOLLGATE_CRON_LAUNCHER` {src:tests/installer/test_lifecycle.sh:260}, `TOLLGATE_DOWNLOAD_MODEL` {src:tests/installer/test_lifecycle.sh:290} and `MODEL_FAIL` {src:tests/installer/test_lifecycle.sh:295}. The stub base Python reads `MODEL_FAIL`, not the installer {src:tests/installer/test_lifecycle.sh:275}.

**Used by.**
- Product code: none. Searched the whole work tree except `.git` and `docs/` for `test_lifecycle` (2026-12-25); the only hit outside this file is the runner.
- Tests: sourced by the installer runner {src:tests/installer/run.sh:109}. CI runs that runner on Linux {src:.github/workflows/tests.yml:41} and on macOS {src:.github/workflows/tests-macos.yml:44}.

## Behavior

Every install runs in a throwaway home made by `new_world`, against a copy of the repo made by `make_repo_copy` {src:tests/installer/test_lifecycle.sh:10} {src:tests/installer/helpers.sh:45-50}. The `inst` shortcut adds the fixed answers (name, vault, initials, ticket prefix) and runs non-interactively {src:tests/installer/test_lifecycle.sh:16}. Each block ends in one or more `check` lines; a check passes only when its command text prints `true` {src:tests/installer/run.sh:27}.

| Block | Scenario and what it proves |
|---|---|
| LIF-01 | A second run with a user's own command file present exits 0, the settings merge still ran (the output holds a settings message), the file is untouched, nothing is copied into the repo copy or the code folder, and the file is not in the manifest {src:tests/installer/test_lifecycle.sh:19-31}. The installer lists only the files it ships from `commands/` {src:install.sh:1633} {src:install.sh:1684}. |
| LIF-02 | A second run changes no file (a sorted list of checksums is compared), the installed-version file equals `VERSION`, the manifest names the commands, hooks, version and env, and no full `.claude` backup is made on an update {src:tests/installer/test_lifecycle.sh:33-51}. The installer skips the full copy when a manifest exists in migrate mode {src:install.sh:1039-1040}. |
| LIF-03 | A command dropped upstream is removed from the home and saved under `config/removed`; a rename is one removal plus one add; a user's own command is never removed {src:tests/installer/test_lifecycle.sh:53-70}. The sync step removes only names the manifest listed and moves them into the backup folder {src:installer/manifest.py:217-223} {src:installer/manifest.py:197-211}. |
| LIF-04 | A hook dropped from the settings template leaves the installed settings on the next run, while the user's own hooks and keys survive {src:tests/installer/test_lifecycle.sh:72-101}. The merge drops hooks the manifest says Tollgate added earlier, then appends the template's groups {src:installer/merge_settings.py:137-152}. |
| LIF-05 | `--uninstall` removes only manifest entries: user settings survive, no Tollgate hook is left, command files are gone but saved, the notes folder and saved answers stay, a settings backup exists, a second uninstall with no manifest exits 0, and `--dry-run` changes nothing {src:tests/installer/test_lifecycle.sh:103-124}. The installer prints a note and exits 0 when there is no manifest {src:install.sh:375-378}, and prints the plan and exits 0 on `--dry-run` {src:install.sh:379-384}. |
| LIF-06 | Five fake full backups and five per-file `.bak` copies are pruned to the newest three; folders with other names are never deleted {src:tests/installer/test_lifecycle.sh:126-143}. The run uses `--replace-commands` because an edited skill is otherwise kept {src:tests/installer/test_lifecycle.sh:135-136} {src:install.sh:1663-1667}. The installer keeps 3 {src:install.sh:9}, prunes full copies on every run {src:install.sh:1048}, deletes only folder names ending in 14 digits {src:install.sh:648}, and treats per-file backups the same way {src:install.sh:638}. |
| LIF-07 | An edited cursor rule is backed up as `.bak` and then replaced {src:tests/installer/test_lifecycle.sh:145-152}. The rule is rendered beside the target and moved in through `install_rendered`, which backs up a different file first {src:install.sh:1701-1711} {src:install.sh:733-738}. |
| LIF-08 | A private memory note in another project folder is not copied into the state memory folder or the repo copy, the memory link uses a slug where every character that is not a letter or digit becomes `-`, and `.gitignore` ignores the memory folder while `templates/MEMORY.md` exists {src:tests/installer/test_lifecycle.sh:154-166}. The slug rule is one `sed` {src:install.sh:1572}; the link is made by `symlink` {src:install.sh:1600}; the ignore line is `/memory/` {src:.gitignore:8}. |
| LIF-09 | A line added to the paths file changes the folder the installer creates, and `install.sh` no longer holds `VAULT_DIRS` {src:tests/installer/test_lifecycle.sh:168-174}. The folder list comes from `scripts/core/paths.py dirs` {src:install.sh:1465}. The file format is `name: value` lines {src:scripts/core/paths.py:86-91}. |
| LIF-10 | The Claude Code version check: a newer version gives no warning; older (also an older major version) warns that hooks will not fail closed and still installs; missing Claude Code warns; `--strict` exits 1 and leaves no `settings.json` for older or missing, and passes at exactly the minimum {src:tests/installer/test_lifecycle.sh:176-206}. The installer holds the minimum {src:install.sh:8}, compares versions as plain integers {src:install.sh:878}, prints the two warnings {src:install.sh:885-887} {src:install.sh:890-891}, and stops under `--strict` when the status is not ok {src:install.sh:894-896}. |
| LIF-11 | `--help` exits 0, mentions eleven named flags and writes nothing under `.claude`; an unknown flag exits 2 and writes nothing {src:tests/installer/test_lifecycle.sh:208-217}. The installer exits 0 after help {src:install.sh:108} and 2 on an unknown flag {src:install.sh:129}. |
| LIF-12 | With a stub base Python and a stub `pip`, `--with-venv` builds the venv, installs `scripts/requirements.txt` with the venv's `pip`, adds no model package, runs the index build with the venv Python, and sets `TOLLGATE_PYTHON` in settings; `--skip-venv` builds nothing; no flag builds nothing {src:tests/installer/test_lifecycle.sh:219-251}. `setup_venv.sh` uses `TOLLGATE_BASE_PYTHON` and installs the requirements file {src:scripts/core/setup_venv.sh:17} {src:scripts/core/setup_venv.sh:57}. The index build runs `build_index.py` through `rebuild.sh` with the venv Python {src:scripts/search/rebuild.sh:14} {src:scripts/search/rebuild.sh:22}. The installer passes `TOLLGATE_PYTHON` to the settings merge {src:install.sh:2374}. `--skip-venv` wins first {src:install.sh:2243-2244}. The test passes no `--advanced`, so the short setup applies and builds no venv without a flag {src:install.sh:40} {src:install.sh:2249-2250}. |
| LIF-13 | On macOS only: no flag means no job file and no launcher call; `--with-cron` writes the job file and calls the stub launcher with `bootstrap`; the manifest records the job; `--uninstall` removes the file and calls `bootout` {src:tests/installer/test_lifecycle.sh:253-267}. The installer reads the launcher from `TOLLGATE_CRON_LAUNCHER` {src:install.sh:2278}, records the job in the manifest {src:install.sh:2279} and removes it again on uninstall {src:install.sh:391-395}. |
| LIF-14 | The local embedding model step: skipped without a yes; `TOLLGATE_DOWNLOAD_MODEL=1` installs `sentence-transformers` and runs the download script with `--yes-download`; a failing install prints one line and the install still finishes and builds the index; `=0` skips {src:tests/installer/test_lifecycle.sh:269-301}. The logic is in `offer_local_model` {src:install.sh:2160-2162} {src:install.sh:2165-2167} {src:install.sh:2176-2183}. |
| LIF-15 | An install that used a skill prefix is upgraded to the fixed `tg-` names: old command files the manifest lists are removed and backed up, look-alike user files survive, one profile block with no prefix replaces the old one, and a later uninstall leaves the user's commands {src:tests/installer/test_lifecycle.sh:303-329}. Old profile blocks are found by the `# Tollgate (` start {src:install.sh:2122}; the new marker has no prefix {src:install.sh:2100}. |

Stubs used: a `security` stub, `launchctl`, a `claude` that only reports a version, and failing `node`, `npm`, `npx` and `code` {src:tests/installer/helpers.sh:29-38}; a stub launcher {src:tests/installer/test_lifecycle.sh:256}; a stub base Python that builds a fake venv with logging `pip` and `python3` {src:tests/installer/test_lifecycle.sh:221-232}; and fake `claude` scripts {src:tests/installer/test_lifecycle.sh:177}. So the venv, model and cron checks prove the call shape, not that a real `pip` or `launchctl` works.

## Diagram

None: the file is a list of independent scenarios run top to bottom, with no branching beyond one macOS-only block and one skip path.

## Notes

**Where the file and its own description disagree.**
- The header says the tests are LIF-01 to LIF-13 {src:tests/installer/test_lifecycle.sh:2}, but the file also holds LIF-14 {src:tests/installer/test_lifecycle.sh:269} and LIF-15 {src:tests/installer/test_lifecycle.sh:303}.
- The banner printed at the start names update path, manifest, backups, uninstall, version, venv and cron {src:tests/installer/test_lifecycle.sh:12}; it leaves out the model step and the prefix upgrade.
- The `Date:` header line is empty {src:tests/installer/test_lifecycle.sh:6}.
- The LIF-11 check says the help lists "every flag", but the loop names only eleven {src:tests/installer/test_lifecycle.sh:212}. The help also lists `--vault-git`, `--initials`, `--ticket-prefix`, `--name`, `--add` and `--rollback` {src:install.sh:65-69} {src:install.sh:76}; the test does not look for them.
- The LIF-14 check name says a failed model install prints "one clear line" {src:tests/installer/test_lifecycle.sh:297}, but the installer prints two lines on that path, a note and a retry hint {src:install.sh:2181-2182}. The check only looks for the first.
- The LIF-01 check for "settings merge still ran" accepts either of two texts {src:tests/installer/test_lifecycle.sh:27}. The installer prints "Settings merged" after every successful merge, even when the merge script reported nothing to write {src:install.sh:2386} {src:installer/merge_settings.py:462}. So that check passes whenever the merge step finishes.

**Dead or odd lines.** The helper `_flags` {src:tests/installer/test_lifecycle.sh:14} is never called (searched `tests/installer` for `_flags`, 2026-12-25). The line `echo "mine" > /dev/null` {src:tests/installer/test_lifecycle.sh:57} has no effect. The command on line 186 ends in a stray `;` {src:tests/installer/test_lifecycle.sh:186}.

**Checks that cannot fail or depend on the machine.**
- LIF-10 prints a `PASS` named "skipped" when a real `claude` is on the minimal test path {src:tests/installer/test_lifecycle.sh:190-191}. That line always passes.
- LIF-13 is skipped on anything but macOS {src:tests/installer/test_lifecycle.sh:254}. The Linux CI job therefore never runs it {src:.github/workflows/tests.yml:17}.
- LIF-10 uses the machine's `python3` location to build a minimal PATH {src:tests/installer/test_lifecycle.sh:188-189}.
- LIF-04 picks the first hook in the settings template with a `/hooks/` command {src:tests/installer/test_lifecycle.sh:77-85}; if the template changes shape the "before" count check can fail for a reason unrelated to the installer.
- LIF-02 and LIF-08 read the real repo's `VERSION` and `.gitignore`, not the copy {src:tests/installer/test_lifecycle.sh:42} {src:tests/installer/test_lifecycle.sh:166}.
- The `--strict` checks look only for a missing `settings.json` {src:tests/installer/test_lifecycle.sh:199} {src:tests/installer/test_lifecycle.sh:203}. The installer can create the state folder earlier in a migration run {src:install.sh:458}, so "before anything is written" is not fully proved.

**Unchecked inputs.** The only inputs are constants and paths built under `$WORK`. Nothing from outside reaches a command or network address; the `claude` and `python3` names come from the test's own PATH {src:tests/installer/test_lifecycle.sh:189}. The tests never call the network, since the base Python and the launcher are stubs {src:tests/installer/test_lifecycle.sh:221} {src:tests/installer/test_lifecycle.sh:256}.

**Shared-file writes.** All writes go to the temporary `$WORK` folder, which the runner removes on exit {src:tests/installer/run.sh:15}. Each scenario has its own home, so no two writers meet. The clone and copy helpers read the real repo and write only into `$WORK` {src:tests/installer/helpers.sh:49} {src:tests/installer/helpers.sh:56}.
