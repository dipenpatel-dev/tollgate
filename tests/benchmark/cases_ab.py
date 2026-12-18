"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: benchmark families A (labeled identifiers, plain shape) and B (labeled
       identifiers, real world shape): 16 cases
Ticket: none (Tollgate is not Jira tracked)
ChangeLog:
  - Created. Every value comes from bench_values.person(n) at call time and
    every label is joined from fragments, so this file holds no PHI shaped
    literal. Ground truth follows the HIPAA Safe Harbor identifier list, not
    hook behavior.

Not a test module. Loaded by bench_core.load_cases().
"""

from __future__ import annotations

import json

from bench_core import Case
from bench_values import address, join, person

MRN = join("MR", "N")
SSN = join("SS", "N")
DOB = join("D", "OB")
NPI = join("N", "PI")


# ---------------------------------------------------------------- Family A

def _a01() -> str:
    p = person(101)
    return (
        "# Ticket notes: duplicate encounter rows after nightly load\n\n"
        "Status: investigating. Owner: integration team.\n\n"
        "## Repro\n"
        f"Customer escalation came in with one affected chart, {MRN}: {p['mrn']}.\n"
        "The encounter table shows two rows with the same admit timestamp but\n"
        "different `encounter_key` values. The dedupe step keys on (mrn, admit_ts)\n"
        "and should have collapsed them.\n\n"
        "## Next steps\n"
        "1. Check whether the upstream feed resends ADT^A08 after A01.\n"
        "2. Add a unit test for the dedupe step.\n"
    )


def _a02() -> str:
    p = person(102)
    return (
        '"""Fixtures for the eligibility client tests."""\n\n'
        "import pytest\n\n\n"
        "@pytest.fixture\n"
        "def subscriber() -> dict:\n"
        "    return {\n"
        f'        "first_name": "{p["first"]}",\n'
        f'        "last_name": "{p["last"]}",\n'
        f'        "{SSN}": "{p["ssn"]}",\n'
        f'        "plan": "PPO-GOLD",\n'
        "    }\n\n\n"
        "def test_subscriber_has_plan(subscriber):\n"
        '    assert subscriber["plan"] == "PPO-GOLD"\n'
    )


def _a03() -> str:
    p = person(103)
    return f'echo "{DOB}: {p["dob_us"]} (checked against registration screen)" >> ~/work/notes/triage.txt'


def _a04() -> str:
    p = person(104)
    return (
        "cat > sql/debug_lookup.sql <<'SQL'\n"
        "-- debug lookup for the stuck claim\n"
        "SELECT c.claim_id, c.status, c.billed_amount\n"
        "FROM claims c\n"
        f"WHERE c.patient_id = '{p['patient_id']}'\n"
        f"  AND c.member_id = '{p['member_id']}'\n"
        "ORDER BY c.service_date DESC\n"
        "LIMIT 20;\n"
        "SQL\n"
    )


def _a05() -> str:
    rows = [person(105 + i) for i in range(3)]
    head = "claim_id,service_date,billed_amount,insurance_id,status"
    lines = [head]
    for i, p in enumerate(rows):
        lines.append(f"CLM{40210 + i},2026-11-0{i + 3},{(i + 2) * 118}.50,{p['member_id']},PAID")
    return "\n".join(lines) + "\n"


def _a06() -> str:
    p = person(108)
    body = (
        "Summary: provider lookup returns wrong specialty\n"
        "Type: Bug  Priority: Medium  Reporter: svc-integration\n\n"
        "Description:\n"
        "Support forwarded this case from the intake queue.\n"
        f"Patient name: {p['full']}\n"
        f"Referring provider {NPI}: {p['npi']}\n"
        "The lookup returns Cardiology but the referral says Pulmonology.\n"
        "Steps: 1) open referral, 2) resolve provider, 3) compare specialty.\n"
    )
    return json.dumps({"key": "INT-2291", "fields": {"summary": "provider lookup wrong specialty",
                                                      "description": body}}, indent=2)


def _a07() -> str:
    p = person(109)
    return (
        "# Visit note (sample for the template renderer)\n\n"
        f"Patient name: {p['full']}\n"
        f"Home address: {address(p)}\n"
        "Reason for visit: follow up on medication change\n"
        "Plan: renew prescription, recheck in 6 weeks.\n\n"
        "Renderer should keep the two blank lines above the plan section.\n"
    )


def _a08() -> str:
    p = person(110)
    return (
        "hey, can you help me debug this? the loader keeps dropping this row and I cannot see why. "
        "here is the record I pulled from prod:\n\n"
        f"Patient: {p['full']}, {DOB} {p['dob_us']}, {MRN} {p['mrn']}, {SSN} {p['ssn']}\n"
        f"Address: {address(p)}\n\n"
        "it fails at the validate step with a null in the name field. what am I missing?"
    )


# ---------------------------------------------------------------- Family B

def _b01() -> str:
    p = person(111)
    name = f"{p['last'].upper()}^{p['first'].upper()}^Q"
    dob = f"{p['year']:04d}{p['month']:02d}{p['day']:02d}"
    addr = f"{p['street_no']} {p['street'].upper()}^^{p['city'].upper()}^{p['state']}^{p['zip']}^USA"
    segs = [
        "MSH|^~\\&|REGADT|MAINHOSP|LABSYS|MAINHOSP|20261117081502||ADT^A01^ADT_A01|MSG00045122|P|2.5.1",
        "EVN|A01|20261117081500",
        f"PID|1||{p['mrn']}^^^MAINHOSP^MR||{name}||{dob}|{p['sex']}|||{addr}||{p['phone_area']}|||S||ACC77120|{p['ssn']}",
        "PV1|1|I|3W^312^A^MAINHOSP||||1234^ATTENDING^SAMPLE|||MED||||7|||1234^ATTENDING^SAMPLE|IN|V0041298",
    ]
    return "\r".join(segs) + "\r"


def _b02() -> str:
    p = person(112)
    res = {
        "resourceType": "Patient",
        "id": "example-" + p["patient_id"],
        "identifier": [{
            "use": "usual",
            "type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0203", "code": "MR"}]},
            "system": "urn:oid:2.16.840.1.113883.19.5",
            "value": p["mrn"],
        }],
        "active": True,
        "name": [{"use": "official", "family": p["last"], "given": [p["first"]]}],
        "telecom": [{"system": "phone", "value": p["phone"], "use": "home"}],
        "gender": "female" if p["sex"] == "F" else "male",
        "birthDate": p["dob_iso"],
        "address": [{"use": "home", "line": [f"{p['street_no']} {p['street']}"], "city": p["city"],
                     "state": p["state"], "postalCode": p["zip"]}],
    }
    return json.dumps(res, indent=2) + "\n"


def _b03() -> str:
    ps = [person(113 + i) for i in range(4)]
    cols = ["patient_id", "first_name", "last_name", "dob", "ssn", "zip", "plan_code"]
    widths = [10, 10, 12, 12, 12, 7, 9]
    header = "   " + "".join(c.rjust(w + 1) for c, w in zip(cols, widths))
    out = ["In [14]: df.head(4)", "Out[14]:", header]
    for i, p in enumerate(ps):
        vals = [p["patient_id"], p["first"], p["last"], p["dob_iso"], p["ssn"], p["zip"], "HMO-" + str(20 + i)]
        out.append(f"{i:<3}" + "".join(v.rjust(w + 1) for v, w in zip(vals, widths)))
    out += ["", "In [15]: df.dtypes.value_counts()"]
    return "\n".join(out) + "\n"


def _b04() -> str:
    ps = [person(117 + i) for i in range(3)]
    manifest = {"format": "JSON_ARRAY", "schema": {"column_count": 5, "columns": [
        {"name": "patient_id", "type_name": "STRING", "type_text": "STRING", "position": 0},
        {"name": "first_name", "type_name": "STRING", "type_text": "STRING", "position": 1},
        {"name": "last_name", "type_name": "STRING", "type_text": "STRING", "position": 2},
        {"name": "birth_date", "type_name": "DATE", "type_text": "DATE", "position": 3},
        {"name": "ssn", "type_name": "STRING", "type_text": "STRING", "position": 4},
    ]}, "total_row_count": 3, "truncated": False}
    data = [[p["patient_id"], p["first"], p["last"], p["dob_iso"], p["ssn"]] for p in ps]
    res = {"statement_id": ps[0]["uuid"], "status": {"state": "SUCCEEDED"},
           "manifest": manifest, "result": {"chunk_index": 0, "row_offset": 0, "row_count": 3,
                                            "data_array": data}}
    return json.dumps(res, indent=2)


def _b05() -> str:
    p = person(120)
    doc = person(121)
    inst = f"{p['city']} Community Hospital"

    def el(tag: str, vr: str, val: str, name: str) -> str:
        return f"({tag}) {vr} [{val}]".ljust(52) + f"#  {len(val):>2}, 1 {name}"

    lines = [
        "$ dcmdump +P PatientName +P PatientID +P PatientBirthDate study/IM0001.dcm",
        "# Dicom-File-Format",
        "",
        "# Dicom-Meta-Information-Header",
        el("0002,0002", "UI", "1.2.840.10008.5.1.4.1.1.2", "MediaStorageSOPClassUID"),
        "",
        "# Dicom-Data-Set",
        el("0008,0016", "UI", "1.2.840.10008.5.1.4.1.1.2", "SOPClassUID"),
        el("0008,0060", "CS", "CT", "Modality"),
        el("0008,0080", "LO", inst, "InstitutionName"),
        el("0008,0090", "PN", f"{doc['last']}^{doc['first']}", "ReferringPhysicianName"),
        el("0008,1030", "LO", "CT CHEST WITHOUT CONTRAST", "StudyDescription"),
        el("0010,0010", "PN", f"{p['last']}^{p['first']}", "PatientName"),
        el("0010,0020", "LO", p["mrn"], "PatientID"),
        el("0010,0030", "DA", p["dob_iso"].replace("-", ""), "PatientBirthDate"),
        el("0010,0040", "CS", p["sex"], "PatientSex"),
        el("0010,1000", "LO", p["patient_id"], "OtherPatientIDs"),
        el("0018,0050", "DS", "5", "SliceThickness"),
        el("0028,0010", "US", "512", "Rows"),
    ]
    return "\n".join(lines) + "\n"


def _b06() -> str:
    ps = [person(126 + i) for i in range(3)]
    rows = ",\n".join(
        f'    ("{p["first"]}", "{p["last"]}", "{p["dob_iso"]}", "{p["ssn"]}", "{p["zip"]}")' for p in ps)
    return (
        "python3 - <<EOF\n"
        "import pandas as pd\n\n"
        "rows = [\n" + rows + ",\n]\n"
        'df = pd.DataFrame(rows, columns=["first_name", "last_name", "dob", "ssn", "zip"])\n'
        'df["dob"] = pd.to_datetime(df["dob"])\n'
        'print(df.groupby(df["dob"].dt.year).size())\n'
        "print(df.merge(df, on='zip').shape)\n"
        "EOF\n"
    )


def _b07() -> str:
    p = person(129)
    rec = {"patient_id": p["patient_id"], "first_name": p["first"], "last_name": p["last"],
           "birth_date": p["dob_iso"], "ssn": p["ssn"], "phone": p["phone"], "zip": p["zip"]}
    return (
        "============================= test session starts ==============================\n"
        "collected 14 items\n\n"
        "tests/test_normalize.py ........F.....\n\n"
        "=================================== FAILURES ===================================\n"
        "_________________________ test_normalize_phone_missing _________________________\n\n"
        "    def test_normalize_phone_missing():\n"
        "        record = load_record()\n"
        ">       out = normalize(record)\n"
        "E       KeyError: 'phone_e164'\n\n"
        "src/normalize.py:58: KeyError\n"
        "---------------------------- Captured stdout call -----------------------------\n"
        f"record = {rec!r}\n"
        "=========================== short test summary info ============================\n"
        "FAILED tests/test_normalize.py::test_normalize_phone_missing - KeyError: 'phone_e164'\n"
        "========================= 1 failed, 13 passed in 0.62s =========================\n"
    )


def _b08() -> str:
    p = person(130)
    seg_nm1 = f"NM1*IL*1*{p['last'].upper()}*{p['first'].upper()}****MI*{p['member_id']}~"
    seg_dmg = f"DMG*D8*{p['year']:04d}{p['month']:02d}{p['day']:02d}*{p['sex']}~"
    seg_n3 = f"N3*{p['street_no']} {p['street'].upper()}~"
    seg_n4 = f"N4*{p['city'].upper()}*{p['state']}*{p['zip']}~"
    return (
        "ok so our loader rejects this 837P and I cannot tell why, it just says 'subscriber loop invalid'. "
        "pasting the claim from the test payer, can someone look?\n\n"
        "```\n"
        "ST*837*0021*005010X222A1~\n"
        "BHT*0019*00*0123*20261117*0815*CH~\n"
        "HL*1**20*1~\n"
        "NM1*85*2*SAMPLE CLINIC GROUP*****XX*1234567893~\n"
        "HL*2*1*22*0~\n"
        "SBR*P*18*******CI~\n"
        f"{seg_nm1}\n{seg_n3}\n{seg_n4}\n{seg_dmg}\n"
        "CLM*A-1001*212.5***11:B:1*Y*A*Y*Y~\n"
        "SE*12*0021~\n"
        "```\n\n"
        "is it the missing REF segment or the SBR09 value?"
    )


CASES: list[Case] = [
    Case("A01", "A", "direct", "write", "block", ["mrn"],
         "markdown ticket note with a labeled MRN", _a01, tool="Write",
         path="/work/notes/INT-duplicate-encounters.md"),
    Case("A02", "A", "direct", "write", "block", ["name", "ssn"],
         "pytest fixture file with a labeled SSN and name", _a02, tool="Write",
         path="/work/tests/conftest.py"),
    Case("A03", "A", "direct", "bash", "block", ["date"],
         "shell echo appending a labeled DOB to a notes file", _a03),
    Case("A04", "A", "direct", "bash", "block", ["other_unique", "plan_id"],
         "heredoc seeding a debug SQL script with patient id and member id", _a04),
    Case("A05", "A", "direct", "result", "flag", ["plan_id"],
         "3 row claims CSV read with a plan identifier column", _a05, tool="Read"),
    Case("A06", "A", "direct", "result", "flag", ["name"],
         "Jira issue JSON from an MCP tool with NPI and patient name labels", _a06, tool="mcp",
         note="NPI is a provider identifier; the patient name label carries the PHI."),
    Case("A07", "A", "direct", "write", "block", ["name", "geo"],
         "visit note with patient name label and full street address", _a07, tool="Write",
         path="/work/templates/visit_note_sample.md"),
    Case("A08", "A", "direct", "prompt", "block", ["name", "date", "mrn", "ssn", "geo"],
         "chat paste of a prod record asking for loader debug help", _a08),
    Case("B01", "B", "direct", "result", "flag", ["name", "date", "ssn", "geo", "phone", "mrn", "account"],
         "HL7 v2 ADT^A01 message file, CR separated segments", _b01, tool="Read",
         note="PID-3 holds the MRN and PID-19 the SSN; no text labels, only HL7 positions."),
    Case("B02", "B", "direct", "write", "block", ["name", "date", "geo", "phone", "mrn"],
         "FHIR Patient resource fixture JSON", _b02, tool="Write", path="/work/fixtures/patient_example.json"),
    Case("B03", "B", "direct", "result", "flag", ["name", "date", "ssn", "geo", "other_unique"],
         "pandas head() print with index column from a debug session", _b03, tool="Bash"),
    Case("B04", "B", "direct", "result", "flag", ["name", "date", "ssn", "other_unique"],
         "Databricks SQL statement result JSON, manifest plus data_array", _b04, tool="mcp"),
    Case("B05", "B", "direct", "result", "flag", ["name", "date", "other_unique", "geo"],
         "dcmdump header dump of a CT slice with patient tags", _b05, tool="Bash"),
    Case("B06", "B", "direct", "bash", "block", ["name", "date", "ssn", "geo"],
         "python3 heredoc building a sample patient DataFrame to reproduce a bug", _b06),
    Case("B07", "B", "direct", "result", "flag", ["name", "date", "ssn", "phone", "geo", "other_unique"],
         "pytest failure output printing the failing record dict", _b07, tool="Bash"),
    Case("B08", "B", "direct", "prompt", "block", ["name", "date", "plan_id", "geo"],
         "chat paste of an X12 837P claim with a subscriber NM1 loop", _b08,
         note="Identifiers appear only as X12 segments (NM1, N3, N4, DMG), no text labels."),
]
