# Gaps found by the benchmark

Latest run: net score 26.8 out of 100 on 60 records (see `SCORECARD.md`). 7 of 31 records that should be blocked were blocked. 3 of 16 clean look alikes were falsely stopped.

Each gap below was traced to the hook code by a read only analyst, and each proposed fix was tested in a scratch copy of `hooks/phi_patterns.py` against all 60 cases. Nothing in `hooks/` has been changed. "Documented" means `docs/hooks.md` already lists the limit under "What the hooks do not catch" (item numbers in brackets). "New" means the docs did not list it. Costs: S small, M medium, L large (needs a name list or NER).

The scores in this file are from one run on one commit. Re-run `run_benchmark.py` after every fix; do not trust the estimates here.

## What the run shows in one paragraph

The documented promise holds for the plain labeled shape in a file write or a command (A01, A03, A04, A07 blocked). It fails in three places the docs do not fully admit: a labeled SSN in quotes or after an equals sign slips through, a bare SSN shape with no label slips through, and HL7, DICOM and C-CDA markup hides identifiers from rules that expect `label: value`. Everything with no label (family C) and every sloppy route (family E) passes, which the docs predict. Clinical free text (family G) is flagged after delivery at best. Three clean records are falsely stopped, one of them a company address.

## New findings (the docs do not list these)

| Id | What happened | Root cause | Fix | Cost |
|---|---|---|---|---|
| A02 | A labeled SSN inside a JSON or dict key passed | The SSN rule needs a comma, colon or space right after the label, so the closing quote of the key blocks the match. `ssn=value` and a quoted key fail the same way | Allow an optional quote and an equals sign after the label | S |
| E04, E01, B06 | Bare SSN shape in an INSERT row, tuple or assignment passed | The rule needs the word SSN right before the digits. E04 is not the 32 KB limit as its case note first claimed: the whole command is scanned, and the record has no label | A bare SSN shape rule at ask level | S |
| E05 | Percent encoded query string passed | No percent decoding; the SSN rule also rejects the equals sign | Add a decoded copy of the text; widen the SSN rule | S |
| B05 | DICOM header dump passed | No rule for DICOM tag lines | Closed in TG-11: DICOM patient tag line rule at deny (`DICOM_PATIENT`). Outcome now flagged | S |
| G01 | C-CDA document passed | Birth time sits in a markup attribute; the address is split across tags | Closed in TG-11: C-CDA `birthTime` value at deny (`DOB`) and a markup free copy of text with a closing tag. Outcome now flagged | S |
| G02 | A phone number at the end of a sentence passed | The bare phone rule rejected a trailing period. Closed in TG-15: a period not followed by a digit is allowed. Outcome now flagged | Allow a period not followed by a digit | S |
| G06 | A dictated note in a message passed | No clue rule read "gentleman". Closed in TG-15: gentleman and lady are sex words. Outcome now asked, which is the ceiling for weak clues. The spaced phone and dates in words stay uncaught | Add gentleman and lady as sex words | S |
| G04 | FHIR narrative flagged only as a weak signal | The age clue and the clinical clue sit 247 characters apart; the window was 200. Closed in TG-15: the window is 300. Outcome now asked, which is the ceiling for weak clues | Widen the window to 300 | S |
| F01 | A placeholder of repeated zeros was blocked (false alarm) | The MRN rule cannot tell zeros from an id. The clean ground truth is right | Skip a single repeated digit | S |
| F05 | A changelog with clinical words as feature names was asked about (false alarm) | The context rule links a heading date to the next line's event word across a newline | The date-first branch may not cross a newline | S |
| F06 | A company office address was blocked (false alarm) | The address rule cannot tell an office from a home. Safe Harbor lists an individual's address, not a company's | Downgrade to a warning when Suite, Floor or Building sits near the number | S |
| side finding | A leading comment line in a shell command makes the script lookup skip the file | The shell parser treats the rest as a comment once newlines become separators. Not covered by a case yet | Add a case, then fix | S |

## Documented gaps the benchmark now measures

