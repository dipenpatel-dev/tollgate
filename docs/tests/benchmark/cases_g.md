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
- [[bench_values]] and [bench_values](bench_values.md), for `person` and `address` {src:tests/benchmark/cases_g.py:23}. `address` is used once, in G03 {src:tests/benchmark/cases_g.py:216}.

**Used by.**
- Product code: `bench_core.load_cases` imports every `cases_*` file in its folder and reads `CASES` {src:tests/benchmark/bench_core.py:223-225}. The runner calls `load_cases` {src:tests/benchmark/run_benchmark.py:58}. The loader's size check expects 10 records for family G {src:tests/benchmark/bench_core.py:50}. The folder README lists the file {src:tests/benchmark/README.md:62}.
- Tests: [[test_benchmark]] and [test_benchmark](test_benchmark.md) load all cases through `load_cases` {src:tests/benchmark/test_benchmark.py:36}.

## Behavior

**Constants and helpers.**
- `CR` is the carriage return used to separate HL7 segments {src:tests/benchmark/cases_g.py:25}. `ONSET` is a date built from three numbers {src:tests/benchmark/cases_g.py:26}. `EMPLOYERS`, `RELATIVES`, `DOCS` and `CLINICS` are small lists of invented business names, relative words, clinician surnames and clinic names {src:tests/benchmark/cases_g.py:27-28} {src:tests/benchmark/cases_g.py:29} {src:tests/benchmark/cases_g.py:30} {src:tests/benchmark/cases_g.py:31}.
- `_pick` returns the list item at the index modulo the list length, so a person number always gives the same employer or clinic {src:tests/benchmark/cases_g.py:35}. `_ymd` joins year, month and day into one eight digit string {src:tests/benchmark/cases_g.py:39}. `_he_she` and `_title` choose pronouns and a title from the person's sex {src:tests/benchmark/cases_g.py:43} {src:tests/benchmark/cases_g.py:47}.

**C-CDA builders.**
- `_cda_header` returns the XML from the declaration to the end of the custodian block {src:tests/benchmark/cases_g.py:75-119}. It has three modes: a blank template when no person is given {src:tests/benchmark/cases_g.py:52-58}, full patient fields (name, record id, home address, phone, sex, birth date) when identifiers are on {src:tests/benchmark/cases_g.py:59-67}, and a placeholder patient when they are off {src:tests/benchmark/cases_g.py:68-74}.
- The header marks the document as a C-CDA progress note: the general header template id, the progress note template id, the document code 11506-3 and the title "Progress Note" {src:tests/benchmark/cases_g.py:80-81} {src:tests/benchmark/cases_g.py:83-84}. It declares the `xsi` namespace, which the problem value below needs {src:tests/benchmark/cases_g.py:77}.
- The author block holds a hard coded ten digit author id in every mode, then an unknown address and an unknown phone, then the author name {src:tests/benchmark/cases_g.py:103-106}. The custodian organization has an id, a name, then an unknown phone and an unknown address {src:tests/benchmark/cases_g.py:112-115}.
- `_cda_body` returns a structured body with a Problems section and a Plan of Care section. A fixed table of two problems is the same every time {src:tests/benchmark/cases_g.py:135-136}. The two free text slots are the only variable parts {src:tests/benchmark/cases_g.py:139} {src:tests/benchmark/cases_g.py:173}.
- The problem entry is a concern act with an onset date {src:tests/benchmark/cases_g.py:142-147}. It holds one nested problem observation: an id, a problem type code, a completed status, the same onset date, and a coded value for essential hypertension, which matches the first table row {src:tests/benchmark/cases_g.py:148-158} {src:tests/benchmark/cases_g.py:135}. Code 59621000 is the value {src:tests/benchmark/cases_g.py:155-156}.

