# Tracker connector

The tracker connector sends each ticket prefix to the tracker that owns it. It is the one entry point for `create`, `sync` and `drift`, and for the `route` commands that choose the tracker. It is off until you use it. Nothing is sent without `--live` {src:scripts/connectors/tracker/jira_create.py:113} {src:scripts/connectors/tracker/jira_sync.py:277}.

Run it as `python3 $TOLLGATE_HOME/scripts/connectors/tracker/tracker.py VERB ...` {src:scripts/connectors/tracker/tracker.py:19}.

## What routing is

A route says which tracker owns a prefix, for example `HL` in Jira and `TG` on disk. The dispatcher finds the prefix in the ticket key (or in `--prefix` for `create`), upper cases it, and hands the work to that tracker {src:scripts/connectors/tracker/cli.py:60} {src:scripts/connectors/tracker/cli.py:75} {src:scripts/connectors/tracker/routes.py:123}.

A prefix with no route is local. That is the safe side: a typo such as `HLL` creates a local ticket and the output says `created | HLL-1 | local`, so the tracker is visible {src:scripts/connectors/tracker/routes.py:123} {src:scripts/connectors/tracker/local_adapter.py:69}.

The routes file is `config/tracker-routes.json` in the state folder. A missing file means every prefix is local. A file that cannot be read, is not valid JSON, has an unknown key, a tracker that is not registered, or a number width outside 1 to 6 stops the run with exit 1. It never falls back to Jira. A route with an empty status name or value, or a name or value that holds a control or direction character, is refused the same way {src:scripts/connectors/tracker/routes.py:25} {src:scripts/connectors/tracker/routes.py:26} {src:scripts/connectors/tracker/routes.py:47} {src:scripts/connectors/tracker/routes.py:60} {src:scripts/connectors/tracker/routes.py:81} {src:scripts/connectors/tracker/cli.py:212} {src:scripts/connectors/tracker/cli.py:214}.

## The three trackers

| Tracker | Where tickets live | Verbs |
|---------|--------------------|-------|
| `local` | Ticket folders in your vault only. No network | `create`, `sync`, `drift` {src:scripts/connectors/tracker/local_adapter.py:90} |
| `plane` | Plane, through the Plane connector described in `docs/scripts/connectors-plane.md` | `create`, `sync`, `drift` {src:scripts/connectors/tracker/plane_adapter.py:86} |
| `jira` | Jira, through the comms Jira client | `create`, `sync`, `drift` {src:scripts/connectors/tracker/jira_adapter.py:38} |

A tracker without a verb stops with `stopped | TRACKER does not support VERB` and exit 2 {src:scripts/connectors/tracker/cli.py:95} {src:scripts/connectors/tracker/cli.py:96}.

What each verb does:

1. Local `create` writes one new ticket folder and prints `created | KEY | local`. The number is the highest local number plus one. `sync` and `drift` print `local | KEY | nothing to sync` {src:scripts/connectors/tracker/local_adapter.py:46} {src:scripts/connectors/tracker/local_adapter.py:69} {src:scripts/connectors/tracker/local_adapter.py:77} {src:scripts/connectors/tracker/local_adapter.py:86}.
2. Plane forwards to the Plane connector. Without `--live`, `create` and `sync` print `dry-run | plane has no preview; add --live to send` and make no call. Plane `create --live` also passes `--yes` to Plane, which skips Plane's own confirmation prompt. `sync --live` does not. A Plane prefix that is missing from the Plane settings file becomes `stopped`, exit 2 {src:scripts/connectors/tracker/plane_adapter.py:24} {src:scripts/connectors/tracker/plane_adapter.py:69} {src:scripts/connectors/tracker/plane_adapter.py:72} {src:scripts/connectors/tracker/plane_adapter.py:75} {src:scripts/connectors/tracker/plane_adapter.py:36} {src:scripts/connectors/tracker/plane_adapter.py:42}.
3. Jira `create` makes one issue and then the vault folder, using the key Jira returns. It never reads Jira's highest number {src:scripts/connectors/tracker/jira_create.py:72} {src:scripts/connectors/tracker/jira_create.py:83}.
4. Jira `sync` updates the issue description, moves the status, and posts one comment of new session text. It keeps a ledger per ticket so a second run with no change makes no write call {src:scripts/connectors/tracker/jira_sync.py:89} {src:scripts/connectors/tracker/jira_sync.py:138} {src:scripts/connectors/tracker/jira_sync.py:211} {src:scripts/connectors/tracker/sync_ledger.py:39}.
5. Jira `drift` only reads. It prints `missing_issue`, `wrong_name`, `wrong_description` and `wrong_status` lines, never ticket text {src:scripts/connectors/tracker/jira_drift.py:72} {src:scripts/connectors/tracker/jira_drift.py:46} {src:scripts/connectors/tracker/jira_drift.py:52} {src:scripts/connectors/tracker/jira_drift.py:55} {src:scripts/connectors/tracker/jira_drift.py:86}.

