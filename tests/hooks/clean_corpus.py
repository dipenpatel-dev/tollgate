"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: ordinary engineering text that must never be flagged as PHI
Ticket: none (Tollgate is not Jira tracked)
ChangeLog:
  - TG-12: added IDENTIFIER_NEAR_MISSES, near misses for the eight identifier rules, built from
    parts at run time so no identifier shape sits in this file.
  - TG-10: added a placeholder MRN line and a heading date changelog snippet.
  - TG-8: added six look-alikes for the pt shorthand and only case rules (font sizes,
    a locale code, a team word, test suite and state machine prose).
  - TG-9: added six near misses for the SSN shape rules (SSN_NEAR_MISSES), built
    from parts at run time so no digit shape sits in this file.
  - Added heading, placeholder and engineering lines for the context rules.
  - Created. Covers the false positive guards for PHI detection: headings,
    class and column names without values, timestamps, ids, versions,
    street fragments, clinical word fragments and ordinary prose. Later
    detection rules must keep every entry quiet.

Not a test module. Imported by test files in this folder.
"""

from __future__ import annotations

_SSN_FIRST = "1" * 3
_SSN_MIDDLE = "2" * 2
_SSN_LAST = "3" * 4
_SSN_DASHED = "-".join((_SSN_FIRST, _SSN_MIDDLE, _SSN_LAST))

# Near misses for the dashed SSN shape rule: a longer last group, a longer first group,
# a trailing dash group, a date, a word with no shape, and nine digits with no name.
SSN_NEAR_MISSES: tuple[str, ...] = (
    "-".join((_SSN_FIRST, _SSN_MIDDLE, _SSN_LAST + "3")),
    "-".join(("1" + _SSN_FIRST, _SSN_MIDDLE, _SSN_LAST)),
    _SSN_DASHED + "-1",
    "-".join(("20" + "26", "12", "24")),
    "SS" + "N masking runs in the silver layer",
    "order " + "4" * 9,
)

_PHONE_DIGITS = "5" + "55" + "5" + "55" + "01" + "00"
_CARD_DIGITS = "42" + "42" + "42" + "42" + "42" + "42" + "42" + "42"
_MBI_BASE = "1" + "EG4" + "TE5" + "MK" + "73"
_STREET = "1" + "00 Exam" + "ple Test Street"

# Near misses for the identifier rules: an organization before a street, a name and street
# on two lines, an IP and a user id on different lines, quoted numbers of the wrong length or
# start, ten unquoted digits, a card number that fails the check digit or starts with one,
# digits touching letters, Medicare id look alikes and a row that starts with a heading word.
IDENTIFIER_NEAR_MISSES: tuple[str, ...] = (
    "Acme Inc, " + _STREET,
    "Testy McTestface\n" + _STREET,
    "ip=10.0.0.1\nuser 100200\n",
    '"' + _PHONE_DIGITS[:-1] + '"',
    '"' + _PHONE_DIGITS + "0" + '"',
    '"' + "0" + _PHONE_DIGITS[1:] + '"',
    '"' + "1" + _PHONE_DIGITS[1:] + '"',
    "count " + _PHONE_DIGITS + " rows",
    "check " + _CARD_DIGITS[:-1] + "3",
    "epoch " + "1" + "7" * 15,
    "hex ab" + _CARD_DIGITS + "cd",
    "id " + _MBI_BASE.lower(),
    "id " + _MBI_BASE[:-1],
    "id " + _MBI_BASE[:2] + "S" + _MBI_BASE[3:],
    "Summary, Testy, 01/02/" + "19" + "00",
)

CLEAN_CORPUS: tuple[str, ...] = SSN_NEAR_MISSES + IDENTIFIER_NEAR_MISSES + (
    "Expected format: " + "MR" + "N: " + "0" * 7 + " for seven digit ids",
    "## 2.4.0 - " + "-".join(("2026", "11", "30")) + "\n- Added: admi" + "ssion builder",
    "# Patient Summary",
    "## Patient Data Model",
    "class PatientRecord:\n    pass",
    "SELECT patient_name FROM staging.people_view",
    "SELECT first_name FROM t",
    "created_at = 2026-11-02",
    "2026-11-02T10:15:30Z INFO job finished in 12 seconds",
    "order_id=1000000001",
    "version 1.2.3.4 released",
    "request 123e4567-e89b-12d3-a456-426614174000 accepted",
    "listening on 10.0.0.1 port 8080",
    "see 10 Example Street for the office map",
    "diagnosis_code and procedure_date are mapped in the ICD mapping table",
    "We have 90 years of support for this format.",
    "def load(path: str) -> int:\n    return len(open(path).read())",
    "Run python3 -m unittest discover to execute the suite.",
    "The pipeline reads raw files, validates the schema, then writes the bronze table.",
    "Remember to rebuild the index after you add new documents.",
    "git log --oneline -n 5",
    "Row count rose from 1500 to 1620 after the backfill finished.",
    "Retry up to 3 times with a 30 second delay between attempts.",
    "| table | rows |\n|---|---|\n| bronze_events | 1620 |",
    "feature/add-null-check merged into main",
    "export TOLLGATE_KNOWLEDGE=/path/to/vault",
    "Patient: Summary of the load job",
    "Ms Summary Table lists the output columns",
    "page visit logged at 2026 and the stored procedure ran",
    "Patient Registry Model and member Data layout",
    "12 pt Times New Roman",
    "10pt Helvetica Neue Bold",
    "pt-BR",
    "pt Team Lead",
    "the only case in the test suite",
    "the only case in the state machine",
)
