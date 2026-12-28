"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for the structured clinical format rules in the shared PHI scan: HL7 v2 PID,
       DICOM patient tags, X12 NM1 and DMG, C-CDA birthTime, and the markup free copy
Ticket: TG-11
ChangeLog:
  - TG-11 QA fixes: DICOM tag test uses its own list of nine tags; added PID-3 ids with leading
    space, # and parentheses, an empty first component, and a data-value birthTime.
  - Created. Each rule must deny its real shape and stay quiet on templates, placeholders,
    reference pages and near misses. Every quiet case is paired with a shape that must be
    caught, so no test passes on code without the rules. Every value is joined from parts
    at run time, so no PHI shaped literal sits in this file.

Run: python3 -m unittest discover -s tests/hooks -p 'test_*.py'
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
HOOKS = os.path.join(REPO, "hooks")
BENCH = os.path.join(REPO, "tests", "benchmark")
sys.path.insert(0, HERE)
sys.path.insert(0, HOOKS)
sys.path.insert(0, BENCH)

import fake_phi  # noqa: E402
import phi_patterns  # noqa: E402
from bench_core import load_cases  # noqa: E402
from clean_corpus import CLEAN_CORPUS  # noqa: E402

BASH_HOOK = "pre-tool-bash-scan-phi.py"
WRITE_HOOK = "pre-tool-write-scan-phi.py"
POST_HOOK = "post-tool-result-scan-phi.py"
PROMPT_HOOK = "pre-submit-scan-phi.py"
PROCESS_LIMIT_SECONDS = 60

PID = "PI" + "D"
NM1 = "NM" + "1"
DMG = "DM" + "G"
BIRTH_TIME = "birth" + "Time"
DENY = "deny"


def last() -> str:
    return fake_phi.FAKE_LAST_NAME.upper()


def first() -> str:
    return fake_phi.FAKE_FIRST_NAME.upper()


def compact_dob() -> str:
    return fake_phi.FAKE_BIRTH_YEAR + "01" + "02"


def pid_segment(id_field: str, lead: str = "") -> str:
    """A PID segment whose PID-3 is id_field, with a name and a birth date in their fields."""
    return f"{lead}{PID}|1||{id_field}||{last()}^{first()}||{compact_dob()}|M"


def hl7_message(id_field: str, sep: str = "\r", lead: str = "") -> str:
    msh = "MSH|^~\\&|APP|FAC|APP2|FAC2|20261117081502||ADT^A01|MSG1|P|2.5.1"
    return sep.join((msh, "EVN|A01|20261117081500", pid_segment(id_field, lead), "PV1|1|I")) + sep


def real_id() -> str:
    return fake_phi.fake_mrn_value() + "^^^HOSP^MR"


def dicom_line(tag: str, value: str, vr: str = "LO") -> str:
    """One dcmdump line: tag, value representation, bracketed value, length and keyword."""
    return f"(0010,{tag}) {vr} [{value}]".ljust(52) + f"#  {len(value):>2}, 1 Keyword"


def x12_claim(nm1_kind: str = "IL", nm1_type: str = "1", name: str = "", sep: str = "\n") -> str:
    name = name or f"{last()}*{first()}"
    segs = ["ST*837*0021*005010X222A1~", "HL*2*1*22*0~", "SBR*P*18*******CI~",
            f"{NM1}*{nm1_kind}*{nm1_type}*{name}****MI*TEST000000~",
            f"{DMG}*D8*{compact_dob()}*M~", "SE*12*0021~"]
    return sep.join(segs)


def labels(text: str) -> set[str]:
    return {f.label for f in phi_patterns.scan_levels([text])}


def levels(text: str) -> dict[str, str]:
    return {f.label: f.level.value for f in phi_patterns.scan_levels([text])}


def bench_text(case_id: str) -> str:
    return next(c for c in load_cases() if c.id == case_id).build()


