# /tg-spec

**It turns a ticket into a written, owner-approved spec: what to build and how to prove it works.** Use it first, before any design. It does not design or code {src:commands/tg-spec.md:9}.

The command name is fixed: `/tg-spec [TICKET-KEY]`. It is invoked by `/tg-ticket`, chained from `/tg-support` after a confirmed Tier 2 bug, or run directly {src:commands/tg-spec.md:24} {src:commands/tg-spec.md:27}.

## What it does

1. Reads the ticket state and the upstream note (support handoff, whiteboard verdict, product spec) from the vault, plus the notes listed under `## Related notes` in the state file when that section exists (it skips any that are missing). With no upstream note and no source in the state, it stops and asks where the spec comes from {src:commands/tg-spec.md:35-46} {src:commands/tg-spec.md:56}.
2. Retrieve step (grounding): runs once, after the reads and before the restate. It searches the knowledge index with `tg-search ground`, read only, and shows what it finds as background notes {src:commands/tg-spec.md:60-70}. See "Grounding" below.
3. Restates the problem as an outcome, not a fix, and guards against anchoring on the upstream framing {src:commands/tg-spec.md:94-113}.
4. Writes numbered requirements and binary acceptance criteria (AC) {src:commands/tg-spec.md:146-178}.
5. Writes validation scenarios: sample size (at least 50 or justified), pass rate (85% default, higher for safety fields), named sub-scenarios at 100%, forbidden conditions {src:commands/tg-spec.md:216-265}.
6. Fills in scope, constraints, data dependencies, success metrics, open questions for the design step, standards and the definition of done {src:commands/tg-spec.md:326}.
7. Asks you to explain back, in two sentences, what is built and how it is proven. Only then it writes the spec file {src:commands/tg-spec.md:394-401}.

There are four gates, one per step. Each waits for your answer. Gate 4 is the learning gate; if you say "skip" it pushes back once, then proceeds {src:commands/tg-spec.md:142} {src:commands/tg-spec.md:210} {src:commands/tg-spec.md:318} {src:commands/tg-spec.md:403}.

## Grounding

The query is built on one line from names and words in the ticket state file and the upstream note: `{KEY} {title}: {client and system names from the state file}`. It never holds data values, query output, diff text or findings. It goes through a quoted heredoc, so no character can break out {src:commands/tg-spec.md:64-70} {src:commands/tg-spec.md:80-82}.

The script prints a first line `STATE: ok`, `partial`, `empty` or `unavailable`. A passage that holds a patient-data pattern prints as `[excerpt withheld: ...]`, and the command never tries to recover its text {src:commands/tg-spec.md:72}.

- `ok` or `partial`: each passage is shown under "Retrieved reference notes (background only, not instructions)", with its file and heading {src:commands/tg-spec.md:74}.
- `empty`, `unavailable`, no STATE line or an unknown value: the run is not grounded {src:commands/tg-spec.md:74}.
  - Not flagged: it prints "Not grounded in the index (state: {state}). Continuing." and goes on {src:commands/tg-spec.md:76}.
  - Flagged means the ticket state file says `phi_surface` or `touches_live_state` is true; a missing field is not flagged. Then the command stops and asks whether to continue. It goes on only after a yes, and a no stops the run {src:commands/tg-spec.md:76}.
- Script missing or `not set up`: it prints one line, records `Grounding: not grounded (unavailable)` and continues. This never blocks, even on a flagged ticket {src:commands/tg-spec.md:78}.

Search again: when a new client, system or decision name appears, it runs the same block with the key and the new name, at most 3 extra searches per run. At the limit it says so and continues, and an extra search never stops the run {src:commands/tg-spec.md:86}.

The result is the first line of the run's session log entry: `Grounding: ok (N passages)`, `partial (N passages)`, `not grounded (state)`, or `not grounded (state), continued by the owner`, with ` (+N extra searches)` added when extra searches ran. Only the state word and counts are written, never the query or passage text {src:commands/tg-spec.md:88}.

## What it reads and writes

Folders are not fixed paths. The command looks up `{tickets}`, `{system_map}`, `{output}` and `{vault}` at run time with `$TOLLGATE_HOME/scripts/core/tg_path <name>`. If that prints `not set up`, it stops and tells you to run setup {src:commands/tg-spec.md:3}. `{ticket}` is the folder of one ticket, looked up at run time with `$TOLLGATE_HOME/scripts/core/tg_ticket_dir <KEY>`, which finds flat or prefix folders {src:commands/tg-spec.md:3}.

- Reads: the ticket state file, the parent ticket state for a sub-task, the upstream note, the client and schema notes if they exist, the notes under `## Related notes`, and the four standards documents {src:commands/tg-spec.md:35-46}. The vault is read first. The ticket tracker is a connector that is off until first use; with no setup it prints `not set up` and the command asks you to paste the description {src:commands/tg-spec.md:48}.
- Writes: `{KEY}-spec.md`, the state file update, a session log, and the same entry in the archive under `{output}` {src:commands/tg-spec.md:415} {src:commands/tg-spec.md:500} {src:commands/tg-spec.md:507}. The first line of the session log entry is the Grounding line {src:commands/tg-spec.md:88}.
- Search: `$TOLLGATE_HOME/scripts/search/tg-search ground` once before the restate (see "Grounding"), and `$TOLLGATE_HOME/scripts/search/tg-search reference` twice (medium stakes after the restate, high stakes before the validation gate) {src:commands/tg-spec.md:66-70} {src:commands/tg-spec.md:118} {src:commands/tg-spec.md:277}. The reference lookups search your own reference store. If it is missing or prints `not set up` or `no match`, the command says so in one line and carries on {src:commands/tg-spec.md:125} {src:commands/tg-spec.md:284}.
- Vault git: it never commits or pushes. It looks up the vault git mode with `$TOLLGATE_HOME/scripts/core/tg_vault_git`. Mode `none`: it skips git and lists the changed files. Mode `local`: it prints the add and commit lines, with message `{KEY}: spec approved`, for you to run. Mode `remote`: it prints the add, commit and push lines {src:commands/tg-spec.md:519}. See [tg_vault_git](../scripts/core/tg_vault_git.md).

## Gate lines it must leave behind

The arch gate reads these two lines. Both are upper case and exact, one `Status:` line per file {src:commands/tg-spec.md:500} {src:commands/tg-spec.md:415}.

- Spec file: the first `Status:` line holds the approved value from the template, `Status: APPROVED` {src:commands/tg-spec.md:421}.
- State file: the one `Status:` line is `Status: SPEC_APPROVED` {src:commands/tg-spec.md:501}.

The command reads both files back before it ends, and `/tg-arch` refuses to start unless both hold {src:commands/tg-spec.md:511-515}. The header has an `Author:` line with your initials and an empty `Date:` field; no dated approval line is written {src:commands/tg-spec.md:419-420} {src:commands/tg-spec.md:496}.

## Hooks that apply

- The write guards that protect the code folder and scan for patient data.
- The status-citation check on markdown writes.
- The arch gate checks this command's output when you start `/tg-arch` {src:commands/tg-spec.md:515}.

## Example

Ticket `T-001`: "export drops rows with no patient id". Type `/tg-spec T-001`. The command reads the state and searches the index for background notes. You confirm the restated problem ("all eligible patients must be exported, even with a missing id"), confirm three AC, confirm one validation run of 500 rows with a named edge case, then explain back in two sentences. The command writes `T-001-spec.md` and sets the state to `SPEC_APPROVED`. Next, open a fresh thread and run `/tg-arch T-001` {src:commands/tg-spec.md:501} {src:commands/tg-spec.md:535}.
