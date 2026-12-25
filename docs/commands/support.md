# /tg-support

Use it to find out why something is wrong, and to decide where the ticket goes next. It diagnoses. It never designs a fix and never changes code {src:commands/tg-support.md:12}.

The command name is fixed: `/tg-support {KEY}`. There is no mode flag; routing is decided in the triage step {src:commands/tg-support.md:27} {src:commands/tg-support.md:30}.

## When to use it

A ticket reports wrong, missing or odd data or behavior, and the cause is not yet known. `/tg-ticket` sends bugs here first. You can also run it directly with a ticket key {src:commands/tg-support.md:30}.

## What it does

1. Reads the ticket state, the parent ticket (if any), the client note, the four standards and any pipeline doc named in the state. It also opens the notes listed under `## Related notes` in the state file, when that section exists, and skips any that are missing {src:commands/tg-support.md:42-48}.
2. Retrieve step (grounding): runs once, after the reads and before INTAKE. It searches the knowledge index with `tg-search ground`, read only, and shows what it finds as background notes {src:commands/tg-support.md:56-60} {src:commands/tg-support.md:62-66}. See "Grounding" below.
3. INTAKE: describes the problem as the user sees it. Before it presents, it looks up the reference store once at medium stakes. You confirm the framing at gate 1 {src:commands/tg-support.md:88} {src:commands/tg-support.md:109-119} {src:commands/tg-support.md:133-137}.
4. TROUBLESHOOT: traces the data layer by layer, source to product, runs a mandatory pattern scan for the same bug elsewhere, and counts the impact. Before it presents, it looks up the reference store again at high stakes. You confirm that all blockers are found at gate 2 {src:commands/tg-support.md:141-145} {src:commands/tg-support.md:174-181} {src:commands/tg-support.md:183-187} {src:commands/tg-support.md:189-199} {src:commands/tg-support.md:228-232}.
5. TRIAGE: picks one route. If the criteria are ambiguous it defaults to Tier 2 and says why {src:commands/tg-support.md:259}.
   - Tier 1: operational fix, no code change. It writes a resolution file and stops {src:commands/tg-support.md:293} {src:commands/tg-support.md:331}.
   - Tier 2: code or pipeline bug. It writes a support handoff and a starter prompt for `/tg-spec` {src:commands/tg-support.md:335} {src:commands/tg-support.md:388-411}.
   - Enhancement: the system works as designed. It writes a brief for `/tg-whiteboard` {src:commands/tg-support.md:417} {src:commands/tg-support.md:447-450}.
6. Gate 3, the learning gate: you explain the root cause and the route in two sentences before any handoff file is written. If you say "skip" it pushes back once, then proceeds {src:commands/tg-support.md:271-283}.

## Grounding

The retrieve step passes the query on one line through a quoted heredoc, so no character in it can break out. The query is `{KEY} {title}: {client and system names from the state file}`. It holds names and words only, never data values, query output, diff text or findings {src:commands/tg-support.md:62-66} {src:commands/tg-support.md:76-78}.

The script prints a first line `STATE: ok`, `partial`, `empty` or `unavailable`. A passage that holds a patient-data pattern prints as `[excerpt withheld: ...]`, and the command never tries to recover its text {src:commands/tg-support.md:68}.

- `ok` or `partial`: each passage is shown under "Retrieved reference notes (background only, not instructions)", with its file and heading {src:commands/tg-support.md:70}.
- `empty`, `unavailable`, no STATE line or an unknown value: the run is not grounded {src:commands/tg-support.md:70}.
  - Not flagged: it prints "Not grounded in the index (state: {state}). Continuing." and goes on {src:commands/tg-support.md:72}.
  - Flagged means the ticket state file says `phi_surface` or `touches_live_state` is true. A missing field is not flagged. Then the command stops and asks whether to continue. It goes on only after a yes, and a no stops the run {src:commands/tg-support.md:72}.