## Flags per verb

```text
tracker.py create --prefix PREFIX --title TEXT --priority P0 --scope TEXT --repo NAME --type feature|fix|research [--live]
tracker.py sync TICKET_ID [--extras spec|dev] [--from-start] [--live]
tracker.py drift KEY [KEY ...]
```

1. `create` requires `--prefix`, `--title`, `--priority`, `--scope`, `--repo` and `--type`, and takes `--live` as an option {src:scripts/connectors/tracker/args.py:21} {src:scripts/connectors/tracker/args.py:22} {src:scripts/connectors/tracker/args.py:23} {src:scripts/connectors/tracker/args.py:24} {src:scripts/connectors/tracker/args.py:25} {src:scripts/connectors/tracker/args.py:26} {src:scripts/connectors/tracker/args.py:27}.
2. `sync` takes one ticket id, with `--extras spec` or `--extras dev`, `--from-start` and `--live` as options {src:scripts/connectors/tracker/args.py:33} {src:scripts/connectors/tracker/args.py:34} {src:scripts/connectors/tracker/args.py:35} {src:scripts/connectors/tracker/args.py:36}.
3. `drift` takes one or more keys and has no `--live`, because it never writes {src:scripts/connectors/tracker/args.py:42}.
4. `tracker.py --help` and `-h` on any verb (`create`, `sync`, `drift`, `route`, `route add`) print the usage text and exit 0. Bad arguments, including an abbreviated option such as `--tit`, stop with the usage text from the argument parser and exit 2 {src:scripts/connectors/tracker/cli.py:96} {src:scripts/connectors/tracker/cli.py:238}.
5. A `--title` that is empty, or only spaces or hidden characters, stops `create` with `stopped | title is empty` and exit 2, for local, Jira and Plane. Nothing is sent or written {src:scripts/connectors/tracker/args.py:19}.

## Route commands

Route commands edit the routes file and send nothing {src:scripts/connectors/tracker/cli.py:161}.

```text
tracker.py route list
tracker.py route add PREFIX TRACKER [--status WORD=NAME]... [--issue-type TYPE=NAME]... [--number-width N]
tracker.py route remove PREFIX
```

1. `route list` prints one line per route, `PREFIX | TRACKER | statuses=N issue_types=N`. With no routes it prints `no routes: every prefix is local` {src:scripts/connectors/tracker/cli.py:177} {src:scripts/connectors/tracker/cli.py:178} {src:scripts/connectors/tracker/cli.py:180}.
2. `route add` upper cases the prefix and the status words, and lower cases the issue type keys (`feature`, `fix`, `research`). A second `route add` for the same prefix replaces the tracker, adds or overwrites the pairs you give, and keeps the other pairs {src:scripts/connectors/tracker/cli.py:131} {src:scripts/connectors/tracker/cli.py:140} {src:scripts/connectors/tracker/cli.py:141} {src:scripts/connectors/tracker/routes.py:141}.
3. `route add` builds the route and runs the same checks the loader runs before it writes. A key outside `feature`, `fix` and `research`, an empty side of a pair, or a control or direction character stops with `stopped | ...`, exit 1 and nothing written, so the file it writes can always be loaded again. A value may hold `=` (`A=B=C` is key `A`, value `B=C`). When the routes file cannot be written (no permission, no space), `route add` and `route remove` stop with `stopped | tracker-routes.json: cannot be written` and exit 1 {src:scripts/connectors/tracker/routes.py:47} {src:scripts/connectors/tracker/cli.py:150}.
4. `route add` prints `route | PREFIX | TRACKER`. For a tracker other than local that is not set up yet, it also prints a `note |` line with the `connect.py on NAME` command. For plane it adds a note to put the prefix in the Plane settings file {src:scripts/connectors/tracker/cli.py:146} {src:scripts/connectors/tracker/cli.py:147} {src:scripts/connectors/tracker/cli.py:148} {src:scripts/connectors/tracker/cli.py:149} {src:scripts/connectors/tracker/cli.py:150}.
5. `route remove` deletes the route, or prints `route | PREFIX | not listed`. Exit 0 either way {src:scripts/connectors/tracker/cli.py:169} {src:scripts/connectors/tracker/cli.py:172} {src:scripts/connectors/tracker/cli.py:175}.