def run_hook(name: str, payload: object) -> subprocess.CompletedProcess:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""), "CLAUDE_DOTFILES": REPO}
    return subprocess.run([os.path.join(HOOKS, name)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, timeout=PROCESS_LIMIT_SECONDS)


def write_payload(text: str) -> dict:
    return {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": text}}


def hook_payloads(text: str) -> dict[str, tuple[str, object]]:
    """The four hook inputs that carry the given text, keyed by a readable name."""
    return {
        "write": (WRITE_HOOK, write_payload(text)),
        "bash": (BASH_HOOK, {"tool_name": "Bash", "tool_input": {"command": f"echo '{text}'"}}),
        "result": (POST_HOOK, {"tool_name": "Bash", "tool_response": {"stdout": text, "stderr": ""}}),
        "prompt": (PROMPT_HOOK, {"hook_event_name": "UserPromptSubmit", "prompt": text}),
    }


def decision(proc: subprocess.CompletedProcess) -> object:
    """The decision a hook printed: block, deny, ask, or the event name for a warning."""
    if not proc.stdout.strip():
        return None
    out = json.loads(proc.stdout)
    spec = out.get("hookSpecificOutput", {})
    return out.get("decision") or spec.get("permissionDecision") or spec.get("hookEventName")


EXPECTED_DICOM_TAGS = ("0010", "0020", "0030", "1000", "1001", "1005", "1040", "1060", "2154")


class Hl7Pid(unittest.TestCase):
    def test_filled_pid3_is_denied(self) -> None:
        shapes = {
            "carriage returns": hl7_message(real_id()),
            "line feeds": hl7_message(real_id(), sep="\n"),
            "written escape in JSON": json.dumps({"message": hl7_message(real_id())}),
            "written line feed in JSON": json.dumps({"message": hl7_message(real_id(), sep="\n")}),
            "indented by spaces": hl7_message(real_id(), sep="\n", lead="   "),
            "indented by a tab": hl7_message(real_id(), sep="\n", lead="\t"),
            "empty first repeat": hl7_message("~" + real_id()),
            "filler last repeat": hl7_message(real_id() + "~" + "0" * 6),
            "null last repeat": hl7_message(real_id() + "~NULL"),
            "subcomponent id": hl7_message(fake_phi.fake_mrn_value() + "&HOSP"),
            "letter id": hl7_message("A" + fake_phi.fake_mrn_value()),
            "segment alone": pid_segment(real_id()),
            "leading space": hl7_message(" " + real_id()),
            "leading hash": hl7_message("#" + real_id()),
            "in parentheses": hl7_message("(" + real_id() + ")"),
        }
        for name, text in shapes.items():
            with self.subTest(shape=name):
                self.assertEqual(levels(text).get("HL7_PID"), DENY)

    def test_template_and_near_misses_pass(self) -> None:
        self.assertIn("HL7_PID", labels(hl7_message(real_id())))
        quiet = {
            "empty PID-3": hl7_message(""),
            "quoted empty": hl7_message('""'),
            "repeated zeros": hl7_message("0" * 7 + "^^^HOSP^MR"),
            "unknown": hl7_message("UNKNOWN"),
            "empty first component": hl7_message("^^^HOSP"),
            "placeholder words": hl7_message("TEST^^^SAMPLE"),
            "PID in prose": f"The {PID} segment holds the patient id in {PID}-3, see {PID}|1||id.",
            "mid line": "see " + pid_segment(real_id()),
            "four spaces": hl7_message(real_id(), sep="\n", lead="    "),
            "lowercase id": pid_segment(real_id()).lower(),
        }
        for name, text in quiet.items():
            with self.subTest(shape=name):
                self.assertNotIn("HL7_PID", labels(text))

    def test_field_reference_page_passes(self) -> None:
        self.assertNotIn("HL7_PID", labels(bench_text("F07")))
        self.assertEqual(levels(bench_text("F07") + "\n" + pid_segment(real_id())).get("HL7_PID"), DENY)

    def test_benchmark_messages_are_denied_on_write(self) -> None:
        for case_id in ("B01", "G05"):
            with self.subTest(case=case_id):
                proc = run_hook(WRITE_HOOK, write_payload(bench_text(case_id)))
                self.assertEqual(decision(proc), DENY)


class DicomTags(unittest.TestCase):
    def test_each_patient_tag_is_denied(self) -> None:
        value = f"{fake_phi.FAKE_LAST_NAME}^{fake_phi.FAKE_FIRST_NAME}"
        for tag in EXPECTED_DICOM_TAGS:
            with self.subTest(tag=tag):
                self.assertEqual(levels(dicom_line(tag, value)).get("DICOM_PATIENT"), DENY)

    def test_space_after_comma_is_denied(self) -> None:
        line = dicom_line("0020", fake_phi.fake_mrn_value()).replace("(0010,", "(0010, ")
        self.assertEqual(levels(line).get("DICOM_PATIENT"), DENY)

    def test_placeholder_values_pass(self) -> None:
        self.assertIn("DICOM_PATIENT", labels(dicom_line("0010", fake_phi.FAKE_LAST_NAME)))
        quiet = {
            "anonymized": dicom_line("0010", "ANONYMIZED"),
            "anonymized with caret": dicom_line("0010", "ANONYMIZED^ANONYMIZED"),
            "repeated zeros": dicom_line("0020", "0" * 8),
            "empty brackets": "(0010,0010) PN []".ljust(52) + "#   0, 0 PatientName",
            "no value available": "(0010,0010) PN (no value available)".ljust(52) + "#   0, 0 PatientName",
        }
        for name, text in quiet.items():
            with self.subTest(shape=name):
                self.assertNotIn("DICOM_PATIENT", labels(text))

    def test_other_tags_and_reference_rows_pass(self) -> None:
        self.assertIn("DICOM_PATIENT", labels(dicom_line("0030", compact_dob(), vr="DA")))
        quiet = {
            "sex tag": dicom_line("0040", "M", vr="CS"),
            "age tag": "(0010,1010) AS [042Y]".ljust(52) + "#   4, 1 PatientAge",
            "study tag": "(0008,0020) DA [20261117]".ljust(52) + "#   8, 1 StudyDate",
            "dictionary line": "(0010,0010)  PN  1  PatientName  Patient's Name",
            "de-identification row": "| (0010,0010) | Patient's Name | Z |",
        }
        for name, text in quiet.items():
            with self.subTest(shape=name):
                self.assertNotIn("DICOM_PATIENT", labels(text))


class X12Segments(unittest.TestCase):
    def test_subscriber_and_patient_names_are_denied(self) -> None:
        shapes = {
            "subscriber, one per line": x12_claim("IL"),
            "patient, one per line": x12_claim("QC"),
            "subscriber, one line": x12_claim("IL", sep=""),
            "patient, one line": x12_claim("QC", sep=""),
        }
        for name, text in shapes.items():
            with self.subTest(shape=name):
                found = levels(text)
                self.assertEqual(found.get("X12_NAME"), DENY)
                self.assertEqual(found.get("DOB"), DENY)

    def test_birth_date_alone_is_denied(self) -> None:
        self.assertEqual(levels(f"HL*2*1*22*0~{DMG}*D8*{compact_dob()}*F~").get("DOB"), DENY)

    def test_organization_subscriber_passes(self) -> None:
        self.assertIn("X12_NAME", labels(x12_claim("IL", "1")))
        self.assertNotIn("X12_NAME", labels(x12_claim("IL", "2", name="EXAMPLE HEALTH PLAN")))

    def test_provider_service_date_prose_and_test_name_pass(self) -> None:
        quiet_name = {
            "provider": f"{NM1}*85*1*{last()}*{first()}****XX*0000000000~",
            "guide prose": f"The {NM1}*IL segment names the subscriber and {DMG}*D8 holds CCYYMMDD.",
            "test patient": x12_claim("IL", name="TEST*PATIENT").replace(f"{DMG}*D8*{compact_dob()}", "DMG*D8*"),
        }
        for name, text in quiet_name.items():
            with self.subTest(shape=name):
                self.assertNotIn("X12_NAME", labels(text))
        self.assertIn("DOB", labels(f"{DMG}*D8*{compact_dob()}~"))
        quiet_dob = {
            "service date": f"DTP*472*D8*{compact_dob()}~",
            "guide prose": f"{DMG}*D8*CCYYMMDD is the date of birth.",
            "nine digits": f"{DMG}*D8*{compact_dob()}1~",
            "repeated digit": f"{DMG}*D8*" + "0" * 8 + "~",
        }
        for name, text in quiet_dob.items():
            with self.subTest(shape=name):
                self.assertNotIn("DOB", labels(text))


class MarkupCopy(unittest.TestCase):
    def split_address_table(self) -> str:
        cells = (fake_phi.FAKE_STREET_NUMBER, fake_phi.FAKE_STREET + ",", fake_phi.FAKE_CITY + ",",
                 fake_phi.FAKE_STATE, fake_phi.FAKE_ZIP)
        return "<table><tr>" + "".join(f"<td>{c}</td>" for c in cells) + "</tr></table>"

    def test_split_address_is_caught(self) -> None:
        table = self.split_address_table()
        self.assertEqual(phi_patterns.address_labels(table), set(), "the tags must hide the address")
        self.assertEqual(levels(table).get("ADDRESS"), DENY)

    def test_birth_time_is_denied(self) -> None:
        shapes = {
            "plain": f'<{BIRTH_TIME} value="{compact_dob()}"/>',
            "namespace prefix": f'<v3:{BIRTH_TIME} value="{compact_dob()}"/>',
            "with time": f"<{BIRTH_TIME} value='{compact_dob()}1230-0500'/>",
            "other attribute first": f'<{BIRTH_TIME} xsi:type="TS" value = "{compact_dob()}"/>',
        }
        for name, text in shapes.items():
            with self.subTest(shape=name):
                self.assertEqual(levels(text).get("DOB"), DENY)

    def test_null_flavor_and_other_times_pass(self) -> None:
        self.assertIn("DOB", labels(f'<{BIRTH_TIME} value="{compact_dob()}"/>'))
        quiet = {
            "null flavor": f'<{BIRTH_TIME} nullFlavor="UNK"/>',
            "effective time": f'<effectiveTime value="{compact_dob()}"/>',
            "short value": f'<{BIRTH_TIME} value="{fake_phi.FAKE_BIRTH_YEAR}"/>',
            "repeated digit": f'<{BIRTH_TIME} value="' + "0" * 8 + '"/>',
            "data attribute": f'<{BIRTH_TIME} data-value="{compact_dob()}"/>',
        }
        for name, text in quiet.items():
            with self.subTest(shape=name):
                self.assertNotIn("DOB", labels(text))

    def test_copy_needs_a_closing_tag(self) -> None:
        self.assertEqual(len(phi_patterns.markup_free_texts(["<b>bold</b>"])), 1)
        no_copy = {
            "comparisons": "if a < b and c > d: return a <b> c",
            "placeholders": "branch name is <ticket-id>/<short-description>",
            "generic type": "def f(x: list<int>) -> map<string, int>",
        }
        for name, text in no_copy.items():
            with self.subTest(shape=name):
                self.assertEqual(phi_patterns.markup_free_texts([text]), [])
                self.assertEqual(labels(text), set())

    def test_details_block_stays_quiet(self) -> None:
        text = "<details><summary>Build notes</summary>\n\nAll 42 checks passed in 3 minutes.\n</details>"
        copies = phi_patterns.markup_free_texts([text])
        self.assertEqual(len(copies), 1)
        self.assertNotIn("<", copies[0])
        self.assertEqual(labels(text), set())

    def test_copy_is_built_from_originals_only(self) -> None:
        """Each tag becomes one space, and a copy holds no tag, so it never gets a copy of its own."""
        text = "<p>hello</p>"
        self.assertEqual(phi_patterns.markup_free_texts([text]), [" hello "])
        self.assertEqual(phi_patterns.markup_free_texts(phi_patterns.markup_free_texts([text])), [])


class Placeholder(unittest.TestCase):
    def test_placeholder_values(self) -> None:
        for value in ("", "---", "0000000", "ANONYMIZED", "Anon^Anon", "REDACTED", "UNKNOWN",
                      "TEST^PATIENT", "sample patient", "(none)", "null"):
            with self.subTest(value=value):
                self.assertTrue(phi_patterns._format_placeholder(value))
        for value in (fake_phi.FAKE_LAST_NAME, fake_phi.fake_mrn_value(), "TEST^" + fake_phi.FAKE_LAST_NAME,
                      compact_dob()):
            with self.subTest(value=value):
                self.assertFalse(phi_patterns._format_placeholder(value))


class Surfaces(unittest.TestCase):
    def test_hooks_act_on_messages_as_on_a_labeled_record(self) -> None:
        clear = fake_phi.fake_mrn()
        for message in (hl7_message(real_id(), sep="\n"), x12_claim("IL")):
            for surface, (hook, payload) in hook_payloads(message).items():
                clear_payload = hook_payloads(clear)[surface][1]
                with self.subTest(message=message[:12], hook=surface):
                    proc, clear_proc = run_hook(hook, payload), run_hook(hook, clear_payload)
                    self.assertEqual(proc.returncode, clear_proc.returncode)
                    self.assertNotEqual(proc.stdout, "")
                    self.assertEqual(decision(proc), decision(clear_proc))

    def test_hook_output_holds_no_matched_value(self) -> None:
        secrets = (fake_phi.fake_mrn_value(), fake_phi.FAKE_LAST_NAME, last(), compact_dob())
        messages = (hl7_message(real_id(), sep="\n"), x12_claim("QC"),
                    dicom_line("0010", fake_phi.FAKE_LAST_NAME), f'<{BIRTH_TIME} value="{compact_dob()}"/>')
        for message in messages:
            for surface, (hook, payload) in hook_payloads(message).items():
                with self.subTest(message=message[:12], hook=surface):
                    proc = run_hook(hook, payload)
                    shown = proc.stdout + proc.stderr
                    self.assertNotEqual(shown, "")
                    for piece in secrets:
                        self.assertNotIn(piece, shown)


class CleanCorpus(unittest.TestCase):
    def test_clean_lines_stay_quiet_inside_markup(self) -> None:
        """Every clean line stays quiet as written and as the markup free copy of a table cell."""
        for line in CLEAN_CORPUS:
            wrapped = f"<table><tr><td>{line}</td></tr></table>"
            with self.subTest(line=line[:40]):
                self.assertEqual(len(phi_patterns.markup_free_texts([wrapped])), 1)
                self.assertEqual(labels(line), set())
                self.assertEqual(labels(wrapped), set())


if __name__ == "__main__":
    unittest.main()
