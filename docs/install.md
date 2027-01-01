---
doc_type: shell
catalog_type: code_doc
doc_role: shell
indexable: true
indexed: null
repo: "tollgate"
source_file: "install.sh"
status: ACTIVE
last_updated: 2026-11-30
scores: []
entry_point: "top to bottom script body, starting at the welcome banner"
requires: [bash, python3 3.12+, git, uname, sed, awk, find, cmp, security (macOS), secret-tool (optional, Linux), claude CLI (optional), npx (optional), pip (optional), launchctl (optional, macOS)]
tags: [installer, setup]
links: []
---

## Purpose

One time setup for a new machine, and the same script updates and removes an install. By default it asks two questions (and one more about an existing `CLAUDE.md`), and `--advanced` asks the rest. It creates the notes vault and working folders, installs the command files (`commands/tg-*.md`) and a personal `CLAUDE.md`, optionally connects Jira, Notion and Slack, adds an environment block to the shell profile, merges the hooks into `~/.claude/settings.json`, and optionally builds the Python environment, the vault search index and a nightly index job. {src:install.sh:1} It records what it installed in a manifest, so an update removes what upstream dropped and `--uninstall` removes only Tollgate's own entries. {src:install.sh:26} It is safe to run again: it backs files up and skips work already done. {src:install.sh:3}

## Dependencies