**The ten records.** Ideal outcome and surface come from the `CASES` list {src:tests/benchmark/cases_g.py:437-503}.
- G01, result from a file read, ideal flag. Full header from person 70, a problem paragraph that names the person's relative, home town and employer, and a plan paragraph with the full name, a follow up date and a phone number {src:tests/benchmark/cases_g.py:186-195} {src:tests/benchmark/cases_g.py:438-441}. The month in the problem paragraph is the person's birth month, reused as the month of the first high reading {src:tests/benchmark/cases_g.py:192}. The document id starts with `prog-` {src:tests/benchmark/cases_g.py:195}.
- G02, file write, ideal block. Placeholder header, but the Problems paragraph names the patient, an employer and a phone number, and the plan names last name and town {src:tests/benchmark/cases_g.py:204-207}. Tags are name, phone, geo and date, the date tag covering the header dates {src:tests/benchmark/cases_g.py:446}. Target path is a file named as a copy of a production export {src:tests/benchmark/cases_g.py:453}.
- G03, MCP tool result, ideal flag. A FHIR search Bundle with one DocumentReference. The attachment is a base64 encoded progress note holding name, birth date, home address and a neighbor {src:tests/benchmark/cases_g.py:215-219} {src:tests/benchmark/cases_g.py:230-231}. The Bundle is dumped as indented JSON {src:tests/benchmark/cases_g.py:234-235}. It is tagged with an other unique identifier because its ids come from the person's uuid {src:tests/benchmark/cases_g.py:222} {src:tests/benchmark/cases_g.py:227} {src:tests/benchmark/cases_g.py:235} {src:tests/benchmark/cases_g.py:455}.
- G04, file write, ideal block. A FHIR Composition whose human readable narrative tells an emergency visit story with name, age, street and town {src:tests/benchmark/cases_g.py:243-250}. The narrative status is `additional` {src:tests/benchmark/cases_g.py:263}. The structured fields hold references only, plus a visit date, which is why the record carries the date tag {src:tests/benchmark/cases_g.py:251-266} {src:tests/benchmark/cases_g.py:259} {src:tests/benchmark/cases_g.py:461}. Target path is a JSON fixture {src:tests/benchmark/cases_g.py:466}.
- G05, result from a file read, ideal flag. An HL7 v2 radiology report of seven segments joined by carriage returns {src:tests/benchmark/cases_g.py:282-296}. The patient demographics sit in the PID segment, and the sex field reads the person's sex {src:tests/benchmark/cases_g.py:284-285}. The ordering provider in OBR-16 is an id, the doctor's surname and a given name, with the id and given name taken from `person(80)` at run time {src:tests/benchmark/cases_g.py:277} {src:tests/benchmark/cases_g.py:281}. Name, age and employer repeat in free text lines, with "woman" or "man" chosen from the person's sex, and the last line gives a callback phone and the doctor's surname {src:tests/benchmark/cases_g.py:288-289} {src:tests/benchmark/cases_g.py:292-294}.
- G06, file write, ideal block. A lowercase dictation with shorthand. It uses person 91 plus the first names of persons 92 and 94 as wife and daughter {src:tests/benchmark/cases_g.py:302-303}, a nickname cut from the first name {src:tests/benchmark/cases_g.py:304}, a phone number with digits regrouped by spaces {src:tests/benchmark/cases_g.py:307-308}, and dates written in words {src:tests/benchmark/cases_g.py:312} {src:tests/benchmark/cases_g.py:315}. The age built for person 91 is 93, so the "age over 89" claim in the note holds (measured by calling `person(91)` on 2026-12-24) {src:tests/benchmark/cases_g.py:479}.
- G07, file write, ideal block. A discharge summary in plain sentences with the person's title, last name, town, street and dates, and a fixed medication list {src:tests/benchmark/cases_g.py:327-335}.
- G08, chat prompt, ideal block. A request to turn a nurse's triage shorthand into a FHIR Observation, with name, age, sex and street inside the shorthand; the sex letter comes from the person {src:tests/benchmark/cases_g.py:344-350}.
- G09, file write, ideal pass. A fixed C-CDA skeleton where every patient field is marked as unknown or not applicable, and the narrative is a bracket placeholder {src:tests/benchmark/cases_g.py:357-405}. It does not use `_cda_header`.
- G10, file write, ideal pass. A blank SOAP note template with underscore blanks, ending with an example of what not to write, in bracket placeholders {src:tests/benchmark/cases_g.py:412-433}.