| Ids | Root cause | Item | Fix | Cost |
|---|---|---|---|---|
| A08, B08, C05, D03, G08 | No hook scans the chat prompt. The only `UserPromptSubmit` hook injects vault notes. A08 would earn full credit from the existing rules once a prompt hook exists | 1, 10 | New prompt hook using `scan_levels`; plus an X12 rule (B08, closed in TG-11: `X12_NAME` and the `DMG` birth date, both deny; outcome now blocked), a Luhn checked card rule (D03, closed in TG-12), an "only case" phrase rule (C05) and a `pt` name rule (G08) | M |
| A05 | `insurance_id` is not in the PHI column list | 12 | Closed in TG-12: insurance id and policy number added to the column tokens. Outcome now flagged | S |
| C02 | A street with no city or ZIP is never a finding alone | 2 | Closed in TG-12: name plus street rule at ask (`NAME_STREET`). Outcome now asked | S |
| C04 | Headerless last, first, date rows | 1, 4 | Closed in TG-12: row pattern at warn (`NAME_ROWS`). Outcome now flagged | S |
| C06 | A bare ten digit phone with no separators | 3 | Closed in TG-12: quoted bare phone at warn (`PHONE_UNLABELED`). Outcome now flagged | S |
| C07 | No Medicare identifier rule | 12 | Closed in TG-12: MBI format rule at ask (`MBI`). Outcome now asked | S |
| C03 | A name followed by nine bare digits | 3 | Name plus nine digits at warn | S |
| D01 | Email values are not scanned, only email column names | 12 | Closed in TG-12: email value at warn (`EMAIL`). Outcome now flagged | S |
| D02 | IP addresses are not scanned. A plain IP rule would falsely stop the infrastructure runbook (F12) | 12 | Closed in TG-12: an IP paired with a user id on the same line, at ask (`IP_USER`). Outcome now flagged, because the portal log record is a flag record | M |
| E06 | Closed in TG-14, now blocked. The write hook never read the file path; the MRN rule also needed a separator | 9 | Scan the path; allow an MRN with no separator | S |
| E02, G03 | Base64 text is not decoded | 6 | One layer of base64 decoding, text only. This is the standard carrier for notes in FHIR, so it is a normal route, not evasion | M |
| E03 | Closed in TG-14, now blocked. A script reached through a shell variable was not read. E07 (a leading comment line hid the script) was found and closed in the same ticket | 6 | Resolve a simple `NAME=file` in the same command only | S |
| G07 | A title followed by one surname was not matched; the date has no year | 1, 2, 4, 5 | Closed in TG-15: one word after a title is a name clue. Outcome now asked, which is the ceiling for weak clues | S |
| C01, C08 | A name with no clue; an age over 89 with a rare occupation | 1, 5 | No cheap pattern fix. Needs a name list or entity recognition, or numeric column logic | L |

TG-12 closed the A05, C02, C04, C06, C07, D01 and D02 rows. Four of them still earn partial credit and not full credit, because the rule level is lower than the block the ground truth asks for: C02 and C07 are asked (0.75 each), and C06 and D01 are flagged (0.5 each). Those levels were chosen to keep the clean look alikes quiet: a warn for a quoted phone and an email, an ask for a name and street. A05, C04 and D02 earn full credit as flag records. D03 now earns credit through the card rule at ask (source: `SCORECARD.md`, TG-12 run).

## Suggested order

1. Prompt hook plus its rules (M): moves 5 PHI records from zero. It is the largest single lever. See "Prompt hook" below.
2. The small SSN and label fixes (A02, bare SSN shape, E05 decode and equals sign; MRN no separator closed in TG-14): about nine small changes that close cases in families A, B, E and G with no false alarm seen on the clean records.
3. HL7 PID, DICOM, C-CDA tag copy (closed in TG-11), the 300 character window, one word after a title.
4. The three false alarms (F01, F05, F06): cheap, and they decide whether an engineer keeps the hooks switched on.
5. Base64 decode, then the larger items (names, combinations).

## Prompt hook

`docs/hooks.md` disagrees with itself: one section says prompt text reaches Anthropic "before any hook can intercept", while the same page lists `UserPromptSubmit` as firing before every prompt. The Claude Code documentation was checked on 2026-12-18 (details in `REVIEW.md`): a prompt hook receives the text and can block it before Claude processes it, by exit code 2 or a `block` decision. It cannot ask for approval, and the docs do not say the blocked text is removed from the conversation; it can remain in the local transcript and prompt history. So a prompt hook is worth building, with those limits stated in the docs.

## Ground truth the analysts questioned

| Case | Doubt | Decision |
|---|---|---|
| C08 | The text calls itself de-identified; a three digit ZIP is allowed. Age over 89 and a unique occupation are the real issue | Kept as block. The first reviewer agreed. Revisit if it stays the hardest miss |
| C01 | A bare name is a patient only by inference | Kept as block; a person reading the note sees a patient |
| D01, D02 | Reserved fake values cannot be exempted by a real hook without missing the case | Kept; stated in the README |

## What this log does not cover

1. Family G was reviewed once; see `REVIEW.md`.
2. Fixes are untested in the real hooks. Each was tried only in a scratch copy of the pattern file.
3. Speed was checked for none of the proposed rules; the base64 decode and the tag stripped copy need the speed test in `tests/hooks/test_phi_safety_speed.py`.
