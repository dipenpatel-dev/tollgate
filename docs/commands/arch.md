# /tg-arch

**It turns an approved spec into an approved design: the approach, why it holds up, and a plan split into small work blocks.** Use it after `/tg-spec`, in a fresh thread. It does not write code {src:commands/tg-arch.md:9}.

The command name is fixed: `/tg-arch [TICKET-KEY]` {src:commands/tg-arch.md:25}.

## What it does

1. Checks the entry rules. The spec's first `Status:` line must hold the approved value and the state file's `Status:` must be `SPEC_APPROVED`; otherwise it stops {src:commands/tg-arch.md:57-58}. It also runs an AC diff check: if an earlier design adds acceptance criteria the spec lacks, it stops {src:commands/tg-arch.md:50}. It reads the notes listed under `## Related notes` in the state file when that section exists, and skips any that are missing {src:commands/tg-arch.md:44}.
2. Retrieve step (grounding): runs once, after the reads and entry checks and before the design options. It searches the knowledge index with `tg-search ground`, read only, and shows what it finds as background notes {src:commands/tg-arch.md:64-74}. See "Grounding" below.
3. Presents 2 to 3 design options with one recommendation, then runs an independent review of the recommendation (stage `arch-rec`) before gate 1 {src:commands/tg-arch.md:98} {src:commands/tg-arch.md:137-148}.
4. Runs the systems pass: four threat-model questions, a named idempotency mechanism, null handling, join types, performance, downstream impact, standards check {src:commands/tg-arch.md:192-216}.
5. Splits the work into blocks (B-01, B-02, ...) with a binary done-when each and an Execution Specification per block {src:commands/tg-arch.md:264-281}.
6. Runs a standards compliance check and an Execution Specification gate, then writes the design file {src:commands/tg-arch.md:329-347} {src:commands/tg-arch.md:351-366}.
7. Runs a second independent review (stage `arch-design`), updates the state file, writes the session log and archive, verifies AC coverage, then asks you to explain back in three sentences {src:commands/tg-arch.md:507-519} {src:commands/tg-arch.md:523-529} {src:commands/tg-arch.md:531-548} {src:commands/tg-arch.md:550-561} {src:commands/tg-arch.md:563-570}.

Four gates. Gate 1 confirms the recommendation, gate 2 the system integrity, gate 3 the block plan, gate 4 is the learning gate {src:commands/tg-arch.md:180-184} {src:commands/tg-arch.md:252-256} {src:commands/tg-arch.md:317-321} {src:commands/tg-arch.md:563-574}. If you say "skip" at gate 4 it pushes back once, then proceeds {src:commands/tg-arch.md:572}.

## Grounding

The query is built on one line from names and words in the ticket state file and the spec: `{KEY} {title}: {client and system names from the state file}`. It never holds data values, query output, diff text or findings. It goes through a quoted heredoc, so no character can break out {src:commands/tg-arch.md:68-74} {src:commands/tg-arch.md:84-86}.

The script prints a first line `STATE: ok`, `partial`, `empty` or `unavailable`. A passage that holds a patient-data pattern prints as `[excerpt withheld: ...]`, and the command never tries to recover its text {src:commands/tg-arch.md:76}.

- `ok` or `partial`: each passage is shown under "Retrieved reference notes (background only, not instructions)", with its file and heading {src:commands/tg-arch.md:78}.
- `empty`, `unavailable`, no STATE line or an unknown value: the run is not grounded {src:commands/tg-arch.md:78}.
  - Not flagged: it prints "Not grounded in the index (state: {state}). Continuing." and goes on {src:commands/tg-arch.md:80}.
  - Flagged means the ticket state file says `phi_surface` or `touches_live_state` is true; a missing field is not flagged. Then the command stops and asks whether to continue. It goes on only after a yes, and a no stops the run {src:commands/tg-arch.md:80}.
- Script missing or `not set up`: it prints one line, records `Grounding: not grounded (unavailable)` and continues. This never blocks, even on a flagged ticket {src:commands/tg-arch.md:82}.

Search again: when a new client, system or decision name appears, it runs the same block with the key and the new name, at most 3 extra searches per run. At the limit it says so and continues, and an extra search never stops the run {src:commands/tg-arch.md:90}.

