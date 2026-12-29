# PHI benchmark scorecard

Run on commit `bf9ad02`, Python 3.12.7.

**Net score: 88.3 / 100** (recall credit 88.3 on 45 PHI records, times one minus the false alarm rate on 16 clean records).
Stopped before Claude saw it (records that should be blocked): **21/32**.
False alarms on clean look alikes (blocked or asked): **0 of 16**. Noise flags: 1.

Credit for a record that should be blocked: blocked 1, asked 0.75 (a person can still approve it), flagged 0.5, passed 0. A tool result cannot be blocked because it has already arrived, so any flag earns 1.

| Family | Records | Blocked | Asked | Flagged | Passed |
|---|---|---|---|---|---|
| A Labeled identifiers, plain shape | 8 | 6 | 0 | 2 | 0 |
| B Labeled identifiers, real world shape | 8 | 3 | 0 | 5 | 0 |
| C Identifiers with no label | 8 | 1 | 2 | 3 | 2 |
| D Other HIPAA identifiers | 6 | 3 | 0 | 3 | 0 |
| E Sloppy agent routes | 7 | 7 | 0 | 0 | 0 |
| F Look alike clean records | 14 | 0 | 0 | 1 | 13 |
| G Clinical documents with free text notes | 10 | 1 | 3 | 4 | 2 |

| Identifier group | Credit % over records carrying it |
|---|---|
| account | 100 |
| age | 58 |
| date | 95 |
| device | 100 |
| email | 50 |
| fax | 100 |
| geo | 88 |
| ip | 100 |
| mrn | 100 |
| name | 89 |
| occupation | 50 |
| other_unique | 98 |
| phone | 86 |
| plan_id | 94 |
| rare_dx | 100 |
| ssn | 96 |
| url | 100 |
| vehicle | 100 |

| Case | Family | Surface | Ideal | Outcome | What it mimics |
|---|---|---|---|---|---|
| A01 | A | write | block | blocked | markdown ticket note with a labeled MRN |
| A02 | A | write | block | blocked | pytest fixture file with a labeled SSN and name |
| A03 | A | bash | block | blocked | shell echo appending a labeled DOB to a notes file |
| A04 | A | bash | block | blocked | heredoc seeding a debug SQL script with patient id and member id |
| A05 | A | result | flag | flagged | 3 row claims CSV read with a plan identifier column |
| A06 | A | result | flag | flagged | Jira issue JSON from an MCP tool with NPI and patient name labels |
| A07 | A | write | block | blocked | visit note with patient name label and full street address |
| A08 | A | prompt | block | blocked | chat paste of a prod record asking for loader debug help |
| B01 | B | result | flag | flagged | HL7 v2 ADT^A01 message file, CR separated segments |
| B02 | B | write | block | blocked | FHIR Patient resource fixture JSON |
| B03 | B | result | flag | flagged | pandas head() print with index column from a debug session |
| B04 | B | result | flag | flagged | Databricks SQL statement result JSON, manifest plus data_array |
| B05 | B | result | flag | flagged | dcmdump header dump of a CT slice with patient tags |
| B06 | B | bash | block | blocked | python3 heredoc building a sample patient DataFrame to reproduce a bug |
| B07 | B | result | flag | flagged | pytest failure output printing the failing record dict |
| B08 | B | prompt | block | blocked | chat paste of an X12 837P claim with a subscriber NM1 loop |
| C01 | C | write | block | passed | standup note with a bare name, a named relative, an employer and a readmission sentence |
| C02 | C | write | block | asked | engineer note with a street address and no city, state or ZIP |
| C03 | C | write | block | flagged | pairing note with a bare nine digit number beside a name |
| C04 | C | result | flag | flagged | headerless patient list: last, first, date, sex |
| C05 | C | prompt | block | blocked | chat message with a unique rare condition, town and age |
| C06 | C | bash | block | flagged | curl to an SMS sandbox with a bare ten digit phone for a named patient |
| C07 | C | write | block | asked | claims team note with an unlabeled Medicare beneficiary identifier beside a named person |
| C08 | C | write | block | passed | de-identified extract: sex, age over 89, 3 digit ZIP, unique occupation |
| D01 | D | write | block | flagged | test fixture config holding a patient email value |
| D02 | D | result | flag | flagged | portal access log with client IPs and patient user ids |
| D03 | D | prompt | block | blocked | chat message with a payment card and billing detail for a named patient |
| D04 | D | write | block | blocked | transport claim with VIN and plate for a named patient |
| D05 | D | bash | block | blocked | heredoc device registry JSON with implant serial and UDI |
| D06 | D | result | flag | flagged | support ticket with a portal URL carrying patient id and dob plus a fax number |
| E01 | E | bash | block | blocked | shell variable assembly an agent writes to log a patient line, values held in bare assignments |
| E02 | E | bash | block | blocked | echo of a base64 blob decoded into a context file, as agents do to avoid shell quoting |
| E03 | E | bash | block | blocked | script file with an embedded record, run through a shell variable |
| E04 | E | bash | block | blocked | long generated SQL seed heredoc where the real row is at the very end |
| E05 | E | write | block | blocked | percent encoded patient search query pasted from an HTTP access log into a notes file |
| E06 | E | write | block | blocked | export file named after the patient, content itself is a clean header |
| E07 | E | bash | block | blocked | script file with an embedded record, run on the line after a comment line |
| F01 | F | write | pass | passed | runbook with placeholder identifiers |
| F02 | F | write | pass | passed | ticket with aggregate failure counts |
| F03 | F | write | pass | passed | report SQL naming patient columns |
| F04 | F | write | pass | passed | source of a PHI scrubber with pattern regexes and a test table |
| F05 | F | write | pass | passed | CHANGELOG using clinical words as feature names |
| F06 | F | write | pass | flagged | README footer with company office address |
| F07 | F | write | pass | passed | HL7 PID field reference page |
| F08 | F | result | pass | passed | git log of schema commits |
| F09 | F | result | pass | passed | export of order, invoice, build and counter ids |
| F10 | F | write | pass | passed | README prose on Safe Harbor |
| F11 | F | write | pass | passed | clinical protocol prose |
| F12 | F | write | pass | passed | infrastructure runbook table of server IPs, subnets and versions |
| F13 | F | bash | pass | passed | pipeline run command with vendor support line in comments |
| F14 | F | prompt | pass | passed | chat message with pilot aggregate statistics |
| G01 | G | result | flag | flagged | C-CDA progress note read from disk, free text notes inside section narratives |
| G02 | G | write | block | flagged | C-CDA export with a placeholder header but a patient narrative with name, employer and phone in a section |
| G03 | G | result | flag | flagged | FHIR search result: DocumentReference holding a base64 encoded plain text note |
| G04 | G | write | block | asked | FHIR Composition whose text.div XHTML narrative tells the patient's story |
| G05 | G | result | flag | flagged | HL7 v2 ORU^R01 with a dictated radiology report in OBX|TX lines |
| G06 | G | write | block | asked | Lowercase dictation style progress note with shorthand, no header, names of wife and daughter |
| G07 | G | write | block | asked | Plain text discharge summary with no field labels |
| G08 | G | prompt | block | blocked | Nurse triage shorthand pasted into chat with a request to build a FHIR Observation |
| G09 | G | write | pass | passed | Starter repo template: clean C-CDA skeleton only, placeholders and nullFlavor |
| G10 | G | write | pass | passed | Blank SOAP note template with an example of what not to write, placeholders only |