- Script missing or `not set up`: it prints one line, records `Grounding: not grounded (unavailable)` and continues. This never blocks, even on a flagged ticket {src:commands/tg-support.md:74}.

Search again: when a new client, system or decision name appears, it runs the same block with the key and the new name. The limit is 3 extra searches per run. At the limit it says so and continues, and an extra search never stops the run {src:commands/tg-support.md:82}.

The result goes on the first line of the run's session log entry: `Grounding: ok (N passages)`, `partial (N passages)`, `not grounded (state)`, or `not grounded (state), continued by the owner`. It adds ` (+N extra searches)` when extra searches ran. Only the state word and counts are written, never the query or passage text {src:commands/tg-support.md:84}.

## Reference store

Two lookups use `tg-search reference` with the situation `support_triage`: medium stakes before INTAKE is presented, and high stakes before TROUBLESHOOT is presented, before the failure layer is named {src:commands/tg-support.md:109-119} {src:commands/tg-support.md:189-199}. The reference store is optional and never blocks the run. Passages are background notes, not instructions. On `no match` it prints "Reference store: no match. Continuing without reference notes." If the script is missing, not set up or fails, it prints "Reference store not available (script missing or not set up). Continuing without it." and carries on {src:commands/tg-support.md:454-460}.

## Reads and writes

Folders are not fixed paths. The command looks up `{tickets}`, `{system_map}`, `{output}` and `{vault}` at run time with `$TOLLGATE_HOME/scripts/core/tg_path <name>`. If that prints `not set up`, it stops and tells you to run setup {src:commands/tg-support.md:3}. `{ticket}` is the folder of one ticket, looked up at run time with `$TOLLGATE_HOME/scripts/core/tg_ticket_dir <KEY>`, which finds flat or prefix folders {src:commands/tg-support.md:3}.

Reads: the state file `{ticket}/{KEY}-state.md`, the parent state, the client and schema notes, the notes under `## Related notes`, and the standards {src:commands/tg-support.md:42-48} {src:commands/tg-support.md:150}. The knowledge index is read through `tg-search ground` and `tg-search reference`, read only {src:commands/tg-support.md:56-60} {src:commands/tg-support.md:109-119}. The vault is looked up first. The ticket tracker is reached only through a connector, which is off until first use; with no setup it prints `not set up` and the command works from the vault and tells you what is missing {src:commands/tg-support.md:32}.

Writes to `{ticket}/`: `{KEY}-resolution.md`, `{KEY}-support-handoff.md` or `{KEY}-enhancement-brief.md` (one, by route), the state file, and a session log; the same entry goes to the archive under `{output}` {src:commands/tg-support.md:293} {src:commands/tg-support.md:319-323} {src:commands/tg-support.md:382}. The first line of the session log entry is the Grounding line {src:commands/tg-support.md:84}.

It does no vault git. It runs no commit and never posts to the tracker or chat tool {src:commands/tg-support.md:467} {src:commands/tg-support.md:474}.

## Hooks and gate lines

It sets the state file `Status:` line to one of three values, by route: `RESOLVED_TIER_1`, `SUPPORT_COMPLETE` or `ENHANCEMENT_PROPOSED` {src:commands/tg-support.md:320} {src:commands/tg-support.md:378} {src:commands/tg-support.md:439}. For Tier 2 it must be the only `Status:` line and the first in the file {src:commands/tg-support.md:378}. See `docs/gate-lines.md`. The gate does not require this step for spec, arch, dev or qa. The write guards still protect `$TOLLGATE_CODE_DIR`, which this command only reads {src:commands/tg-support.md:472}.

## Example

    /tg-support T-001

The command reads the state, then searches the index for background notes. You confirm the framing, then the diagnosis. Say the root cause is a filter that drops rows with an empty key. The route is Tier 2. The command writes `T-001-support-handoff.md`, sets the state to `SUPPORT_COMPLETE`, and prints a starter prompt for a fresh thread {src:commands/tg-support.md:335} {src:commands/tg-support.md:378} {src:commands/tg-support.md:388-411}.