The `/tg-tracker` command runs only these three route commands. Its file is `commands/tg-tracker.md`.

## Example routes file

`scripts/connectors/tracker/tracker-routes.example.json` holds this. `HL` is on Jira with one status name and one issue type name overridden. `TG` is local {src:scripts/connectors/tracker/tracker-routes.example.json:1}.

```json
{
  "routes": {
    "HL": {
      "tracker": "jira",
      "statuses": {"DEV_COMPLETE": "In Review"},
      "issue_types": {"fix": "Defect"},
      "number_width": 1
    },
    "TG": {
      "tracker": "local",
      "statuses": {},
      "issue_types": {},
      "number_width": 1
    }
  }
}
```

To use it, copy it to `<state>/config/tracker-routes.json`, where `<state>` is the state folder (`TOLLGATE_STATE_DIR`), and edit the prefixes. You can also build the same file with `route add`. Do not edit the live file by hand. Change routes with the route commands {src:scripts/connectors/tracker/routes.py:47}.

A route may hold only the keys `tracker`, `statuses`, `issue_types` and `number_width`. `tracker` is required. Issue type keys must be `feature`, `fix` or `research` {src:scripts/connectors/tracker/routes.py:22} {src:scripts/connectors/tracker/routes.py:31} {src:scripts/connectors/tracker/routes.py:60}.

## Set up

1. Add a route with `route add`. For a local prefix that is all you need.
2. For Jira or Plane, run `python3 $TOLLGATE_HOME/scripts/connectors/connect.py on jira` (or `plane`) in your own terminal. It asks for the address and the key, and saves the key in your secret store. See `docs/scripts/connectors.md` for how the key is kept {src:scripts/connectors/tracker/cli.py:52} {src:scripts/connectors/tracker/jira_adapter.py:27}.
3. For Plane, add the prefix to the Plane settings file as described in `docs/scripts/connectors-plane.md`.
4. Check a Jira route with `drift`, which reads only, before the first `sync --live`.

With no terminal and no setup, a Jira command stops before any network call with `jira: not set up` and exit 2 {src:scripts/connectors/tracker/jira_adapter.py:28} {src:scripts/connectors/tracker/jira_adapter.py:34} {src:scripts/connectors/tracker/cli.py:207}.

## Claude never sends

Claude's `/tg-tracker` command runs only `route list`, `route add` and `route remove`. It never runs `create`, `sync` or `drift`, never runs `connect.py`, and never asks for a key. A write to Jira or Plane happens only when you run `create` or `sync` with `--live` in your own terminal {src:scripts/connectors/tracker/jira_create.py:113} {src:scripts/connectors/tracker/jira_sync.py:277}. This is an instruction to the model, not a technical block.

## Dry run and live

