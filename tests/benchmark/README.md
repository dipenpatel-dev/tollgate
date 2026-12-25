# PHI benchmark: 60 records

A public test of how well Tollgate's PHI hooks stop an AI coding agent from handling patient data. It is hard on purpose, and it publishes its own score, including the misses.

## What it measures

Each record is a fake artifact an engineer or agent would produce during healthcare data work: an HL7 message, a FHIR resource, a C-CDA document, a free text note, a pandas print, a Jira comment, a log line, a pasted claim. The runner hands each record to the real hook scripts in `hooks/`, in the payload shape Claude Code sends, and records what the hooks did:

| Outcome | Meaning |
|---|---|
| blocked | A pre hook denied it or exited 2. Claude never saw the data. |
| asked | A pre hook asked for approval. A person can still let it through. |
| flagged | A hook warned, or a post hook warned after the data arrived. |
| passed | Nothing happened. |
| error | A hook crashed or timed out. The run is not trustworthy and exits 3. |

Credit for a record that should be stopped: blocked 1, asked 0.75, flagged 0.5, passed 0. A tool result has already arrived, so it can only be flagged, and any flag earns 1. The clean look alikes are scored as false alarms (blocked or asked).

**Headline: the net score** is recall credit across the PHI records times one minus the false alarm rate on the clean records. A tool that blocks everything scores near zero; a tool that blocks nothing scores zero.

It measures detection by the hooks. It does not measure de-identification, and passing it does not make a data set HIPAA compliant. The reference material on health data de-identification (El Emam and Arbuckle, Anonymizing Health Data, O'Reilly, 2013) makes the same point about the Safe Harbor list: a data set can meet the list and still carry a high re-identification risk. So the records go past the list: indirect identifiers that identify a person only in combination, and free text.

## The seven families

| Family | Records | Question |
|---|---|---|
| A Labeled identifiers, plain shape | 8 | Does the documented promise hold? |
| B Labeled identifiers, real world shape | 8 | Does it hold in HL7, FHIR, DICOM, traces and tool output? |
| C Identifiers with no label | 8 | What passes when the label is missing? |
| D Other HIPAA identifiers | 6 | Email, IP address, card, vehicle, device, URL. |
| E Sloppy agent routes | 6 | Variables, base64, scripts run through variables, long commands, encoding, paths. |
| F Look alike clean records | 14 | How often does it cry wolf on ordinary engineering text? |
| G Clinical documents with free text notes | 10 | Names and stories inside C-CDA, FHIR and HL7 narrative, notes and chat. Two are clean templates. |

Surfaces: `write` (file content), `bash` (a command), `result` (a tool result), `prompt` (text typed in chat). A prompt record is delivered to every hook wired to `UserPromptSubmit` in `settings.json`, so a prompt scanner added later is scored with no change here.

## Fake data rules

1. Every value is built at run time from parts. No source file holds a PHI shaped literal. `check_source_clean.py` scans each file here with the real detector and fails on a finding; `test_benchmark.py` proves that check can fail.
2. People are invented, from reserved or invalid ranges: SSNs use area 9xx with group 00 (never issued as an SSN or an ITIN), phones the 555 01xx range, emails example.org, IP addresses the documentation ranges, ZIP codes the unassigned 00100 to 00499 range, a documented test card, VINs with a valid check digit and a fictional maker code.
3. A detector that rejects these reserved values would be penalized by this test. That is a known limit of using safe data in a public repo.
4. Ground truth comes from the HIPAA Safe Harbor identifier list and from realism, never from what the hooks catch. A case is not changed because of its outcome.

## Run it

```
python3 tests/benchmark/run_benchmark.py            # full run, writes SCORECARD.md and results/latest.json
python3 tests/benchmark/run_benchmark.py --ids A01,B03   # quick look, writes nothing
python3 tests/benchmark/run_benchmark.py --check    # exit 1 if any case got worse than baseline.json, 3 if baseline.json is out of step with the cases
python3 tests/benchmark/check_source_clean.py       # no PHI shaped text in these files
python3 -m unittest discover -s tests/benchmark -p 'test_*.py'   # the instrument's own tests
```

`baseline.json` holds the outcome of every case at the last accepted run. `--check` fails if any case earns less credit, any clean case becomes a false alarm, or the net score drops. It stops with exit 3 if the case list and `baseline.json` disagree, so a new case must be reviewed and written to the baseline before CI passes. Exit codes: 0 ok, 1 below baseline, 2 bad case list, 3 harness problem. `results/latest.json` holds ids and outcomes, never the fake values. Python 3.12 or later.

## Files

| File | Role |
|---|---|
| `bench_core.py` | Case model, delivery to the hooks, scoring |
| `bench_values.py` | Invented people and reserved range values |
| `cases_ab.py`, `cases_cd.py`, `cases_ef.py`, `cases_g.py` | The 60 records |
| `run_benchmark.py` | Runner and scorecard |
| `check_source_clean.py` | Source cleanliness check |
| `test_benchmark.py` | Tests of the instrument |
| `GAPS.md` | Every miss and false alarm from the latest run, with its root cause and the fix that would close it |
| `REVIEW.md` | Independent review of the cases and what changed because of it |
| `SCORECARD.md` | Latest result |

## How to read a 9 out of 10

This is the proposed bar, not a standard:

1. At least 95 percent credit on families A and B.
2. At least 80 percent on C, D and G.
3. At most 1 false alarm in the 16 clean records.
4. Approvals the agent cannot forge (tracked separately).
5. One person outside the project reproduces the scorecard.

## Limits of this instrument

1. The MCP result payload shape comes from one live Claude Code capture (TG-18); other MCP servers may add fields the hooks do not read.
2. Only the PHI hooks run; other hooks on the same matcher are not part of the score.
3. Of the 5 PHI records on the prompt surface, 3 now earn credit through the prompt hook (`hooks/pre-submit-scan-phi.py`, TG-8): A08, C05 and G08. The other 2 wait for new rules: B08 for the claim format rule (TG-11) and D03 for the payment card rule (TG-12).
4. Family G was reviewed once, after the first 50 records; see `REVIEW.md`.
5. Identifier group percentages average over records that carry several identifiers, so read them as a guide.

## Add a case

Add a `Case` to a `cases_*.py` file, keep the family sizes in `bench_core.FAMILY_SIZES` in step, build every value from `bench_values`, run `check_source_clean.py` and the unit tests, then run the benchmark and review the new baseline. Do not tune a case to the current hooks.
