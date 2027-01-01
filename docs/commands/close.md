# /tg-close

**It closes a work block with no questions: it writes the session log, memory, notes, trajectory and conversation capture, commits the vault by explicit path, and on a finished ticket also writes the terminal status, syncs the tracker, retires the session logs and cleans up.** The command file is 120 lines at most. Every step either calls one close script or is marked `(judgment)`, which means you write the text {src:commands/tg-close.md:12}.

The command name is fixed: `/tg-close` or `/tg-close [KEY]`. There is no mode flag. Step 1 decides ticket or session from evidence {src:commands/tg-close.md:4} {src:commands/tg-close.md:20}.

## How it decides

Step 1 runs `tg-close-tool close_evidence`. It prints `ticket` (a terminal status already written, a merged pull request on a branch that starts with the key, or a board status that maps to a terminal word) or `session` with a reason. Core steps always run. Ticket steps run only on `ticket`, and it never guesses {src:commands/tg-close.md:10} {src:commands/tg-close.md:20}. See [close_evidence](../scripts/close/close_evidence.md).

## What it does

Core steps, every close {src:commands/tg-close.md:20-30}:

1. Evidence.
2. Cost line. A stale line prints `Cost: not tracked` ([cost_line](../scripts/close/cost_line.md)).
3. The trajectory file name ([trajectory_sweep](../scripts/close/trajectory_sweep.md)).
4. Review (judgment). On a ticket close it adds "Risks and Unknowns" from what it saw and asks nothing.
5. Session log entry (judgment), then the append, which keeps 20 entries at most ([session_log](../scripts/close/session_log.md)).
6. Memory (judgment): update the file that already covers a point, create one only when none fits.
7. Vault notes (judgment), with the promotion gate: a finding a future session should know goes to patterns, decisions or learnings, not the session file.
8. The trajectory text (judgment), and the capture of the turns, with PHI turns dropped ([capture_turns](../scripts/close/capture_turns.md)).
9. In a session close only: a change note for Tollgate (judgment). No git runs against Tollgate.

Ticket steps, only on a ticket close {src:commands/tg-close.md:34-41}:

1. Terminal status ([state_close](../scripts/close/state_close.md)). If the status cannot be read, it asks once, with the board's own choices. A second invalid answer stops with nothing written.
2. The shipped record (judgment) at `<ticket folder>/shipped/KEY-shipped.md`.
3. The tracker step ([tracker_close](../scripts/close/tracker_close.md)). It runs before retirement because the sync reads the session logs and retirement moves them.
4. Retirement of the session logs, with an outcome sentence it writes.
5. The dead link check ([health_baseline](../scripts/close/health_baseline.md)), final state charts ([final_state](../scripts/close/final_state.md)), worktree sweep ([worktree_sweep](../scripts/close/worktree_sweep.md)) and scratch cleanup ([scratch_cleanup](../scripts/close/scratch_cleanup.md)).

Then, in every close: the secret and PHI scan of each file written this run ([close_scan](../scripts/close/close_scan.md)), the vault commit, and on a ticket close the four outcome checks ([close_outcome](../scripts/close/close_outcome.md)) {src:commands/tg-close.md:45-47}.

## What it reads and writes

Folders are looked up at run time with `$TOLLGATE_HOME/scripts/core/tg_path <name>` and `tg_ticket_dir` {src:commands/tg-close.md:6}. The close tools run through one fixed dispatcher, `$TOLLGATE_HOME/scripts/close/tg-close-tool`, so one permission rule covers them all {src:commands/tg-close.md:7}. See [tg-close-tool](../scripts/close/tg-close-tool.md). Rules the close stores (tracker comment, tracker status, vault push) live in the state folder, set by [close_rules](../scripts/close/close_rules.md).

- Vault files: the session log in the landing folder, session notes, the trajectory, the conversation capture, the shipped record, the state file (terminal status and final state charts), memory notes and optional decisions, learnings and patterns.
- Memory files go in `{memory}` in the state folder, outside the vault {src:commands/tg-close.md:26}.
- It does not call `tg-search`.

## Commit and push

The close commits the vault itself, through one tool: `tg-close-tool vault_commit` {src:commands/tg-close.md:46}. This is a deliberate change. Decision 9 of TG-21 overrides technical rule 24 ("never auto-commit") for the close's own vault commit only. Every other commit in every repo still asks first. The tool commits explicit paths under the allowed vault folders, builds its own message, runs the scan first, and never uses `--no-verify`, `--force` or a wildcard. See [vault_commit](../scripts/close/vault_commit.md).

- The vault git mode decides: `none` lists the files and runs no git, `local` commits, `remote` commits and pushes only under a stored `auto` push rule. With no rule it prints the push line {src:commands/tg-close.md:46}.
- Other sessions' finished trajectory files are added with `--sweep`. Anything else dirty is named in one line and left unstaged.
- The command never runs git on the vault by hand, and never edits Tollgate or runs git against it {src:commands/tg-close.md:14}.

## Stop points

- It asks in one case only: the terminal status cannot be read {src:commands/tg-close.md:11} {src:commands/tg-close.md:34}.
- It stops on a scan finding. It removes the text, scans again and does not commit until clean {src:commands/tg-close.md:45}.
- A failed step is reported in the confirm block and the close goes on {src:commands/tg-close.md:12}.

## What it never does

- Never puts PHI, secrets or tokens in a file or output {src:commands/tg-close.md:16}.
- Never posts a tracker draft itself. Only a stored `auto` rule syncs {src:commands/tg-close.md:36}.
- Never prints a starter prompt on a ticket close. A session close ends with one, with a `/tg-start` fallback {src:commands/tg-close.md:63} {src:commands/tg-close.md:65-82}.

## Example

```
/tg-close
```

After a merged pull request it prints `ticket`, writes the status, syncs the tracker if both rules are `auto`, commits the vault, and prints four pass or fail lines. Without evidence it closes as a session and ends with a starter prompt for the next thread.
