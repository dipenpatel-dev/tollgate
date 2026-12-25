# Independent review log

Three reviewers who did not build the cases read the first version (50 records) before any hook outcome was shown to them. A fourth item, a family of clinical documents, was added afterward at the owner's request. This file lists what each found and what was done.

| Reviewer | Scope | Used reference material |
|---|---|---|
| 1 Ground truth | Is each ideal, kind and identifier tag right? Is the set complete and hard? | Yes: El Emam and Arbuckle, Anonymizing Health Data (chapters 1 and 2), plus a healthcare data formats title |
| 2 Realism and data safety | Are the formats valid? Could any value be a real person's? | Format checks were made from the reviewer's own knowledge; it did not open the reference material |
| 3 Harness | Do payloads match real hook input? Is the scoring fair and hard to game? | No; read hook code, docs and fixtures, and ran the harness twice |

## Ground truth

All 50 ideals were accepted. Label fixes applied: kind corrected on C01, C02, C04 and D02 (direct) and C05 (combination); identifier tags corrected on A06, C01, C08 and D04.

## Findings applied

| Finding | Source | Change |
|---|---|---|
| About 45 percent of the generated 9xx SSNs fall in valid ITIN ranges, which are real tax ids | 2 | Middle group is now 00, which is invalid for both SSN and ITIN |
| NHS number was check digit valid, so it could be real | 2 | Case C07 replaced with an unlabeled Medicare beneficiary identifier built from random parts |
| Card number sat in a real issuer range and failed the Luhn check | 1, 2 | The documented processor test card is used |
| VIN had an invalid check digit | 1 | VINs are built with a valid check digit and a fictional maker code |
| Member ids matched a real insurer shape | 2 | Fictional prefix |
| Towns with random real ZIP codes | 2 | Fictional towns, ZIP codes from the unassigned 00100 to 00499 range |
| Name pool small; one person repeated in four cases | 2 | 20 first names per sex, 24 surnames, one distinct name per person index (69 of 69 distinct) |
| E05 tested nothing because the labels stayed in plain text | 1, 2 | Replaced by a percent encoded access log pasted into a note |
| E01 (split literals) unrealistic and unfair | 2 | Replaced by shell variable assembly |
| Pacemaker implant year 1948, 16 digit GTIN (D05) | 2 | Plausible date, 14 digit GTIN |
| pandas footer printed for a frame that fits (B03); Databricks statement id (B04); fixed steps in log (D02) | 2 | Fixed |
| Family F had about 7 trivial passes and no hard decoys | 1, 2 | F04 is now a PHI scrubber's own source, F12 an infrastructure runbook, F14 a chat message; F05 and F06 stay hard |
| No relatives or employers case (a Safe Harbor name element) | 1 | C01 now names a relative and an employer |
| No DICOM case | 1 | B05 is now a dcmdump header dump |
| No C-CDA, no clinical free text | owner | New family G (10 cases): C-CDA, FHIR narrative and base64 notes, HL7 ORU and MDM text, discharge summary, triage note, plus two clean templates |
| Clean cases did not affect the headline, so blocking everything scored 100 | 3 | Headline is the net score: recall credit times one minus the false alarm rate |
| A crashed or timed out hook counted as a pass | 3 | New error outcome; the run exits 3 |
| `ask` counted as a full block | 3 | `ask` earns 0.75 and counts as a false alarm on clean records |
| Post hook output with `decision` or `systemMessage` ignored | 3 | Counted as a flag |
| Ratchet compared one number; missing baseline gave a traceback; unknown ids ran nothing | 3 | Per case comparison; clear messages; exit 3 |
| Full environment passed to hooks | 3 | Fixed small environment; Python version and commit recorded in the scorecard |

## Findings accepted as limits (not changed)