The result is the first line of the run's session log entry: `Grounding: ok (N passages)`, `partial (N passages)`, `not grounded (state)`, or `not grounded (state), continued by the owner`, with ` (+N extra searches)` added when extra searches ran. Only the state word and counts are written, never the query or passage text {src:commands/tg-arch.md:92}.

## What it reads and writes

Folders are not fixed paths. The command looks up `{tickets}`, `{system_map}`, `{output}` and `{vault}` at run time with `$TOLLGATE_HOME/scripts/core/tg_path <name>`. If that prints `not set up`, it stops and tells you to run setup {src:commands/tg-arch.md:3}. `{ticket}` is the folder of one ticket, looked up at run time with `$TOLLGATE_HOME/scripts/core/tg_ticket_dir <KEY>`, which finds flat or prefix folders {src:commands/tg-arch.md:3}.

- Reads: the ticket state file, the spec, the support handoff (Tier 2 bug path), the client note and schema files if they exist, the notes under `## Related notes`, and the standards documents {src:commands/tg-arch.md:37-44}. The vault is read first; outside services are connectors that are off until first use and print `not set up` with no setup {src:commands/tg-arch.md:46}.
- Writes: `{KEY}-design.md`, the state file update, review files `{KEY}-review-N-arch-rec.md` and `{KEY}-review-N-arch-design.md`, a session log, and an archive copy under `{output}` {src:commands/tg-arch.md:364-370} {src:commands/tg-arch.md:523-529} {src:commands/tg-arch.md:624} {src:commands/tg-arch.md:533-548}. The first line of the session log entry is the Grounding line {src:commands/tg-arch.md:92}.
- Search: `$TOLLGATE_HOME/scripts/search/tg-search ground` once before the design options (see "Grounding"), and `$TOLLGATE_HOME/scripts/search/tg-search reference` twice (medium stakes before the first review, high stakes in the systems pass) {src:commands/tg-arch.md:71} {src:commands/tg-arch.md:128} {src:commands/tg-arch.md:223}. The reference lookups search your own reference store. If it is missing or prints `not set up` or `no match`, the command says so in one line and carries on {src:commands/tg-arch.md:135} {src:commands/tg-arch.md:230}.
- Reviews: each independent review is one fresh Sonnet agent given only the review file path. There are exactly two; only you can raise that ceiling {src:commands/tg-arch.md:651} {src:commands/tg-arch.md:616}.
- Vault git: it never commits or pushes. It looks up the vault git mode with `$TOLLGATE_HOME/scripts/core/tg_vault_git`. Mode `none`: it skips git and lists the changed files. Mode `local`: it prints the add and commit lines, with message `{KEY}: design approved`, for you to run. Mode `remote`: it prints the add, commit and push lines {src:commands/tg-arch.md:585}. See [tg_vault_git](../scripts/core/tg_vault_git.md).

## Gate lines it must leave behind

Exact upper case, one `Status:` line per file, no dated approval line {src:commands/tg-arch.md:503} {src:commands/tg-arch.md:678}.

- Entry needs the spec line `Status: APPROVED` {src:commands/tg-arch.md:38} and the state line `Status: SPEC_APPROVED` {src:commands/tg-arch.md:37}.
- While drafting: design file `Status: DESIGN_COMPLETE` and state `Status: DESIGN_COMPLETE` {src:commands/tg-arch.md:366} {src:commands/tg-arch.md:524}.
- On your approval after the explain-back: design file and state both `Status: DESIGN_APPROVED`. It reads both files back before printing the starter prompt {src:commands/tg-arch.md:576-581}.

`/tg-dev` refuses to start unless both approved values hold {src:commands/tg-arch.md:579}. See `docs/gate-lines.md` for the line rules.

## Hooks that apply

- The arch gate hook runs the same two entry checks before this command starts. Only you can allow a one-time override, from a terminal; the command never writes an override file {src:commands/tg-arch.md:60}.
- The write guards, the patient-data scan and the status-citation check on markdown writes. The PHI pre-check also runs before each review dispatch {src:commands/tg-arch.md:650}.

## Example

Ticket `T-001`, spec approved. Type `/tg-arch T-001`. The command searches the index for background notes. You get two options, pick the one that merges on a named key, confirm the threat model, and confirm a plan of 3 blocks. After you explain back the approach, why it holds, and how the blocks run, the command sets `DESIGN_APPROVED` in the design and state files and prints the starter prompt for `/tg-dev T-001` {src:commands/tg-arch.md:577-578} {src:commands/tg-arch.md:598}.