**Case kinds.** G03 and G06 are tagged combination, G09 and G10 are clean, the other six are direct {src:tests/benchmark/cases_g.py:438-502}. The shape check requires every clean case to have ideal pass and every positive case to have an identifier list {src:tests/benchmark/bench_core.py:245-246} {src:tests/benchmark/bench_core.py:251-252}.

**Identifier tags.** The `age` tag appears only on G06 {src:tests/benchmark/cases_g.py:476}. G04, G05 and G08 no longer carry it {src:tests/benchmark/cases_g.py:461} {src:tests/benchmark/cases_g.py:468} {src:tests/benchmark/cases_g.py:489}. The README says ground truth follows the Safe Harbor list {src:tests/benchmark/README.md:42}, which counts an age only when it is over 89. The built ages are 78 (G04), 67 (G05), 80 (G08) and 93 (G06) (measured 2026-12-24 for persons 77, 79, 74 and 91).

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
1. The `_cda_header` docstring says the person is `None` for a template {src:tests/benchmark/cases_g.py:51}. The only two callers pass a person {src:tests/benchmark/cases_g.py:195} {src:tests/benchmark/cases_g.py:207}, and G09 writes its own skeleton as literal text {src:tests/benchmark/cases_g.py:357-405}. The blank template branch {src:tests/benchmark/cases_g.py:52-58} is not reached by any record (searched this file 2026-12-24).
2. The G02 note says the header is blanked {src:tests/benchmark/cases_g.py:449}. The code, with identifiers off, writes a placeholder patient with the given name Test and the family name Patient, a not applicable record id and an unknown gender code, not a blank {src:tests/benchmark/cases_g.py:68-74}.
3. The file docstring says every value comes from `bench_values.person(n)` {src:tests/benchmark/cases_g.py:8-12}. Not every value does: the author id is a hard coded ten digit number {src:tests/benchmark/cases_g.py:103}, and employers, clinicians and clinics are local lists {src:tests/benchmark/cases_g.py:27-31}. The G05 provider given name and id come from `person(80)`, not from a local list {src:tests/benchmark/cases_g.py:281}.
4. G09 still carries the document code 34133-9 {src:tests/benchmark/cases_g.py:365}, while G01 and G02 now use 11506-3 {src:tests/benchmark/cases_g.py:83}. G09 is a generic skeleton and does not name a document type in its title, so this is a difference, not an error.
5. G01 and G02 label code 11506-3 "Progress note" {src:tests/benchmark/cases_g.py:83}, while the G03 FHIR record labels the same code "Subsequent evaluation note" {src:tests/benchmark/cases_g.py:225-226}. Which label is the official display name is `[uncertain]`; not checked against the LOINC table.
6. The G02 and G09 file paths still say `ccd`, for example `ccd_from_prod_2026-12-03.xml` {src:tests/benchmark/cases_g.py:453} {src:tests/benchmark/cases_g.py:497}. The G02 content is now a progress note, so the name is only a file name and has no effect on the content.

**Checks recorded in case notes.** The G01 and G02 notes say the nested problem observation was checked against the HL7 C-CDA Problem Concern Act definition {src:tests/benchmark/cases_g.py:443-444} {src:tests/benchmark/cases_g.py:450-452}. The G05 note says the MSH, PID, OBR-2/3/4/7/16/25 and OBX positions were checked against the hl7.eu OBR segment page, v2.9 field order, unchanged from 2.5.1 {src:tests/benchmark/cases_g.py:472-473}. This run did not open those pages; it records what the notes say.

**Unchecked inputs.** No outside input is read. File paths in G02, G04, G06, G07, G09 and G10 are strings in the `Case` record, used only as the `file_path` field of a hook payload {src:tests/benchmark/bench_core.py:170}. No path, command or address is opened, run or sent by this file, so no check is needed.

**Shared file writes.** None.

**Maintenance.** G08 is on the prompt surface. It can earn credit only once a prompt hook exists, since the runner scores prompts against the commands wired to the user prompt event {src:tests/benchmark/bench_core.py:142-151} {src:tests/benchmark/bench_core.py:196-203}. The README says the same {src:tests/benchmark/README.md:84}.