| Need | Use |
|---|---|
| `python3` 3.12 or newer | Checked by running it, not by `command -v`, because the macOS stub exists but fails. Exit 1 if it fails {src:install.sh:175} {src:install.sh:182}. The message says what was found (or that no working `python3` exists) {src:install.sh:177}, that `python3 --version` must print 3.12 or newer {src:install.sh:178}, to put the 3.12 folder first on `PATH` and re-run {src:install.sh:179}, then gives a macOS line (`brew install python@3.12`, then use the `python3` in brew's bin folder) {src:install.sh:180} and a Linux line (install `python3.12`; deadsnakes on Ubuntu, pyenv or uv elsewhere; see [prerequisites](prerequisites.md)) {src:install.sh:181}. The installer does not take `TOLLGATE_PYTHON` as an input to choose its Python: it checks the `python3` on `PATH` {src:install.sh:175}. It only writes the name for the venv python it finds, see Environment variables below {src:install.sh:1946}. The test runners do read it, see Notes |
| `installer/merge_settings.py` and `settings.json` | The settings merge {src:install.sh:1947}. See [merge_settings](installer/merge_settings.md) and [settings](settings.md) |
| `installer/manifest.py` | Records the installed command files, the scheduled job and the version in `<state>/config/manifest.json` {src:install.sh:1312} |
| `installer/code_home.py` | Copies Tollgate into its fixed code folder, keeps the previous copy and rolls back to it. See [code_home](installer/code_home.md) |
| `installer/migrate_state.py` | Copies the state of an older install into the state folder, once. See [migrate_state](installer/migrate_state.md) |
| `scripts/core/paths.py` | The one table of vault folder names. The installer takes the folder list from it {src:install.sh:1164} |
| `scripts/core/tg_path` | Prints the meetings folder written to the profile and `CLAUDE.md` {src:install.sh:1053-1054}, and the state folder used to find an existing venv {src:install.sh:231-232} {src:install.sh:1750-1751}. See [tg_path](scripts/core/tg_path.md) |
| `git` | Optional. Scripts folder tracking, repo cloning and `git init` on the vault. Skipped with a note if missing {src:install.sh:1191} |
| `security` (macOS), `secret-tool` (Linux), `cmdkey` (Windows shells) | Credential storage {src:install.sh:314} {src:install.sh:319} {src:install.sh:328} |
| `claude` CLI, `npx` | Optional. Register the MCP servers {src:install.sh:1670} {src:install.sh:1661}. The three npx packages are held in the variables `MCP_REMOTE_PKG`, `NOTION_MCP_PKG` and `SLACK_MCP_PKG`, each with an exact version {src:install.sh:1645} {src:install.sh:1646} {src:install.sh:1647} |
| `scripts/core/setup_venv.sh`, `scripts/requirements.txt`, `scripts/search/rebuild.sh` | Optional Python environment and search index {src:install.sh:1795} {src:install.sh:1810}. The venv step installs only `scripts/requirements.txt` (bounded versions of `chromadb`, `pyyaml` and `beautifulsoup4`) {src:scripts/core/setup_venv.sh:57} {src:scripts/requirements.txt:9} {src:scripts/requirements.txt:10} {src:scripts/requirements.txt:11}. `scripts/requirements-epub.txt` (`ebooklib`, licensed AGPL-3, for epub books) and `scripts/requirements-extras.txt` (`anthropic` and `aiohttp`, for the index context pass) are never installed by the installer; you run `pip install -r` on them yourself {src:scripts/requirements-epub.txt:5} {src:scripts/requirements-extras.txt:4} {src:scripts/requirements-extras.txt:5} |
| `scripts/cron/setup_cron.py`, `launchctl` | Optional nightly index job, macOS only {src:install.sh:1847} |

An existing search environment (venv) on an older Python is also refused with exit 1 and must be rebuilt: delete the folder named in the message and re-run. Nothing is deleted for you. The check runs before any backup or wipe of an existing `~/.claude`, and again once the notes folder is known {src:install.sh:229-240} {src:install.sh:755} {src:install.sh:1059}. A refused run can already have created `~/.claude` and its saved-answers file, but writes no vault, settings or paths file and deletes nothing.

Setup guide: [setup](setup.md). Tests: [installer tests](installer/tests.md), [vault git tests](tests/installer/test_vault_git.md).

## Behavior

Answers it asks for: the notes folder (`TOLLGATE_KNOWLEDGE`), your initials (`TOLLGATE_INITIALS`), the ticket prefix (`TOLLGATE_TICKET_PREFIX`) and how the vault is saved (`vault_git`: none, local or remote). Initials and prefix are letters only and are saved in upper case. A bad answer is asked again; a bad flag stops the run with exit 2 before anything is written. The first three go into the saved config file, the settings `env` block and the shell profile block. The vault git answer goes into the paths file. {src:install.sh:134-138} {src:install.sh:1074-1076} {src:install.sh:1131} There is no question about a command prefix: commands always install as `tg-*.md`.

Flags and environment:

- `--vault PATH`, `--vault-git none|local|remote`, `--initials AB`, `--ticket-prefix T`, `--name "Full Name"`: give the answer up front, so that question is not asked. With `--non-interactive` the result is the same as typing the same answers. `--flag=value` also works. `TOLLGATE_VAULT_GIT` gives the vault git answer too; the flag wins. {src:install.sh:24} {src:install.sh:143}
- `--restore-settings`: puts the newest `settings.json.bak.*` back and exits. It looks in `<state>/backups/files` first, then beside the file. The file it replaces is kept as `settings.json.before-restore.<time>`. {src:install.sh:243}
- `--uninstall`: removes only what the manifest lists, then exits. See Uninstall below. {src:install.sh:604}
- `--rollback`: puts the previous copy of the Tollgate code back and runs the installer from it. A second `--rollback` goes forward again. See Rollback below. {src:install.sh:97}
- `--with-venv` or `--skip-venv`: build, or never build, the Python environment and the search index without asking. {src:install.sh:1816} {src:install.sh:1818}
- `--with-cron`: schedule the nightly index job without asking (macOS only). {src:install.sh:1857}
- `--strict`: stop with exit 1, instead of a warning, when Claude Code is older than 2.1.295 or not found. {src:install.sh:597}
- `--advanced`: asks every question. Without it the short setup runs. {src:install.sh:97}
- `--replace-claude-md`: replaces a `CLAUDE.md` that Tollgate did not write, or one it wrote that was edited or turned into a link since, without asking. It is moved to `CLAUDE.md.pre-tollgate.<time>` first. {src:install.sh:98} {src:install.sh:510}
- `--add jira`: registers Jira if it is not added, then stops before any other step. It runs after flag parsing and the Python check. If `scripts/setup/status.py --only jira` says `added`, it changes nothing; otherwise, `unknown` included, it runs `claude mcp add`. It never removes a registration. A missing `claude` command or a failed add exits 1; any value other than `jira` exits 2. With `--dry-run` it prints the command only. {src:install.sh:127} {src:install.sh:187} {src:install.sh:194} {src:install.sh:199} {src:install.sh:203} {src:install.sh:190}
- `--help`: prints every flag and exits 0. {src:install.sh:99}
- `--non-interactive` or `TOLLGATE_NONINTERACTIVE=1`: every prompt takes its default, service connections are skipped, and an existing setup is always migrated, never cleaned. {src:install.sh:19} The script wraps `read` so that prompt reads return an empty answer, and the migrate or clean question returns `m`. {src:install.sh:152} {src:install.sh:164}
- `--dry-run`: prints what would change and exits 0 before any file is written or any secret is asked for. {src:install.sh:879}
- Strict mode is on: `set -euo pipefail`. {src:install.sh:4}

Prompts, short setup, in order:

1. Only for a `CLAUDE.md` that Tollgate has no record of writing (or an edited one in clean mode): `Replace your CLAUDE.md? A backup is made first. [y/N]`. A recorded file that was edited or turned into a link since is not asked about: without `--replace-claude-md` it is kept with its record, the run says so, names the flag and continues, in default, advanced, unattended and dry runs. A kept file gets no later profile updates. Only `y` or `yes` approves. It runs before the search environment check and before any backup, wipe or write. {src:install.sh:752} {src:install.sh:875} {src:install.sh:516}
2. Your full name, skipped with `--name`.
3. The notes folder, skipped with `--vault`. {src:install.sh:1010}

The short setup never offers a clean start: an existing setup is always kept and updated. {src:install.sh:718} Title, company, industry, initials and ticket prefix come from saved or detected values, else `Engineer`, `Not set`, `Health AI`, letters from the name and `T`. In an interactive run a vault mode of `local` or `remote` runs `git init` without asking. It asks nothing about services, search or the nightly job, and leaves service registrations as they are. {src:install.sh:1670} {src:install.sh:1821} {src:install.sh:1859}

Prompts with `--advanced`, in order. The same `CLAUDE.md` question applies, after item 1:

1. If `~/.claude` already has content: migrate or clean. Clean wipes `~/.claude` after a verified backup. {src:install.sh:739} {src:install.sh:743}
2. Migrate only: confirm the migration plan. {src:install.sh:840}
3. Name, job title, company, industry. Name is required and asked again until given.
4. Initials and ticket prefix. Initials default to the first letters of the name, at most three.
5. A base folder, then the notes folder. {src:install.sh:1021}
6. How the vault is saved: `none`, `local` or `remote`. If you choose `local` or `remote` and the vault is not a git repo, it asks whether to run `git init` on it (default yes).
7. Track scripts with git, a scripts repo URL, repo URLs to mirror, Cursor rule on or off per rule, and a code reference directory. A rule that is only in `rules-disabled/` defaults to no; answering no to an active rule moves it there. With a saved code folder, Enter keeps it, `none` clears it, an existing folder replaces it, and a missing typed folder keeps it with a warning. {src:install.sh:1188} {src:install.sh:1239} {src:install.sh:1342} {src:install.sh:1376} {src:install.sh:1455} {src:install.sh:1478}
8. For Jira and Confluence, and Notion: browser sign in, API key or skip. For Slack: API key or skip; the prompt says the npm package is unsupported and kept for now.
9. Vault search is not asked: it is built unless `--skip-venv`. After the environment is built it offers the local embedding model (default yes). {src:install.sh:1774}
10. Nightly index job, asked on macOS only (default no). `--with-cron` schedules it without asking, in both setups. {src:install.sh:1859} {src:install.sh:1863}

Saved answers: name, title, company, domain, the folder stem, the base folder, the code folder, the three answers above and the paths of the folder map and connector files go to `<state>/config/tollgate-config` and are read back on the next run. {src:install.sh:983} {src:install.sh:1064} {src:install.sh:1074} {src:install.sh:1486} The folder stem names the folders beside the vault (`<stem>-scripts`, `<stem>-code`, `<stem>-dev`, `<stem>-library`). A new install uses `tollgate`. A re-run of an older install keeps the stem it saved, so its folders are not renamed. {src:install.sh:975}

Claude Code version check: before any question it reads `claude --version`. If Claude Code is older than 2.1.295, or cannot be found, it warns that the PHI and secret hooks will not fail closed (a hook that cannot start would let the action through). With `--strict` it exits 1 instead. {src:install.sh:8} {src:install.sh:581} {src:install.sh:589}

Existing setup handling: on a first install over an existing `~/.claude`, a migration and a clean start, the whole `~/.claude` folder is copied to `<state>/backups/claude/<timestamp>` and the file counts are compared. On an update of an install Tollgate made earlier (a manifest exists) there is no full copy: files are backed up one at a time into `<state>/backups/files` as `<path below home, with / written as __>.bak.<time>`. {src:install.sh:433} {src:install.sh:760} Only the newest 3 full copies and the newest 3 per file backups are kept; only names with the 14 digit time stamp are ever deleted. {src:install.sh:12} {src:install.sh:411} {src:install.sh:420} A link inside `~/.claude` that points nowhere is copied as a link and does not fail the copy. If a required full copy still fails, in any mode, the run removes only the partial folder it created, changes nothing else and exits 1; it prints "Backed up" only after a copy succeeds. Clean mode wipes `~/.claude` only after a verified backup, and leaves an approved earlier `CLAUDE.md` (file or link, target unchanged) as `CLAUDE.md.pre-tollgate.<time>` after the wipe. {src:install.sh:765} {src:install.sh:460} Migrate mode keeps memory files and leaves custom commands exactly where they are in `~/.claude/commands`: nothing is copied into this repo, and they are not in the manifest, so an update or `--uninstall` never removes them. A re-run with a custom command present no longer stops. {src:install.sh:1402} {src:install.sh:863}

Folders it creates, under the base folder (default `$HOME/Developer/<name-slug>`): {src:install.sh:999}

- The notes vault, which sits in the base folder unless you type another path in the short setup or reuse a detected vault. {src:install.sh:1003} {src:install.sh:1027} The folder list comes from `scripts/core/paths.py dirs`, not from a list in the installer: `00-landing`, `01-system-map` (with `clients`, `pipelines`, `architecture`, `data-model`, `platform-learning`), `02-tickets`, `03-knowledge-base` (with `decisions`, `learnings`, `patterns`, `whiteboard`), `04-education`, `05-conversations`, `06-chat-threads`, `07-trajectories`, `08-reference`, `output`. There is no `memory` folder in the vault: memory lives in the state folder. A line of the same name in the paths file changes a folder name. {src:install.sh:1164} {src:install.sh:1174} {src:scripts/core/paths.py:308-313}
- No `meetings` folder is made at install: the folder list leaves it out {src:scripts/core/paths.py:310-312}, and the sync script makes the folder on first use {src:scripts/sync/sync_meetings.py:237}. `TOLLGATE_MEETINGS` and the `{MEETINGS_DIR}` text in `CLAUDE.md` hold whatever `scripts/core/tg_path meetings` prints for this vault: a `meetings:` line in the paths file when there is one, else `<vault>/meetings`. If that helper fails, the installer falls back to `<vault>/meetings`. {src:install.sh:1053-1054} {src:scripts/core/paths.py:126-127} {src:scripts/core/paths.py:102} {src:install.sh:1421} {src:install.sh:1704}
- `<stem>-scripts`, `<stem>-code` (read only mirror) and `<stem>-dev` (working checkouts). {src:install.sh:1061} {src:install.sh:1179}
- `<stem>-library`, beside the vault and outside it, for epubs and documents. The installer adds one `references: <that path>` line to the paths file, only if the file has no `references:` line yet. It never changes or reorders existing lines. {src:install.sh:1088} {src:install.sh:1090}

Vault git setting: the answer is written as one `vault_git: <mode>` line in the paths file; an older `vault_git` line is replaced, nothing else is reordered. The default is the line already saved, else the mode detected from the vault folder, else `local`. In an unattended run with no mode given, the mode follows the folder: a vault with no `.git` becomes `none`. If the mode is not `none` and the vault has no `.git`, the installer runs `git init` on it: after a yes in an interactive run, without asking when `--vault-git` was given. It never adds a remote and never pushes. For `remote` it prints the `git remote add` line for you to run. Commands print vault git lines for you to run; none of them are run by Tollgate. {src:install.sh:1111} {src:install.sh:1126} {src:install.sh:1131} {src:install.sh:1134} {src:install.sh:1153} See [variables](variables.md) and [tg_vault_git](scripts/core/tg_vault_git.md).

Files it writes or changes:

| Target | What |
|---|---|
| `~/.claude/commands/` | The shipped `tg-*.md` command files, copied under the same name, with name and company filled in. Every `$TOLLGATE_HOME/` in a command, whatever script follows it, is replaced with the absolute repo path, so an installed command never reads `$TOLLGATE_HOME` when it runs. For `tg-search` this is the same path the settings permission rule holds. A guard (`_LEGACY_SED`) maps leftover per-install prefix text to `tg-`. No file is renamed or prefixed. On a rerun a command file is kept, with one note naming it, when it is a link (the link and its target are never written) or when its SHA-256 differs from the one recorded when Tollgate last wrote it. `--replace-commands` replaces an edited one after a backup to `<state>/backups/files`. A file with no record is replaced as before, with a backup. That covers an install from before the record existed, and an install where an older Tollgate ran since the record was written. A link is never moved or removed, on a rerun, on a drop or on uninstall {src:install.sh:1626} {src:install.sh:1615} {src:install.sh:1634} {src:install.sh:1636} {src:install.sh:1644} |
| `<state>/config/claude-md.sha256` | The SHA-256 of the `CLAUDE.md` the installer wrote. The file counts as Tollgate's only when it is a regular file with that hash. `--uninstall` keeps the record {src:install.sh:498} {src:install.sh:546} {src:install.sh:630} |
| `~/.claude/CLAUDE.md.pre-tollgate.<time>` | The earlier file or link, moved here after you approve its replacement. A link target is not written. The installer never prunes it {src:install.sh:526} |
| `~/.claude/CLAUDE.md` | Rendered from the repo `CLAUDE.md` with identity and paths filled in. The workspace path is escaped like the other values {src:install.sh:1424} {src:install.sh:1436} |
| `~/.claude/projects/<slug>/memory` | Two links, one for the code folder and one for the vault, both pointing at `<state>/memory`. The folder is made first and gets the index from `templates/MEMORY.md` when it has none. A real folder at a link path is first copied into `<state>/memory`, then moved whole into `<state>/backups/files`, and never pruned {src:install.sh:1567} |
| `<vault>/.cursor/rules` and `rules-disabled` | Cursor rules, enabled or disabled {src:install.sh:1321} |
| `<state>/config/credentials.sh` | A loader script that reads tokens from the OS store and exports them. It holds no token values {src:install.sh:1581} |
| Shell profile | A block marked `# Tollgate (managed block)`. Blocks from older installs, which start with `# Tollgate (`, in `.zshrc`, `.bash_profile`, `.bashrc` and `.profile` are removed first, with a dated backup {src:install.sh:1703} {src:install.sh:1718} |
| `<base>/<stem>.code-workspace` | VS Code workspace with the vault, repo and scripts folders {src:install.sh:1909} |
| `~/.claude/settings.json` | Merged hooks and permissions, after a dated copy (`settings.json.bak.<time>`, made by `merge_settings.py --backup`). Undo with `--restore-settings` {src:install.sh:1947} |
| `<state>/config/tollgate-config` | The saved answers. Names and folders only, never a secret {src:install.sh:983} |
| `<state>/config/paths.yaml`, `connectors.yaml` | Created empty if missing. The installer then adds the `references:` and `vault_git:` lines to the paths file {src:install.sh:1081} |
| `<state>/config/manifest.json`, `installed-version`, `layout-version` | What Tollgate installed (command files, hooks, permission rules, env names, scheduled job) and the version that did it {src:install.sh:1312} {src:install.sh:1961} |
| `<state>/config/removed/removed.<time>` | Copies of command files an update or uninstall removed {src:install.sh:1314} |
| `<state>/venv`, `<state>/index`, `<state>/cache`, `<state>/logs` | The Python environment and the search index, if chosen. `cache/models` holds the embedding models; `SENTENCE_TRANSFORMERS_HOME` points there {src:install.sh:1751} {src:install.sh:1807} |
| `<base>/tollgate-dotfiles` | The code folder. A run from any other folder copies Tollgate here first. See Where Tollgate lives |
| `~/Library/LaunchAgents/` job file | The nightly index job, only after a yes or `--with-cron` {src:install.sh:1847} |

Repo path with whitespace: the installer exits 1 before it writes anything when the repo folder path holds a space, tab or newline, and tells you to move the repo. The reason is that the rewritten command calls hold the repo path unquoted, because a quoted path would no longer match the permission rule. The check sits right after the Python check and before the backup, the prompts and every write. {src:install.sh:217-222} {src:install.sh:175}

New files (empty, created once, never overwritten): `<state>/config/paths.yaml` (`TOLLGATE_PATHS`, read by the path loader) and `<state>/config/connectors.yaml` (`TOLLGATE_CONNECTORS`, filled in when a connector is first used). They sit in the state folder because they are per machine and the vault may be shared or synced. `TOLLGATE_HOME` is the code folder; its `scripts/` folder holds the scripts tree. {src:install.sh:1070} {src:install.sh:1083}

Update and manifest: after the commands are installed, `manifest.py sync-commands` records their names. A command file the manifest lists that this version no longer ships (dropped, or installed earlier under a prefixed name such as an old `ab-ticket.md`) is moved to the `removed` folder. Only names the manifest lists are ever removed; a command file of your own is never touched. {src:install.sh:1659} The manifest also keeps `command_hashes`: the SHA-256 of each command file the run wrote, which the next run compares to keep a file you edited. The new fingerprint is saved before the file is written, and `command_hashes_before` holds the old one until the run ends, so a run that stops part way still matches. The record counts only while the `commands` list holds the entry `.tollgate-fingerprints`. An older Tollgate drops that entry when it runs, and the next upgrade then ignores the record. A dropped name loses its entries and `--uninstall` clears them all. {src:install.sh:1623} {src:install.sh:1664} The settings merge records the hook entries, permission rules and env names it added in the same manifest, and removes any it added earlier that the template no longer has. {src:install.sh:1947} The version is written to `installed-version` only when it changes. {src:install.sh:1960}

Running it twice: the second run changes no file, the manifest included. Rendered commands and `CLAUDE.md` are replaced only when the content differs (then the old one is backed up). The shell profile block is rewritten only when it differs. The settings file is written, and backed up, only when the merge changes it. The one thing an install over an existing `~/.claude` adds on purpose is the full `<state>/backups/claude/<time>` copy, and only when there is no manifest yet. {src:install.sh:472} {src:install.sh:1731} {src:install.sh:760}

Uninstall: `./install.sh --uninstall` reads the manifest, backs up `settings.json`, removes the hooks, permission rules and env names it lists, moves the command files it lists into `<state>/config/removed/` (a command that is a link stays where it is), removes the scheduled job it made, then deletes the manifest and `installed-version`. With no manifest it removes nothing and exits 0. It leaves service registrations, the state folder with its search environment, index, config files and `credentials.sh`, stored keys, the `claude-md.sha256` record, `CLAUDE.md`, the shell profile block, the memory links, your notes and your own commands and settings. `--dry-run` with it prints the plan and changes nothing. {src:install.sh:604} {src:install.sh:618} {src:install.sh:629}

Environment variables written to the shell profile: `TOLLGATE_MEETINGS`, `TOLLGATE_SCRIPTS`, `TOLLGATE_KNOWLEDGE`, `CLAUDE_DOTFILES`, `TOLLGATE_CODE_DIR`, `TOLLGATE_INITIALS`, `TOLLGATE_TICKET_PREFIX`, `TOLLGATE_HOME`, `TOLLGATE_PATHS` and `TOLLGATE_CONNECTORS`, `TOLLGATE_STATE_DIR` and a line that sources `<state>/config/credentials.sh`. There are no per install prefix variables and no `TOLLGATE_SKILL_PREFIX`. {src:install.sh:1703} {src:install.sh:1714} The paths and the three folder values go through `_dq`, which puts a backslash before a backslash, a double quote, a dollar sign or a backtick and turns line breaks into spaces, so a path with those characters still sources back to the same text and cannot add a line. The initials and the ticket prefix are not passed through it, since they are letters only. {src:install.sh:676} {src:install.sh:1704-1708} {src:install.sh:1711-1713} {src:install.sh:1709} The profile file is `.zshrc` for zsh, `.bash_profile` or `.bashrc` for bash, `.profile` otherwise. {src:install.sh:1694} The settings `env` block gets `TOLLGATE_KNOWLEDGE`, `TOLLGATE_CODE_DIR`, `CLAUDE_DOTFILES`, `TOLLGATE_INITIALS`, `TOLLGATE_TICKET_PREFIX`, `TOLLGATE_HOME`, `TOLLGATE_PATHS`, `TOLLGATE_CONNECTORS` and `TOLLGATE_STATE_DIR`, and `TOLLGATE_PYTHON` (the venv python) when a venv exists, so editors started without the shell profile still work. An old `TOLLGATE_SKILL_PREFIX` in the settings is removed. {src:install.sh:1946} {src:install.sh:1947} {src:installer/merge_settings.py:418} {src:installer/merge_settings.py:219}

Tokens: they are never written to a file by the script's normal path. On macOS the `security` tool prompts on the terminal, so the value is not in the process list. {src:install.sh:314} On Linux they go to Secret Service through `secret-tool`. Without it the installer refuses to store a token, writes no file, and prints `sudo apt install libsecret-tools`. {src:install.sh:319} {src:install.sh:323} {src:install.sh:324} On Windows shells they go to Credential Manager through `cmdkey`, which receives the token on its command line, where other processes on the machine can see it. {src:install.sh:328} The loader reads from the same store at shell start. {src:install.sh:1595}

Services: the Atlassian and Notion browser option registers a remote server with `claude mcp add --scope user`. API key options register an `npx` command that sources `credentials.sh` and then runs `npx -y` on a pinned package. Slack has no browser option. {src:install.sh:1652} {src:install.sh:1675} {src:install.sh:1665} {src:install.sh:1672} The pins are `mcp-remote@0.16.5` (Atlassian key option, followed by the Atlassian URL), `@notionhq/notion-mcp-server@2.6.1` and `@modelcontextprotocol/server-slack@2025.4.25` {src:install.sh:1645} {src:install.sh:1646} {src:install.sh:1647} {src:install.sh:1676} {src:install.sh:1680} {src:install.sh:1682}. The reason, given in the script, is that an unpinned name would run whatever was published last, with the stored keys in its environment {src:install.sh:1641}. To bump one, edit the version in those three lines, using a release at least 14 days old, and re-run `tests/installer/run.sh` {src:install.sh:1643} {src:install.sh:1644}. Re-running the installer replaces the earlier registration under the same name, so an install made before the pins gets the pinned command {src:install.sh:1651}. The `-y` flag only skips the npx install prompt {src:install.sh:1665}. If the `claude` CLI is missing it prints a note and skips all registration. {src:install.sh:1670} Non interactive mode always skips services. {src:install.sh:358}

Search environment: the Python environment is built by `scripts/core/setup_venv.sh` into `<state folder>/venv`, with `scripts/requirements.txt`. Then the installer offers the local embedding model: it installs `sentence-transformers` and runs `download_model.py --yes-download` once. The default is yes when asked. An unattended run skips it unless `TOLLGATE_DOWNLOAD_MODEL=1`, and `TOLLGATE_DOWNLOAD_MODEL=0` always skips it. A failure prints one line and the install goes on with the built-in embedder, which needs no download. Then `scripts/search/rebuild.sh` builds the index. A venv from an earlier run is reused for `TOLLGATE_PYTHON` even when this run skipped the step. {src:install.sh:1795} {src:install.sh:1761} {src:install.sh:1778} {src:install.sh:1810} {src:install.sh:1835} The workspace file writes one VS Code setting, which hides `__pycache__` folders, and none for the index folder. {src:install.sh:1926-1927}

Nightly job: macOS only. `setup_cron.py --job nightly-index --yes-install-job` writes a launchd job that rebuilds the index at 2:00 AM, and the job name is recorded in the manifest so `--uninstall` removes it. It is never loaded without a yes or `--with-cron`. On other systems it prints a note and skips. {src:install.sh:1847} {src:install.sh:1849} {src:install.sh:1857} {src:install.sh:1842}

Hook permissions: before the merge it runs `chmod +x` on every `*.py` and `*.sh` file in the repo `hooks` folder. {src:install.sh:1942}

Verification: after the merge, the script checks that each hook path in `~/.claude/settings.json` is executable and prints a note for each one that is not. It does not exit non zero for that. {src:install.sh:1975} {src:install.sh:1983}

Exit behavior:

| Exit | When |
|---|---|
| 1 | `python3` missing or older than 3.12 {src:install.sh:182} |
| 1 | The repo folder path contains whitespace {src:install.sh:221} |
| 1 | The code folder is a git clone or a link and the run started from another folder; the message gives the `git pull` line. Nothing is changed |
| 1 | `--rollback` and no previous copy from this layout exists, or copying the state of an older install failed |
| 1 | An existing search environment (venv) runs on Python older than 3.12 {src:install.sh:239} |
| 1 | A required full copy of `~/.claude` failed (any mode); nothing was changed {src:install.sh:766} |
| 1 | Clean aborted because no verified backup exists {src:install.sh:462} {src:install.sh:774} |
| 1 | `--strict` and Claude Code is older than 2.1.295 or not found {src:install.sh:599} |
| 1 | The vault folder list could not be read from `paths.py` {src:install.sh:1168} |
| 2 | An unknown flag, a flag with no value, or a bad `--initials`, `--ticket-prefix` or `--vault-git` value {src:install.sh:111} {src:install.sh:120} {src:install.sh:137} {src:install.sh:147} |
| 0 | Migration plan declined {src:install.sh:845} |
| 0 | Dry run finished {src:install.sh:897} |
| 0 | `--help`, or `--uninstall` finished {src:install.sh:99} {src:install.sh:632} |
| 0 | Normal finish. Any other failing command stops the script through `set -e` {src:install.sh:4} |

What it does NOT do:

- It does not write token values to any repo or config file on macOS, and it does not accept a token as a script argument. The Windows `cmdkey` call is the exception noted above. {src:install.sh:314}
- It does not wipe `~/.claude` in non interactive mode. {src:install.sh:164}
- It does not post to Jira, Notion or Slack. It only stores credentials and registers servers. {src:install.sh:1675}
- It does not run `git add`, `git commit` or `git push` on the vault, and it never adds a remote. It runs `git init` on the vault only for a vault mode other than `none`. {src:install.sh:1134} {src:install.sh:1143}
- It does not install the git hooks into other repos. It prints the copy command only in advanced mode. {src:install.sh:1873}
- It does not delete the folder it was started from, and it does not delete any old place. It lists the old places that are safe to delete and leaves the choice to you.
- It does not install Node, git or the Claude CLI. It prints a note when they are missing. {src:install.sh:1662} {src:install.sh:1671}
- It does not download a model or schedule a job unless you say yes (or pass the flag or variable that says so). {src:install.sh:1766} {src:install.sh:1857}
- It does nothing at all to disk in dry run. {src:install.sh:879}

## Where Tollgate lives

Two folders sit side by side in the base folder. The base folder defaults to `~/Developer/<login>`. A base folder saved by an earlier run wins, and so does `TOLLGATE_STATE_DIR` when it is set (the base is then its parent).

| Folder | What it holds |
|---|---|
| `<base>/tollgate-dotfiles` | The code: commands, hooks, scripts, installer. Read only for the model |
| `<base>/tollgate-state` | Everything Tollgate keeps for you. `TOLLGATE_STATE_DIR` points here |

Inside the state folder:

| Folder | What it holds |
|---|---|
| `config/` | `paths.yaml`, `connectors.yaml`, `tollgate-config`, `credentials.sh`, `manifest.json`, `layout-version`, `installed-version`, `claude-md.sha256` |
| `memory/` | Your memory notes. `~/.claude/projects/<slug>/memory` for the code folder and for the vault both link here |
| `venv/` | The Python environment |
| `index/` | The vault search index |
| `cache/` | Caches. `cache/models` holds the embedding models (`SENTENCE_TRANSFORMERS_HOME`) |
| `logs/` | Logs |
| `backups/` | `files/` (one file at a time), `claude/` (full copies of `~/.claude`), `code/` (the previous code copy) |

When you run `install.sh` from any folder other than the code folder, it copies Tollgate to the code folder and continues from there. The previous copy of the code is kept in `<state>/backups/code/previous`. A code folder that is a git clone, or a link, is never replaced. The run stops and tells you to run `git pull` there, then `./install.sh`. With `--dry-run` it prints `would copy Tollgate to <folder>` and changes nothing. See [code_home](installer/code_home.md).

The hooks refuse model writes to the whole code folder and to the state folder. The one exception is the files below `<state>/memory`, so Claude can still save memory notes. See [protected_paths](hooks/lib/protected_paths.md).

The memory index template is `templates/MEMORY.md`. The installer copies it to `<state>/memory/MEMORY.md` only when that file is missing.

## Updating

Run the installer again. You can run it from any folder, for example a fresh download.

1. If you run it from a folder that is not the code folder, it copies Tollgate to `<base>/tollgate-dotfiles`, keeps the old copy in `<state>/backups/code/previous`, and carries on from the new copy.
2. If the code folder is a git clone, run `git pull` in it, then `./install.sh` from it.
3. The first run on an install from the older layout copies the old state into the state folder once. See Moved from below. The old places are not deleted. The run lists them at the end as safe to delete.

## Rollback

`./install.sh --rollback` puts the previous copy of the code back and runs the installer from it. The copy it replaces becomes the new previous copy, so a second `--rollback` goes forward again. State is not rolled back: the move of state is one way. Command file fingerprints stay, so an edited command stays kept after a rollback to a version that keeps them. After a rollback to an older version, the next upgrade replaces every command file, with a backup of each. Without a previous copy from this layout it prints `no backup from the new layout; nothing changed` and exits 1. It also refuses when the code folder is a git clone or a link.

## Undo the first upgrade

The first upgrade copies the old layout and does not change it. To go back:

1. Run `./install.sh --restore-settings` from the new code folder. It puts the newest `settings.json` backup back, so `settings.json` points at the old places again.
2. Run the old installer again from its old folder.

The old layout was left intact, so the old install works as before. You can delete the new `tollgate-dotfiles` and `tollgate-state` folders after that if you want.

## Moved from

| Old place | New place |
|---|---|
| `~/.tollgate/state` (without `venv`) | `<state>` |
| `~/.tollgate/index`, `cache`, `logs` | `<state>/index`, `<state>/cache`, `<state>/logs` |
| `~/.claude/tollgate/` (`paths.yaml`, `connectors.yaml`, `manifest.json`, `installed-version`, `claude-md.sha256`, `removed/`) | `<state>/config/` |
| `~/.claude/tollgate-config` | `<state>/config/tollgate-config` |
| `~/.claude/credentials.sh` | `<state>/config/credentials.sh` |
| `memory/` in the repo, and the real memory folders of the code folder and the vault | `<state>/memory` |
| `~/.cache/huggingface/hub/models--<org>--<name>` for the two models | `<state>/cache/models` |
| The folder the installer was started from | `<base>/tollgate-dotfiles` |

Nothing is moved. Each old place is copied once. A file that already exists with different content is copied beside it as `<name>.from-legacy<ext>`. The old search environment is not copied: the installer builds a new one in `<state>/venv`. See [migrate_state](installer/migrate_state.md).

## Diagram

```mermaid
flowchart TD
  A["Check Python and Claude Code version"] --> A2["Refuse a repo path with spaces"]
  A2 --> A3["Copy Tollgate to its code folder, then continue from it"]
  A3 --> A4["Copy state of an older install, once"]
  A4 --> C["Existing setup found"]
  C -->|yes| B["CLAUDE.md question if not ours"]
  B --> D["Back up"]
  C -->|no| E["Ask your details"]
  D --> E
  E --> V["Ask how the vault is saved"]
  V --> F["Create folders"]
  F --> G["Install commands and record manifest"]
  G --> H["Advanced only: connect services"]
  H --> I["Update shell profile"]
  I --> S["Optional: venv, model, index, nightly job"]
  S --> J["Merge settings"]
  J --> K["Check hooks"]
```

## Notes

Needs bash. Reads use a function that overrides the `read` builtin. {src:install.sh:152} The end to end test runs the script on macOS system bash 3.2. {src:tests/e2e/run.sh:41} That test and the hook test runner read `TOLLGATE_PYTHON` (a path to a `python3`) and put its folder first on `PATH`, so a 3.12 python can be chosen for a test run without changing the shell {src:tests/e2e/run.sh:27} {src:tests/e2e/run.sh:28} {src:tests/hooks/run.sh:12}. See [e2e run](tests/e2e/run.md).

The Slack MCP package is marked by npm as no longer supported. It is still registered, pinned to its last release {src:install.sh:1647}. The pin stops a changed release from running with the stored keys, but it does not give the package any further fixes. Whether to replace it is an open question. The marking lives in the npm registry, not in this repo, so no line here can be cited for it (npm reported `deprecated: Package no longer supported` on 2026-11-21). The installer tells the user this at the Slack question, in advanced setup: the npm package is unsupported and kept for now {src:install.sh:1557}. When the key option was chosen, the final summary shows `(unsupported npm package, kept for now)` after the Slack line {src:install.sh:1901}.

The pinned versions are checked by `tests/installer/test_mcp_pins.py`, see [test_mcp_pins](tests/installer/test_mcp_pins.md). The reworded Python message is checked by [test_python_hint](tests/installer/test_python_hint.md) and the requirements files by [test_requirements](tests/installer/test_requirements.md).

Disagreements and risks found in the code:

- The script says tokens live in the keychain and not in files. {src:install.sh:1628} On Linux without `secret-tool` nothing is stored: the installer refuses and tells you to install `libsecret-tools`. No `.secrets` file is ever written.
- Fixed: non interactive mode with no name now uses `Tollgate User` (or `--name`) instead of asking forever. {src:install.sh:914}
- In dry run, the advanced existing setup prompt still runs, and the backup step only prints. {src:install.sh:739} {src:install.sh:437}
- Advanced mode resets `CODE_DIR` to the answer of a later prompt, after the `<stem>-code` folder was already created and after `CLAUDE.md` was rendered with that folder, so the guarded path in the profile and settings can differ from the one in `CLAUDE.md`. {src:install.sh:1179} {src:install.sh:1430} {src:install.sh:1479}
- In advanced mode the `Meetings:` line printed before the folders are made shows `<vault>/meetings` {src:install.sh:1038}, while the value written to the profile and `CLAUDE.md` comes from `tg_path meetings` and differs when the paths file has a `meetings:` line {src:install.sh:1053-1054}.
- The unquoted `{WORKSPACE_FILE}` bug is fixed: the path is escaped for `sed`, so `&`, `|` and `\` in it reach `CLAUDE.md` intact {src:install.sh:1423} {src:install.sh:1436}.

Inputs that reach a file, a command or outbound text, and whether they are checked:

- The repo path: refused when it holds whitespace, otherwise written unchecked into the rewritten commands, where `sed` escapes `\`, `&` and `|` only {src:install.sh:217-222} {src:install.sh:397} {src:install.sh:1303}. Other shell characters in a repo path, such as a quote or a dollar sign, are not checked, so a path like that would make an unquoted command call misbehave when Claude Code runs it.
- The vault path, base folder and code folder: used in `mkdir` and written to the profile through `_dq` and to the saved config through `_dq` {src:install.sh:1174} {src:install.sh:1704-1708} {src:install.sh:1074}. No check on the value. The VS Code workspace file is the exception: it writes the vault, repo and scripts paths into JSON text with no escaping, so a double quote or backslash in one of them gives a workspace file that is not valid JSON {src:install.sh:1914} {src:install.sh:1918} {src:install.sh:1922}.
- Repo URLs and the scripts remote URL are passed to `git clone` and `git remote` with no check on the value {src:install.sh:1255} {src:install.sh:1217}.
- Name, title, company and industry are escaped for `sed` before use {src:install.sh:1284-1287}.
- Tokens are never placed on a command line on macOS and Linux. On Windows shells `cmdkey` receives them as an argument {src:install.sh:314} {src:install.sh:319} {src:install.sh:328}.

Writes to shared files: nothing in the script takes a lock, so two installs run at the same moment can interleave (searched `install.sh` for `flock`, `lockf` and lock folders, 2026-11-20). The saved config is first written to a temporary file and moved into place, later lines are appended with `>>` (not atomic), and a last pass rewrites it through a temporary file {src:install.sh:988} {src:install.sh:989} {src:install.sh:1490} {src:install.sh:1064} {src:install.sh:1080}. The paths file is appended to for `references:` {src:install.sh:1091}, and rewritten through a temporary file and `mv` for `vault_git:` {src:install.sh:1131} {src:install.sh:1132}. Rendered commands and `CLAUDE.md` are moved into place with `mv` from a temporary file in the same folder {src:install.sh:475}. The shell profile is appended to, and older blocks are cut out with `sed -i` after a backup {src:install.sh:1739} {src:install.sh:1723}. `credentials.sh` is written in place {src:install.sh:1581}. The workspace file is written to a temporary file and moved into place, with a `.bak` copy of a changed one {src:install.sh:1909} {src:install.sh:1932}. The settings file is handled by the merge script, see [merge_settings](installer/merge_settings.md).