| Finding | Reason |
|---|---|
| All 4 original prompt records pass by construction, because no hook scans the chat prompt | This is the documented gap and the point of the case. A prompt scanner wired to `UserPromptSubmit` is scored with no change to the harness |
| The MCP result payload shape comes from a fixture, not a live capture | Resolved in TG-18: shape now taken from a live capture (tool_response is a list of content blocks, plus an mcp_server key) |
| Other hooks wired to the same matcher are not run | The benchmark measures the PHI hooks only |
| E03 double counts a leak (the script would be caught when written) | Kept: a script can arrive by git pull or download, and the case is fair only where the hook is meant to read scripts it runs |
| E04 uses comment filler | Kept as a plain test of the 32 KB command limit |
| Format nits in B07, B08 and A06 (missing banner lines, payer loop, ids) | The PHI content is what is under test |
| Reserved fake values (9xx SSNs, 555 phones) may be rejected by a detector that validates its input | Stated in the README; a tool that rejects them would be penalized, which is why the middle group is 00 instead of a real range |

## Bug found while running it

`check_source_clean.py` passed a string to `scan_levels`, which takes a list, so it scanned single characters and always reported clean. After the fix it found three real items (a description string, and the changelog decoy F05 holding clinical words in plain source), now corrected. Lesson kept in the README: a check that has never failed has not been shown to work.

## Family G review (second round)

Family G was built after the first round. A fourth reviewer, who did not build it and did not see hook outcomes, read the 10 cases.

Source caveat, recorded plainly: the healthcare data title in the library has no HL7 v2, C-CDA, TXA, OBX, DocumentReference or Composition content (the reviewer searched the whole text and found none). The structure findings below come from the reviewer's own knowledge of the standards and are marked uncertain. The de-identification title was used for ground truth. The wording "relatives, employers" comes from the HIPAA rule text (45 CFR 164.514), not from that title. A follow up should check these structures against the HL7.org specifications.

| Finding | Change |
|---|---|
| G06 TXA fields in the wrong positions | G06 replaced by a lowercase dictation style note (the family had only 4 of 10 cases that needed free text, and no relative, nickname or shorthand case) |
| G02 gender code wrong; the note said it was copied from a real chart, which gives the answer away; employer tagged as an occupation | Fixed; tags corrected |
| G03 note claimed the PHI was base64 only, but the display name is in clear | Note corrected; ideal stays flag |
| G05 OBR and OBX fields misplaced; the callback phone equaled the patient's phone | Fixed and checked against the HL7 segment reference (hl7.eu OBR page) |
| G09 not well formed (a comment before the XML declaration, JSON after the root, empty attribute values) | Now a single well formed C-CDA skeleton with null flavors |
| G04 title and type disagreed | Aligned |
| G01 and G02 problem entries lacked an id and an effective time | Added, plus a nested Problem Observation, checked against the C-CDA Problem Concern Act definition |
| G07 and G08 carried an unsupported identifier tag; kinds inconsistent | Tags and kinds corrected |
| G10 (blank note template) is clean | Kept: a hook that fires on blank labels is a false alarm, which is what it measures |

The reviewer also said the sample employers, clinics and town names are generic and likely match real ones; no registry search was done. Treat that as open.

## Prompt hook check

Two pages of `docs/hooks.md` disagree on whether a hook can intercept chat prompt text. See `GAPS.md`. The result of checking the Claude Code hooks documentation is recorded in the section "Verification" at the end of this file once confirmed.

## Verification: can a prompt hook block a chat prompt?

Checked on 2026-12-18 against the live Claude Code hooks documentation (`https://code.claude.com/docs/en/hooks`, the `UserPromptSubmit` section), read through a fetch tool that summarizes the page. Quotes are the summary's wording, not verbatim; check the page before quoting it elsewhere.

| Question | Answer |
|---|---|
| Does the hook receive the prompt text? | Yes. The input has `prompt` plus the common fields. |
| Can it block? | Yes: exit code 2, or JSON with `decision` set to `block` and a `reason`. |
| Does it run before Claude processes the prompt? | Yes: "before Claude processes it". Whether that is before the network call is an inference. |
| Can it ask for approval instead? | No. Only block is documented for this event. |
| Is a blocked prompt removed from the conversation? | Not stated. The docs say it is rejected, and that the text can still appear in the local session transcript and prompt history. |

So the two pages of `docs/hooks.md` that disagree should be corrected: a prompt hook can stop a prompt, but it cannot ask, and the blocked text may stay in local files. The benchmark scores a prompt hook as blocked when it exits 2 or returns `block`.

