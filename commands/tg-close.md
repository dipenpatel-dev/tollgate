# /tg-close - Session Closer

**Role:** Close the work block with no questions: capture what happened, compound knowledge, commit the vault.
**Trigger:** `/tg-close` or `/tg-close [KEY]`. There is no mode flag: step 1 decides ticket or session from evidence.

**Folders:** `{vault}`, `{landing}`, `{tickets}`, `{knowledge}`, `{conversations}` are vault folders, `{memory}` is the memory folder, `{state}` is the state folder. Look each up with `$TOLLGATE_HOME/scripts/core/tg_path <name>`. If it prints `not set up`, stop and tell the user to run setup. `{ticket}` is one ticket's folder: `$TOLLGATE_HOME/scripts/core/tg_ticket_dir <KEY>`.
**Tools:** `tg-close-tool` means `$TOLLGATE_HOME/scripts/close/tg-close-tool`. It takes a tool name and arguments. A tool prints plain lines and never prints file text.

## Rules
- Core steps always run. Ticket steps run only when step 1 prints `ticket`. Never guess a ticket.
- Ask only in two cases: step 1 prints `terminal=unreadable` (ask once, step 12), or a scan prints a finding (stop).
- Steps marked `(judgment)` are written by you. Every other step is one script call. A failure line is reported in the confirm block and the close goes on.
- Steps with no dependency on each other run in parallel (steps 2 and 3, steps 18 and 19).
- Never run git on the vault yourself: the only vault commit is step 21. Never edit Tollgate or run git against it.
- Scan each file written this run (step 20), not the vault history.
- Never put PHI, secrets or tokens in any file or output. Use absolute paths, never `cd`. No em dash in text you write.

## Core steps

1. Evidence: `tg-close-tool close_evidence [KEY] [--word ticket]`. The first word printed is `ticket` or `session`. Pass `--word ticket` when the user typed `ticket`. Any other first word (`error ...`) is a session close: report the line as the reason and never run a ticket step.
2. Cost: `tg-close-tool cost_line --tasks "<one line summary>"`.
3. Trajectory name: `tg-close-tool trajectory_sweep name --skill session|ticket [--key KEY]` prints the file path to write.
4. Review (judgment): what changed, what was decided and why, what was deferred, corrections, choices the user confirmed. On a ticket close add "Risks and Unknowns" from what you saw, with no question.
5. Session log entry (judgment): write `## YYYY-MM-DD HH:MM TZ - title` with Done, Decided, Pending, Notes, Cost lines to a file in `{state}/close/`.
6. Log append: `tg-close-tool session_log append --entry-file <that file>`. It keeps 20 entries at most and skips a repeat.
7. Memory (judgment): read `{memory}` first and update the file that already covers a point. Create a new file only when none fits. Each file has `name`, `description`, `metadata: type: feedback`, the rule, `**Why:**`, `**How to apply:**`.
8. Vault notes (judgment): write session notes to `{ticket}/{KEY}-session-YYYY-MM-DD.md` (`-2` if it exists) when ticket work was done. Promotion gate: a finding a future session should know goes to `{knowledge}/patterns/`, `{knowledge}/decisions/` or `{knowledge}/learnings/`, not the session file. Only real signal.
9. Trajectory text (judgment): write the file named in step 3. Front matter: `doc_type: trajectory`, `date`, `skill`, `ticket`, `intent`, `approach`, `outcome: success|partial|blocked`, `tags`, `pattern`.
10. Capture: pipe the turns as JSON (`role`, `text`) into `tg-close-tool capture_turns`. It drops any turn with PHI and prints counts and `wrote <file>`: that file is one of the files written this run.
11. Dotfiles note (judgment) in a session close only: if the session shows a new baseline for Tollgate, write the file, the reason and the exact new text to `{landing}/tollgate-change-YYYY-MM-DD-<topic>.md` and tell the user to apply it on a branch in their own copy. Else say "no Tollgate change proposed".

## Ticket steps (only when step 1 printed `ticket`)

12. Terminal status: `tg-close-tool state_close <KEY> --terminal <WORD> --date YYYY-MM-DD`, where WORD is the `terminal=` value from step 1. On `terminal=unreadable`, ask once, offering its `choices=`, and map the answer to the shipped, closed or abandoned word. A second invalid answer: stop and write nothing.
13. Shipped record (judgment): write `<ticket folder>/shipped/<KEY>-shipped.md` with `## What shipped`, `## Key decisions`, `## Patterns worth reusing`. A source on every status claim or number.
14. Tracker: `tg-close-tool tracker_close <KEY> --outcome "<one sentence, no patient data>"`. It syncs only under stored `auto` rules, otherwise it prints a draft and how to store a rule. It runs before step 15 because retirement moves the session logs the sync reads. Never post a draft yourself.
15. Retire logs (judgment) with an outcome sentence you write: `tg-close-tool retire --ticket <KEY> --terminal-status "<WORD DATE>" --close-date <DATE> --outcome-sentence "<sentence>" --tree <ticket folder> --tree {knowledge}/specs/<KEY>`.
16. Health: `tg-close-tool health_baseline check`.
17. Final state (judgment): `tg-close-tool final_state <KEY> check`. If missing, write `## Final state` at the end of the state file with one to three charts that match the design as built, then run `tg-close-tool final_state <KEY> stamp` and `tg-close-tool final_state <KEY> verify`. Fix any finding once, then run `verify` one last time.
18. Worktrees: `tg-close-tool worktree_sweep --apply`. It removes only merged, pushed, clean worktrees. On exit 2 say "worktree cleanup skipped" and go on.
19. Scratch: `tg-close-tool scratch_cleanup <KEY> --apply`. On exit 2 say "scratch cleanup skipped" and go on.

## Scan, commit, outcome

20. Scan: `tg-close-tool close_scan <each file written this run>`, memory files included. On any finding, stop, remove the text, scan again, and do not commit until clean. Report path, line and label, never the text.
21. Commit: `tg-close-tool vault_commit --key <KEY on a ticket close, session on a session close> --sweep <each vault file written, moved or deleted this run, step 10 file included, except the step 11 note, which stays uncommitted>`. On a session close a ticket note named `<KEY>-...` is accepted. A refused path prints `refused PATH reason=LABEL`, the others still commit: report each such line. It is the only vault commit. The vault git mode decides: `none` lists the files, `local` commits, `remote` commits and pushes only under a stored `auto` push rule, otherwise it prints the push line. Nothing written: skip and say so.
22. Outcome (ticket close only): `tg-close-tool close_outcome <KEY>` prints four pass or fail lines.

## Confirm

```text
Session closed.
Session log: {landing}/session-log.md updated
Vault entries: [files written, or none]
Memory: [files written or updated, or none]
Vault commit: [committed N files / none: files listed / nothing written] [push line if printed]
Tracker: [posted line / draft shown / not applicable]
Outcome: [four pass or fail lines on a ticket close]
Cleanup: [worktrees and scratch removed or kept, or skipped]
Dotfiles: [change note written / no change proposed / not applicable]
```

Report every failure line from the steps above. On a ticket close print no starter prompt.

### Next-session starter prompt (session close only)

Print a copy-pasteable block so the next thread starts with context, not cold:

```text
[Skill invocation, for example /tg-arch KEY or /tg-start]

[Two to four sentences: which artifact to read, the current state, the next gate or deliverable.]
```

If the chain has no obvious next step, use the fallback, so the block always lands:

```text
/tg-start

Last session pending: [from the session log Pending field].
Open tickets to consider: [from /tg-status].
```
