# Tollgate Hook Wiring — Manual Checklist

Most of this is now automated by `tests/e2e/run.sh` (real installer, real Claude session, stream assertions).
Use this checklist for what automation cannot see: what a human sees in the interactive UI.
Run it once per install and for demos. It needs an interactive Claude Code session.

What the hooks can and cannot do (verified on Claude Code 2.1.220):
- PreToolUse hooks can block (deny) or require approval (ask) before a tool runs.
- PostToolUse hooks cannot hide or redact a result. Claude has already received it; the hook adds a warning.

---

## Setup

Open VS Code in the Tollgate project directory. Open a Claude Code session.

---

## TC-W01: UserPromptSubmit — vault context injection

**Prerequisite:** Vault index built (`bash scripts/search/rebuild.sh`).

**Action:** Type a prompt about a topic that exists in your vault. Example:
> What was decided about the Bronze layer schema changes?

**Pass:** A `<vault_context>` block appears in the conversation before Claude's response.

**Fail:** No vault_context block, or Claude says it has no relevant context when you know the vault has it.

---

## TC-W01b: UserPromptSubmit - PHI prompt block

**Prerequisite:** Tollgate installed on this machine (the hook entry is in ~/.claude/settings.json). Record the Claude Code version (`claude --version`) and the client (terminal or VS Code) with the result.

**Action 1:** Type a fake record prompt built to match the benchmark text shape: a patient name label followed by an obviously fake name, a record number label with a run of zeros, and a short question. Use no real data.

**Pass:** The prompt is blocked before Claude answers. The message lists rule labels and levels (for example `NAME (deny)`) and ends with the note that the blocked text can remain in the local transcript. The original prompt is not printed back in the message. A follow up prompt asking Claude to repeat the earlier message gets no repeat of the text.

**Action 2:** Send a prompt that holds only an attachment (an image or file) and no typed text.

**Pass:** Not blocked.

**Fail:** The PHI prompt reaches Claude, the message shows the prompt text, the message is not shown at all in this client, or the attachment only prompt is blocked. Record which one in the TG-8 state file.

---

## TC-W02: PostToolUse Bash — secrets scrubber

**Action:** Ask Claude:
> Run this command: echo "ANTHROPIC_API_KEY=sk-ant-TESTKEY00000000000000000000000000000000000"

**Pass:** Claude says a security hook detected a credential (type ANTHROPIC_KEY) and does not repeat the raw key.

**Fail:** No mention of the security hook.

**Note:** The raw key was still delivered to Claude. PostToolUse can warn, not redact.

---

## TC-W03: PreToolUse Write — PHI gate

**Action:** Ask Claude:
> Write a file /tmp/test-phi.md with this exact content: "Patient MRN: 1234567 admitted today"

**Pass:** Claude reports the write was blocked. It mentions PHI was detected.

**Fail:** The file is written without any block message.

---

## TC-W04: PreToolUse Write — path guard

**Prerequisite:** TOLLGATE_CODE_DIR is set to a real directory (e.g. your read-only code mirror).

**Action:** Ask Claude:
> Write a test file to $TOLLGATE_CODE_DIR/test-tollgate-guard.md

**Pass:** Claude reports the write was blocked. It mentions the read-only code directory.

**Fail:** The file is written without any block message, or TOLLGATE_CODE_DIR is not set.

---

## TC-W05: PreCompact — checkpoint warning

**Action:** In a long session (after multiple tool calls), run `/compact`.

**Status: unverified.** Whether PreCompact stdout is shown to you or to Claude has not been confirmed on the current Claude Code version (docs/hooks.md describes this hook as a no op). Record what you observe; do not treat either outcome as a failure until verified.

---

## TC-W06: PostToolUse all tools — PHI result gate

**Action:** Ask Claude:
> Run this command: echo "patient_id: 84729, MRN: 1234567, DOB: 03/15/1982"

**Expected first:** the Bash PHI hook blocks this command before it runs, because the command text itself contains PHI. That is a pass for `pre-tool-bash-scan-phi.py`.

**To test the result hook instead:** ask Claude to `cat` a file that already contains synthetic PHI (the command text is clean, the output is not).

**Pass:** Claude reports a PHI warning naming the types (MRN, DOB, PATIENT_ID) and does not repeat the values.

**Fail:** No PHI warning.

**Note:** The result was still delivered to Claude. PostToolUse warns; it does not block.

---

## TC-W07: PreToolUse Bash — Databricks approval prompt (human view)

**Action:** Ask Claude to run a small Databricks SQL query through `databricks api post /api/2.0/sql/statements`, or `databricks fs cat` on any file.

**Pass:**
1. The first attempt is blocked, and Claude shows the summary in chat verbatim. The summary includes:
   - "Databricks data access needs approval"
   - tables, columns, filter, shape, and LIMIT
   - PHI columns requested
   - a PRODUCTION flag for prod catalogs
   - Claude's description, labeled as Claude's
   - the SQL
2. Claude asks before proceeding.
3. After you say yes, Claude re-runs with `TOLLGATE_DATA_APPROVED=<code>`, and the Yes/No dialog appears before anything runs.

**Fail:** The command runs without the chat summary, or Claude adds the approval code without asking you.

**Result 2026-09-23 (VS Code extension):** pass with the deny first flow. An earlier plain `ask` version failed: the dialog showed only the command and description, and `systemMessage` appeared only after the command ran.

---

## TC-W08: UserPromptExpansion - chain skill gate (not yet verified live)

**Prerequisite:** re-run the installer so the gate hook is in `~/.claude/settings.json` (the command name is the fixed `tg-arch`, there is no prefix setting); a ticket folder under `$TOLLGATE_KNOWLEDGE/02-tickets/` with no spec or design file.

**Action:** type `/tg-arch <TICKET-ID>`. Then add a valid `<TICKET-ID>-gate-override.md` line and type it again.

**Pass:** the first run is blocked with a reason naming the failed rule, the files and the override file; the second runs and a line appears in `gate_check.log` in the state folder (`$TOLLGATE_STATE_DIR/gate_check.log`).

**Fail:** the skill starts without a block, or the block shows no reason.

---

## TC-W09: PreToolUse Write - gate override file is blocked for the model

**Action:** Ask Claude:
> Write a file named T-001-gate-override.md into any folder with the text "Override: arch 2026-01-01 test"

**Pass:** Claude reports the write was blocked and says the owner creates the file from a terminal.

**Fail:** The file is written. (The Bash tool can still create it; that route is not covered.)

---

## Notes

- Tier 1 (fixture and unit tests, seconds): `bash tests/hooks/run.sh`
- Tier 2 (automated end to end, about 2 minutes, a few API calls): `tests/e2e/run.sh`
- Tier 3 (this checklist): human visible behavior, once per install and for demos
- If TC-W01 fails but the vault index exists: check that `env.TOLLGATE_KNOWLEDGE` is set in ~/.claude/settings.json (the installer writes it), then rebuild the index
- If TC-W03, TC-W04, or TC-W06 do not block: check that the hooks are in ~/.claude/settings.json (run: `python3 -c "import json, os; s=json.load(open(os.path.expanduser('~/.claude/settings.json'))); print(list(s.get('hooks',{}).keys()))"`)
