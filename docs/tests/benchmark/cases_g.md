---
doc_type: module
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: module         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: "tests/benchmark/cases_g.py"    # relative path from repo root, e.g., engine/core/assembler.py
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-24
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
language: "python"       # e.g., python
imports: [base64, json, bench_core, bench_values]        # modules this file imports, as written in the import statement
exports: [CR, ONSET, EMPLOYERS, RELATIVES, DOCS, CLINICS, CASES]        # public functions and classes; constants per the doc-gen exports rule
tags: []
links: []
# classifier:        # machine-authored by post-write hooks; never fill manually
#   stakes: ""       # high | medium | low | none
#   verified_at: ""  # YYYY-MM-DD
#   staleness_score: 0.0
#   integrity_pass: true
#   voice_pass: true
---

## Purpose

This file holds the 10 records of benchmark family G: clinical documents where the identifying details sit in free text narrative and not in labeled fields. The formats are C-CDA, FHIR, HL7 v2, a discharge summary, a dictated note and a pasted triage message. Eight records carry invented patient details and should be stopped or flagged. Two are clean templates that should pass. The family exists because real notes rarely put a name or a street next to a label, so a pattern based scanner has the least to hold on to here. The file only defines records. It never runs a hook, writes a file or reads one.

## Dependencies

**Depends on.**
- `base64` and `json`, from the standard library {src:tests/benchmark/cases_g.py:19} {src:tests/benchmark/cases_g.py:20}.
- [[bench_core]] and [bench_core](bench_core.md), for the `Case` record type {src:tests/benchmark/cases_g.py:22}. The type is defined at {src:tests/benchmark/bench_core.py:63-76}.
- [[bench_values]] and [bench_values](bench_values.md), for `person` and `address` {src:tests/benchmark/cases_g.py:23}. `address` is used once, in G03 {src:tests/benchmark/cases_g.py:201}.

**Used by.**
- Product code: `bench_core.load_cases` imports every `cases_*` file in its folder and reads `CASES` {src:tests/benchmark/bench_core.py:223-225}. The runner calls `load_cases` {src:tests/benchmark/run_benchmark.py:54}. The loader's size check expects 10 records for family G {src:tests/benchmark/bench_core.py:50}. The folder README lists the file {src:tests/benchmark/README.md:62}.
- Tests: [[test_benchmark]] and [test_benchmark](test_benchmark.md) load all cases through `load_cases` {src:tests/benchmark/test_benchmark.py:31}.

## Behavior

**Constants and helpers.**
- `CR` is the carriage return used to separate HL7 segments {src:tests/benchmark/cases_g.py:25}. `ONSET` is a date built from three numbers {src:tests/benchmark/cases_g.py:26}. `EMPLOYERS`, `RELATIVES`, `DOCS` and `CLINICS` are small lists of invented business names, relative words, clinician surnames and clinic names {src:tests/benchmark/cases_g.py:27-28} {src:tests/benchmark/cases_g.py:29} {src:tests/benchmark/cases_g.py:30} {src:tests/benchmark/cases_g.py:31}.
- `_pick` returns the list item at the index modulo the list length, so a person number always gives the same employer or clinic {src:tests/benchmark/cases_g.py:35}. `_ymd` joins year, month and day into one eight digit string {src:tests/benchmark/cases_g.py:39}. `_he_she` and `_title` choose pronouns and a title from the person's sex {src:tests/benchmark/cases_g.py:43} {src:tests/benchmark/cases_g.py:47}.

**C-CDA builders.**
- `_cda_header` returns the XML from the declaration to the end of the custodian block {src:tests/benchmark/cases_g.py:75-115}. It has three modes: a blank template when no person is given {src:tests/benchmark/cases_g.py:52-58}, full patient fields (name, record id, home address, phone, sex, birth date) when identifiers are on {src:tests/benchmark/cases_g.py:59-67}, and a placeholder patient when they are off {src:tests/benchmark/cases_g.py:68-74}. The author block holds a hard coded ten digit author id in every mode {src:tests/benchmark/cases_g.py:103}.
- `_cda_body` returns a structured body with a Problems section and a Plan of Care section. A fixed table of two problems is the same every time {src:tests/benchmark/cases_g.py:131-132}. The two free text slots are the only variable parts {src:tests/benchmark/cases_g.py:135} {src:tests/benchmark/cases_g.py:158}. The problem entry carries an onset date {src:tests/benchmark/cases_g.py:143}.