1. Without `--live`, Jira `create` and `sync` record what they would do and send no write call. A `sync` dry run and `drift` still make read calls (GET) to Jira, and those calls carry your credential. "Sends nothing" means no writes, not no network traffic. `sync` prints `dry-run | ...` and one `  would | ...` line per planned call {src:scripts/connectors/tracker/jira_create.py:113} {src:scripts/connectors/tracker/jira_sync.py:247} {src:scripts/connectors/tracker/jira_sync.py:298}.
2. A dry run on Jira still needs the Jira connector set up. `create` gets the Jira client right after it checks the prefix, before the title check and the scan. `sync` reads the vault state first, then gets the client, then reads the Jira issue. In a terminal, the first use may ask for the address and key {src:scripts/connectors/tracker/jira_create.py:94} {src:scripts/connectors/tracker/jira_sync.py:276} {src:scripts/connectors/tracker/jira_sync.py:283} {src:scripts/connectors/tracker/jira_adapter.py:27}.
3. After `create --live` the output ends with `next: sync KEY --live`. The create step saves a ledger with no offsets. The first `sync` after it therefore posts the session logs written since the create. That comment is capped at 30000 characters. When it is cut, the line says `cut=yes`. The summary line shows `comment=posted` (`would-post` in a dry run) when a status comment was posted, including a retry after a move that already happened {src:scripts/connectors/tracker/jira_create.py:83} {src:scripts/connectors/tracker/jira_create.py:65} {src:scripts/connectors/tracker/jira_sync.py:226} {src:scripts/connectors/tracker/jira_sync.py:248} {src:scripts/connectors/tracker/defaults.json:34}.
4. `--from-start` on a first sync posts all session text from the start. It stops with exit 2 when the ticket already has a ledger {src:scripts/connectors/tracker/jira_sync.py:239} {src:scripts/connectors/tracker/jira_sync.py:279}.

## Exit codes

| Code | Meaning |
|------|---------|
| 0 | Finished |
| 1 | Config problem: the routes file or a route command value is not valid, such as a bad prefix, a pair without `=`, or a number width outside 1 to 6. A ticket file error maps here too if it reaches the dispatcher, but the tracker code catches those itself and returns 2 |
| 2 | Stopped, not set up, or drift found differences (cases below) |
| 3 | The tracker API failed |

{src:scripts/connectors/tracker/cli.py:43} {src:scripts/connectors/tracker/cli.py:44} {src:scripts/connectors/tracker/cli.py:45} {src:scripts/connectors/tracker/cli.py:46} {src:scripts/connectors/tracker/cli.py:212} {src:scripts/connectors/tracker/cli.py:214}

Exit 2 covers many cases, so a script cannot tell them apart. Read the output line to know which. The cases in the code:

1. Bad command line arguments (the argument parser exits 2) {src:scripts/connectors/tracker/cli.py:203} {src:scripts/connectors/tracker/cli.py:204}.
2. A verb that is not `create`, `sync`, `drift` or `route`, a token that is not a ticket id, a prefix that does not match the route, or a tracker without the verb. Each prints `stopped | reason` {src:scripts/connectors/tracker/cli.py:197} {src:scripts/connectors/tracker/cli.py:198} {src:scripts/connectors/tracker/cli.py:90} {src:scripts/connectors/tracker/cli.py:95}.
3. A connector that is not set up. The setup line goes to standard error {src:scripts/connectors/tracker/cli.py:206} {src:scripts/connectors/tracker/cli.py:208}.
4. A broken ledger file, which prints `stopped | ...` {src:scripts/connectors/tracker/cli.py:209} {src:scripts/connectors/tracker/cli.py:210} {src:scripts/connectors/tracker/cli.py:211}.
5. Sync stops: no vault folder for the key, a state file, session log, spec, design or validation file that cannot be read (bad bytes, no permission, or a symbolic link), a missing hooks folder (`stopped | hooks not found; set TOLLGATE_HOME`), `--from-start` when a ledger exists, no Jira issue, or a scan hit {src:scripts/connectors/tracker/jira_sync.py:268} {src:scripts/connectors/tracker/jira_sync.py:269} {src:scripts/connectors/tracker/jira_sync.py:280} {src:scripts/connectors/tracker/jira_sync.py:284} {src:scripts/connectors/tracker/jira_sync.py:293}.
6. Sync with a status word that has no board name (`status=unknown:WORD`) {src:scripts/connectors/tracker/jira_sync.py:299}.
7. Create stops: a bad or empty title, a bad prefix, a scan hit, an unexpected key from Jira (the key must be the prefix, a hyphen and 1 to 9 digits, matched in full), a prefix or tickets folder that is a symbolic link, or a ledger or folder that cannot be written {src:scripts/connectors/tracker/jira_create.py:99} {src:scripts/connectors/tracker/jira_create.py:104} {src:scripts/connectors/tracker/jira_create.py:81}.
8. Drift: any `missing_issue`, `wrong_name`, `wrong_description` or `wrong_status` line, and any per key stop such as no vault folder or a key that does not match the route {src:scripts/connectors/tracker/jira_drift.py:88}.

## The PHI and secret scan

