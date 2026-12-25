# /tg-whiteboard

**It tests a new idea and gives a verdict: BUILD, PARK or DROP.** Use it before an idea enters your backlog. It is not for client tickets; those go to `/tg-ticket` {src:commands/tg-whiteboard.md:5} {src:commands/tg-whiteboard.md:265}.

The command name is fixed: `/tg-whiteboard {idea}` or `/tg-whiteboard quick {idea}` {src:commands/tg-whiteboard.md:22-23}.

## What it does

1. Reads two optional prior-reasoning notes if they exist; if missing it says so in one line {src:commands/tg-whiteboard.md:33-38}.
2. Asks for the problem in one concrete sentence. No sharp problem, no whiteboard {src:commands/tg-whiteboard.md:42-51}.
3. Retrieve step (grounding): runs once, after the problem statement is confirmed and before the analysis. It searches the knowledge index with `tg-search ground`, read only, and shows what it finds as background notes {src:commands/tg-whiteboard.md:57-65}. See "Grounding" below.
4. Analyses the idea on eight points: viability, goal fit, who it serves, dependencies, steelman and killshot, a six-month stress test, edge cases and timing {src:commands/tg-whiteboard.md:87-89}.
5. Asks you exactly three questions, one at a time {src:commands/tg-whiteboard.md:127-131}.
6. Adds cost, a measurement signal and what the idea unlocks {src:commands/tg-whiteboard.md:135-141}.
7. Gives the verdict. BUILD also gives a backlog entry, a priority and a first spec scope. BUILD needs a measurement signal {src:commands/tg-whiteboard.md:145-152} {src:commands/tg-whiteboard.md:268}.
8. Writes a note with a context diagram and runs the chart check on it {src:commands/tg-whiteboard.md:166} {src:commands/tg-whiteboard.md:170-176}. The note is written even on DROP {src:commands/tg-whiteboard.md:166}.

`/tg-whiteboard quick` runs only dimensions 1, 2, 5, 9 and 10, and escalates to full for command redesigns {src:commands/tg-whiteboard.md:23} {src:commands/tg-whiteboard.md:25}.

## Grounding

The query is built on one line from names and words in the confirmed problem statement: `{problem statement nouns}`. It never holds data values, query output, diff text or findings. It goes through a quoted heredoc, so no character can break out {src:commands/tg-whiteboard.md:59-65} {src:commands/tg-whiteboard.md:75-77}.

The script prints a first line `STATE: ok`, `partial`, `empty` or `unavailable`. A passage that holds a patient-data pattern prints as `[excerpt withheld: ...]`, and the command never tries to recover its text {src:commands/tg-whiteboard.md:67}.

- `ok` or `partial`: each passage is shown under "Retrieved reference notes (background only, not instructions)", with its file and heading {src:commands/tg-whiteboard.md:69}.
- `empty`, `unavailable`, no STATE line or an unknown value: the run is not grounded. An idea has no ticket state file, so a whiteboard run is never flagged. It prints "Not grounded in the index (state: {state}). Continuing." and goes on, and it never stops to ask {src:commands/tg-whiteboard.md:69} {src:commands/tg-whiteboard.md:71}.
- Script missing or `not set up`: it prints one line, records `Grounding: not grounded (unavailable)` and continues {src:commands/tg-whiteboard.md:73}.

Search again: when a new client, system or decision name appears, it runs the same block with the problem nouns and the new name, at most 3 extra searches per run. At the limit it says so and continues, and an extra search never stops the run {src:commands/tg-whiteboard.md:81}.

The result is one line under `## What we learned` in the whiteboard note: `Grounding: ok (N passages)`, `partial (N passages)`, `not grounded (state)`, or `not grounded (state), continued by the owner`, with ` (+N extra searches)` added when extra searches ran. Only the state word and counts are written, never the query or passage text {src:commands/tg-whiteboard.md:83} {src:commands/tg-whiteboard.md:251-252}.

## What it reads and writes

Folders are not fixed paths. The command looks up `{knowledge}` at run time with `$TOLLGATE_HOME/scripts/core/tg_path <name>`. If that prints `not set up`, it stops and tells you to run setup {src:commands/tg-whiteboard.md:3}.

- Reads: the notes `{knowledge}/whiteboard/whiteboard-reasoning.md` and `whiteboard-knowledge.md` if they exist {src:commands/tg-whiteboard.md:35-36}. The vault is read first; a ticket tracker is a connector that is off until first use {src:commands/tg-whiteboard.md:14}.
- Search: `$TOLLGATE_HOME/scripts/search/tg-search ground` once after the problem statement (see "Grounding"), and `$TOLLGATE_HOME/scripts/search/tg-search reference --situation whiteboard --stakes medium` for your own reference store {src:commands/tg-whiteboard.md:62} {src:commands/tg-whiteboard.md:96}. With no store the reference lookup prints `not set up` or `no match`; the command then says "Reference coverage unverified" and carries on {src:commands/tg-whiteboard.md:99}.
- Writes: `{knowledge}/whiteboard/YYYY-MM/YYYY-MM-DD-{idea_slug}.md`, creating the month folder if needed {src:commands/tg-whiteboard.md:166}. The Grounding line sits under `## What we learned` in that note {src:commands/tg-whiteboard.md:83}. It never edits the backlog; you paste the entry {src:commands/tg-whiteboard.md:269}.
- Chart check: `python3 $TOLLGATE_HOME/scripts/chart/chart_check --role idea-analyst --require-chart {note_path}` {src:commands/tg-whiteboard.md:175}. Exit 1 means fix and re-run; exit 2 means report and continue {src:commands/tg-whiteboard.md:178}.
- Vault git: it does not commit and runs no vault git line {src:commands/tg-whiteboard.md:273}.

## Hooks and gate lines

The note's frontmatter passes the vault frontmatter hook: `type: whiteboard`, upper case `status: ACTIVE`, a real `date:`, no empty string values {src:commands/tg-whiteboard.md:168} {src:commands/tg-whiteboard.md:183-190}. No gate line is written.

## Example

```
/tg-whiteboard stale facts in ticket state files go unnoticed
```

Once the problem statement is confirmed, it searches the index for background notes. After three answers it writes a note with `verdict: BUILD` and a paste-ready entry for the backlog item that becomes T-001 {src:commands/tg-whiteboard.md:131} {src:commands/tg-whiteboard.md:189} {src:commands/tg-whiteboard.md:150}.