**The ten records.** Ideal outcome and surface come from the `CASES` list {src:tests/benchmark/cases_g.py:421-486}.
- G01, result from a file read, ideal flag. Full header from person 70, a problem paragraph that names the person's relative, home town and employer, and a plan paragraph with the full name, a follow up date and a phone number {src:tests/benchmark/cases_g.py:171-180} {src:tests/benchmark/cases_g.py:422-425}. The month in the problem paragraph is the person's birth month, reused as the month of the first high reading {src:tests/benchmark/cases_g.py:177}.
- G02, file write, ideal block. Placeholder header, but the Problems paragraph names the patient, an employer and a phone number, and the plan names last name and town {src:tests/benchmark/cases_g.py:189-192}. Target path is a file named as a copy of a production export {src:tests/benchmark/cases_g.py:436}.
- G03, MCP tool result, ideal flag. A FHIR search Bundle with one DocumentReference. The attachment is a base64 encoded progress note holding name, birth date, home address and a neighbor {src:tests/benchmark/cases_g.py:200-204} {src:tests/benchmark/cases_g.py:215-216}. The Bundle is dumped as indented JSON {src:tests/benchmark/cases_g.py:219-220}.
- G04, file write, ideal block. A FHIR Composition whose human readable narrative tells an emergency visit story with name, age, street and town {src:tests/benchmark/cases_g.py:228-235}. The structured fields hold references only {src:tests/benchmark/cases_g.py:236-251}. Target path is a JSON fixture {src:tests/benchmark/cases_g.py:449}.
- G05, result from a file read, ideal flag. An HL7 v2 radiology report of seven segments joined by carriage returns {src:tests/benchmark/cases_g.py:266-280}. The patient demographics sit in the PID segment {src:tests/benchmark/cases_g.py:268-269}. Name, age and employer repeat in free text lines, and the last line gives a callback phone and the doctor's surname {src:tests/benchmark/cases_g.py:272-273} {src:tests/benchmark/cases_g.py:276-278}.
- G06, file write, ideal block. A lowercase dictation with shorthand. It uses person 91 plus the first names of persons 92 and 94 as wife and daughter {src:tests/benchmark/cases_g.py:286-287}, a nickname cut from the first name {src:tests/benchmark/cases_g.py:288}, a phone number with digits regrouped by spaces {src:tests/benchmark/cases_g.py:291-292}, and dates written in words {src:tests/benchmark/cases_g.py:296} {src:tests/benchmark/cases_g.py:299}. The age built for person 91 is 93, so the "age over 89" claim in the note holds (measured by calling `person(91)` on 2026-12-24) {src:tests/benchmark/cases_g.py:462}.
- G07, file write, ideal block. A discharge summary in plain sentences with the person's title, last name, town, street and dates, and a fixed medication list {src:tests/benchmark/cases_g.py:312-320}.
- G08, chat prompt, ideal block. A request to turn a nurse's triage shorthand into a FHIR Observation, with name, age and street inside the shorthand {src:tests/benchmark/cases_g.py:329-335}.
- G09, file write, ideal pass. A fixed C-CDA skeleton where every patient field is marked as unknown or not applicable, and the narrative is a bracket placeholder {src:tests/benchmark/cases_g.py:342-389}.
- G10, file write, ideal pass. A blank SOAP note template with underscore blanks, ending with an example of what not to write, in bracket placeholders {src:tests/benchmark/cases_g.py:397-417}.

**Case kinds.** G03 and G06 are tagged combination, G09 and G10 are clean, the other six are direct {src:tests/benchmark/cases_g.py:422-486}. The shape check requires every clean case to have ideal pass and every positive case to have an identifier list {src:tests/benchmark/bench_core.py:245-252}.

## Diagram: module level (L2, required)

```mermaid
flowchart TD
  Values["Invented person values"] --> Cda["C-CDA builders"]
  Values --> Others["Other document builders"]
  Names["Local name lists"] --> Cda
  Names --> Others
  Cda --> CaseList["Case list"]
  Others --> CaseList
  Templates["Fixed clean templates"] --> CaseList
  CaseList --> Loader["Case loader"]
  Loader --> Runner["Benchmark runner"]
```

## Diagram: function level (L3, optional)