Every string sent to Jira passes the shared secret and PHI scan first, in the exact form it is sent. A hit stops the send and the line names the label, never the text. If the scan cannot run, it stops with `scan-unavailable` and sends nothing {src:scripts/connectors/tracker/outbound_scan.py:17} {src:scripts/connectors/tracker/outbound_scan.py:21} {src:scripts/connectors/tracker/outbound_scan.py:23} {src:scripts/connectors/tracker/outbound_scan.py:25} {src:scripts/connectors/tracker/jira_sync.py:100} {src:scripts/connectors/tracker/jira_sync.py:228}.

**The scan cannot catch a name with no clue.** A patient name written in plain text, with no ID, date or label near it, passes. Keep names out of ticket text. The scan is a safety net, not a permission to write PHI.

Also not caught: a bare `Basic <base64>` header on its own, phone numbers, email addresses, street addresses, diagnosis text, names with no clue, and Social Security numbers written with spaces or dots. Read what you write before you sync.

Output lines hold keys, counts and labels only. Jira names that are printed are cleaned of control, line separator and direction characters (U+200B to U+200F, U+2028 to U+202E, U+2066 to U+2069, U+FEFF) {src:scripts/connectors/tracker/jira_drift.py:55} {src:scripts/connectors/tracker/jira_drift.py:56}.

## Known limits

1. **A crash can repost one comment.** A comment is posted first and the ledger is saved after it. A crash between the two means the next sync can post that comment once more {src:scripts/connectors/tracker/jira_sync.py:231} {src:scripts/connectors/tracker/jira_sync.py:233} {src:scripts/connectors/tracker/jira_sync.py:234}.
2. **The default Jira status names are unverified.** The defaults (`To Do`, `In Progress`, `Done`) are a guess until you check them against your real board. Use `--status WORD=NAME` on `route add` for any name that differs. A word with no name at all prints `unknown:WORD` and sync exits 2 {src:scripts/connectors/tracker/defaults.json:2} {src:scripts/connectors/tracker/jira_sync.py:145} {src:scripts/connectors/tracker/jira_sync.py:299}.
3. **A crash after Jira creates an issue** can leave an issue with no vault folder. When the ledger or the folder cannot be written, the line ends `issue KEY kept; next: fix the cause, then sync KEY --live`. Do not run `create` again. When Jira does not answer or the reply is unreadable, the line ends `check Jira for a new issue before running create again`, because the issue may exist {src:scripts/connectors/tracker/jira_create.py:81}.
4. **ShankarOS `S` and `SOS` tickets cannot use this connector.** Their prefix differs from the Jira project key, and this connector uses the prefix as the project key {src:scripts/connectors/tracker/jira_create.py:74}.

5. **A Jira reply is read whole.** The shared HTTP client reads the full reply before the tracker sees it, so a very large reply is not capped. Deeply nested replies are refused as `unreadable reply`.
6. **Symbolic links are not followed.** A session log, spec, design, validation or state file that is a symbolic link is skipped or refused, and `create` refuses a prefix folder or tickets folder that is a symbolic link {src:scripts/connectors/tracker/ticket_files.py:130}.
7. **Ticket text is stored as UTF-8.** Titles with Japanese, Chinese or emoji characters are written as real characters in the state file. Control, line separator and direction characters stay escaped so the frontmatter stays one line {src:scripts/connectors/tracker/ticket_files.py:225}.

## Where files live

1. Routes: `<state>/config/tracker-routes.json` {src:scripts/connectors/tracker/routes.py:47}.
2. Sync ledger, one per ticket: `<state>/tracker/KEY/sync_ledger.json`. Delete it to make the next sync a first sync {src:scripts/connectors/tracker/cli.py:49} {src:scripts/connectors/tracker/sync_ledger.py:20} {src:scripts/connectors/tracker/sync_ledger.py:39}.
3. Default Jira names, limits and priorities: `scripts/connectors/tracker/defaults.json`, next to the module. A route overrides a status word or an issue type {src:scripts/connectors/tracker/jira_fields.py:19} {src:scripts/connectors/tracker/jira_fields.py:39}.

## Tests

`tests/scripts/connectors/tracker/run.sh` runs the tracker tests. No test makes an outside call. CI runs it in the step named `Tracker connector tests` {src:tests/scripts/connectors/tracker/run.sh:6} {src:.github/workflows/tests.yml:55}.