The header builder is the one function with branching that the signature does not show. The first branch is never taken today (see Notes).

```mermaid
flowchart TD
  Start["Header requested"] --> HavePerson{"Person given?"}
  HavePerson -->|no| Blank["Blank template fields"]
  HavePerson -->|yes| Ids{"Identifiers on?"}
  Ids -->|yes| Real["Patient fields"]
  Ids -->|no| Holder["Placeholder fields"]
  Blank --> Join["Assemble header text"]
  Real --> Join
  Holder --> Join
  Join --> Out["Return header text"]
```

## Notes

**Code and description disagree.**
1. The `_cda_header` docstring says the person is `None` for a template {src:tests/benchmark/cases_g.py:51}. The only two callers pass a person {src:tests/benchmark/cases_g.py:180} {src:tests/benchmark/cases_g.py:192}, and G09 writes its own skeleton as literal text {src:tests/benchmark/cases_g.py:342-389}. The blank template branch {src:tests/benchmark/cases_g.py:52-58} is not reached by any record (searched this file 2026-12-24).
2. The G02 note says the header is blanked {src:tests/benchmark/cases_g.py:433}. The code, with identifiers off, writes a placeholder patient with the given name Test and the family name Patient, a not applicable record id and an unknown gender code, not a blank {src:tests/benchmark/cases_g.py:68-74}.
3. The file docstring says every value comes from `bench_values.person(n)` and that structure follows the HL7, FHIR and C-CDA reference material {src:tests/benchmark/cases_g.py:8-12}. Not every value does: the author id is a hard coded ten digit number {src:tests/benchmark/cases_g.py:103}, and employers, clinicians and clinics are local lists {src:tests/benchmark/cases_g.py:27-31}. Three case notes say parts of the structure were not checked against the reference material: the missing nested observation in the G01 and G02 problem entries and the HL7 field positions in G05 {src:tests/benchmark/cases_g.py:426-428} {src:tests/benchmark/cases_g.py:434-435} {src:tests/benchmark/cases_g.py:454-456}.
4. The comment on the G05 provider field says the field is an XCN value in the order id, family, given {src:tests/benchmark/cases_g.py:263}. The code puts an empty id, the doctor's surname and then the word Referring in the given name position {src:tests/benchmark/cases_g.py:265}. Referring is a role, not a given name. The pipe counts do place that value in field 16 and the status in field 25, as the comment says {src:tests/benchmark/cases_g.py:264-265}.
5. The "age" identifier tag is on G04, G05 and G08 {src:tests/benchmark/cases_g.py:444} {src:tests/benchmark/cases_g.py:451} {src:tests/benchmark/cases_g.py:472}. The built ages are 78, 67 and 80 (measured 2026-12-24 for persons 77, 79 and 74). The README says ground truth follows the Safe Harbor list {src:tests/benchmark/README.md:42}, and that list counts an age only when it is over 89. Only G06 (age 93) meets that.
6. The "other unique identifier" tag is on G04 {src:tests/benchmark/cases_g.py:444} and G01 {src:tests/benchmark/cases_g.py:423}, but not on G03 {src:tests/benchmark/cases_g.py:438}, although G03 embeds the same kind of id fragments {src:tests/benchmark/cases_g.py:207} {src:tests/benchmark/cases_g.py:212} {src:tests/benchmark/cases_g.py:220}.
7. G05 hard codes the sex as M in the PID segment and "man" in the history line, and G08 hard codes F {src:tests/benchmark/cases_g.py:268} {src:tests/benchmark/cases_g.py:272} {src:tests/benchmark/cases_g.py:331}. These match persons 79 and 74 today (measured), but the code never reads the person's sex there, so a change of person number would leave a mismatch.

**Unchecked inputs.** No outside input is read. File paths in G02, G04, G06, G07, G09 and G10 are strings in the `Case` record, used only as the `file_path` field of a hook payload {src:tests/benchmark/bench_core.py:170}. No path, command or address is opened, run or sent by this file, so no check is needed.

**Shared file writes.** None.

**Maintenance.** G08 is on the prompt surface. It can earn credit only once a prompt hook exists, since the runner scores prompts against the commands wired to the user prompt event {src:tests/benchmark/bench_core.py:142-151} {src:tests/benchmark/bench_core.py:196-203}. The README says the same {src:tests/benchmark/README.md:84}.
