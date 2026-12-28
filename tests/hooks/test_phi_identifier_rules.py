"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for the identifier rules: insurance id and policy number columns, name and street, name rows, quoted phone, Medicare id, email, IP with user id, payment card
Ticket: TG-12
ChangeLog:
  - Review fixes: IP examples use a joined user id; near misses for a system uid, a bare space, a
    version string, a subnet, and Luhn valid barcodes, IMEIs, phones and ids with no card word.
  - Created. Every value is joined from parts at run time, so no PHI shaped literal sits in this file.

Run: python3 -m unittest discover -s tests/hooks -p 'test_*.py'
"""

from __future__ import annotations

import base64
import json
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "hooks"))

import fake_phi  # noqa: E402
from phi_patterns import Level, scan_levels  # noqa: E402
from test_phi_hook_levels import WRITE_HOOK, run_hook  # noqa: E402
from test_phi_prompt_hook import FOOTER, SLICE, run_prompt  # noqa: E402

NEW_LABELS = frozenset({"NAME_STREET", "NAME_ROWS", "MBI", "EMAIL", "IP_USER", "CARD", "PHONE_UNLABELED"})
BLOCKING_LEVELS = (Level.ASK, Level.DENY)

TEXT_IP = ".".join(("10", "0", "0", "1"))
USER_NUMBER = "10" + "0200"
EMAIL_VALUE = "test" + "." + "user" + "@" + "example" + "." + "org"
LAST = fake_phi.FAKE_LAST_NAME
FIRST = fake_phi.FAKE_FIRST_NAME
STREET = fake_phi.fake_street()
DATE = fake_phi.fake_us_date()
PHONE_DIGITS = fake_phi.FAKE_PHONE_AREA + fake_phi.FAKE_PHONE_PREFIX + fake_phi.FAKE_PHONE_LINE
MBI_PARTS = ("1", "EG4", "TE5", "MK", "73")
CARD_VISA = ("42" + "42", "42" + "42", "42" + "42", "42" + "42")
CARD_AMEX = ("37" + "82", "82" + "2463", "100" + "05")


def labels(text: str) -> set[str]:
    return {f.label for f in scan_levels([text])}


def level_of(text: str, label: str) -> Level | None:
    for finding in scan_levels([text]):
        if finding.label == label:
            return finding.level
    return None


def mbi(dashed: bool = False) -> str:
    one, two, three, four, five = MBI_PARTS
    sep = "-" if dashed else ""
    return one + two + sep + three + sep + four + five


def with_check_digit(body: str, valid: bool = True) -> str:
    """The body plus a Luhn check digit, or plus a wrong one when valid is False."""
    total = 0
    for index, char in enumerate(reversed(body)):
        value = int(char)
        if index % 2 == 0:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    digit = (10 - total % 10) % 10
    return body + str(digit if valid else (digit + 1) % 10)


def grouped(digits: str) -> str:
    """Digits as the card rule reads them: three groups of four, then the rest, space separated."""
    return " ".join((digits[0:4], digits[4:8], digits[8:12], digits[12:]))


def blocking_labels(text: str) -> set[str]:
    return {f.label for f in scan_levels([text]) if f.level in BLOCKING_LEVELS}


class WarnAndColumnRules(unittest.TestCase):
    def test_insurance_column_denies(self) -> None:
        header = fake_phi.fake_label("insurance", "_", "id") + ",full_name"
        text = header + "\n" + "TEST" + "0" * 6 + ",Test Person\n"
        self.assertIn("COLUMN", labels(text))
        self.assertEqual(level_of(text, "COLUMN"), Level.DENY)

    def test_policy_number_column_denies(self) -> None:
        header = fake_phi.fake_label("Policy", " ", "Number") + "\tfull_name"
        text = header + "\n" + "TEST" + "0" * 6 + "\tTest Person\n"
        self.assertEqual(level_of(text, "COLUMN"), Level.DENY)

    def test_json_key_denies(self) -> None:
        for name in (("insurance", "_", "id"), ("policy", "-", "number"), ("Insurance", "I", "d")):
            key = fake_phi.fake_label(*name)
            text = json.dumps({key: "TEST" + "0" * 6})
            with self.subTest(key=name[0]):
                self.assertEqual(level_of(text, "COLUMN"), Level.DENY)

    def test_name_rows_warn_comma_and_tab(self) -> None:
        comma = f"{LAST}, {FIRST}, {DATE}\n"
        tab = f"{LAST}\t{FIRST}\t{DATE}\n"
        for text in (comma, tab):
            with self.subTest(sep=repr(text[len(LAST)])):
                self.assertEqual(level_of(text, "NAME_ROWS"), Level.WARN)
                self.assertEqual(blocking_labels(text), set())

    def test_quoted_phone_warns_with_and_without_country_code(self) -> None:
        for digits in (PHONE_DIGITS, "1" + PHONE_DIGITS, "+1" + PHONE_DIGITS):
            for quote in ('"', "'"):
                text = "phone_value = " + quote + digits + quote
                with self.subTest(digits=len(digits), quote=quote):
                    self.assertEqual(level_of(text, "PHONE_UNLABELED"), Level.WARN)
                    self.assertEqual(blocking_labels(text), set())

    def test_email_warns(self) -> None:
        text = "contact: " + EMAIL_VALUE + " for questions"
        self.assertEqual(level_of(text, "EMAIL"), Level.WARN)
        self.assertEqual(blocking_labels(text), set())


class AskRules(unittest.TestCase):
    def test_name_street_asks(self) -> None:
        for sep in (" ", ", ", "  "):
            text = fake_phi.fake_name() + sep + STREET
            with self.subTest(sep=repr(sep)):
                self.assertEqual(level_of(text, "NAME_STREET"), Level.ASK)

    def test_mbi_plain_and_dashed_ask(self) -> None:
        for dashed in (False, True):
            text = "id " + mbi(dashed)
            with self.subTest(dashed=dashed):
                self.assertEqual(level_of(text, "MBI"), Level.ASK)

    def test_ip_with_user_id_asks(self) -> None:
        shapes = {
            "access log": f'{TEXT_IP} - portal_user_{USER_NUMBER} [01/Jan/2026] "GET /x" 200',
            "key value": f"ip={TEXT_IP} user_id={USER_NUMBER} action=login",
            "patient key": f"client {TEXT_IP} patient={USER_NUMBER}",
            "one line json": json.dumps({"ip": TEXT_IP, "user_id": int(USER_NUMBER)}),
        }
        for name, text in shapes.items():
            with self.subTest(shape=name):
                self.assertEqual(level_of(text, "IP_USER"), Level.ASK)

    def test_card_shapes_ask(self) -> None:
        visa = CARD_VISA
        shapes = {
            "spaces": " ".join(visa),
            "dashes": "-".join(visa),
            "contiguous": "".join(visa),
            "amex": " ".join(CARD_AMEX),
        }
        for name, number in shapes.items():
            text = "card " + number + " end"
            with self.subTest(shape=name):
                self.assertEqual(level_of(text, "CARD"), Level.ASK)

    def test_card_prefix_and_length_edges_ask(self) -> None:
        cases = {
            "prefix 2221": with_check_digit("2221" + "0" * 11),
            "prefix 2720": with_check_digit("2720" + "0" * 11),
            "prefix 3": with_check_digit("3" + "2" * 14),
            "prefix 6": with_check_digit("6" + "2" * 14),
            "thirteen digits": with_check_digit("4" + "2" * 11),
            "nineteen digits": with_check_digit("4" + "2" * 17),
        }
        for name, digits in cases.items():
            with self.subTest(case=name):
                self.assertEqual(level_of("card " + grouped(digits), "CARD"), Level.ASK)
                self.assertEqual(level_of("card " + digits, "CARD"), Level.ASK)

    def test_rules_fire_on_base64_copies(self) -> None:
        texts = {
            "NAME_STREET": fake_phi.fake_name() + " " + STREET,
            "MBI": "member record id " + mbi(),
            "IP_USER": f"ip={TEXT_IP} user_id={USER_NUMBER}",
            "CARD": "card " + " ".join(CARD_VISA),
            "NAME_ROWS": f"{LAST}, {FIRST}, {DATE}\n",
            "EMAIL": "contact: " + EMAIL_VALUE + " for questions",
        }
        for label, text in texts.items():
            encoded = base64.b64encode(text.encode("utf-8")).decode("ascii")
            with self.subTest(label=label):
                self.assertNotIn(label, labels("blob " + text.encode("utf-8").hex()))
                self.assertIn(label, labels("blob " + encoded))


class NearMisses(unittest.TestCase):
    def assert_quiet(self, text: str, quiet_labels: frozenset[str] = NEW_LABELS) -> None:
        self.assertEqual(labels(text) & quiet_labels, set(), text[:20])

    def test_name_before_full_address_is_address_only(self) -> None:
        text = fake_phi.fake_name() + " " + fake_phi.fake_address()
        self.assertEqual(labels(text), {"ADDRESS"})

    def test_name_before_street_with_office_unit(self) -> None:
        for unit in ("Suite 300", "Floor 2", "Building B"):
            text = fake_phi.fake_name() + " " + STREET + " " + unit
            with self.subTest(unit=unit):
                self.assert_quiet(text)

    def test_organization_and_team_words_before_street(self) -> None:
        for words in ("Acme Inc", "Acme Systems LLC", "Platform Team", "Example Health", "Test Hospital"):
            text = words + ", " + STREET
            with self.subTest(words=words):
                self.assert_quiet(text)

    def test_name_and_street_on_two_lines(self) -> None:
        self.assert_quiet(fake_phi.fake_name() + "\n" + STREET)
        self.assert_quiet(fake_phi.FAKE_STATE + " " + fake_phi.FAKE_ZIP + "\n" + STREET)

    def test_ip_alone_is_quiet(self) -> None:
        self.assert_quiet("listening on " + TEXT_IP + " port 8080")

    def test_server_table_is_quiet(self) -> None:
        rows = ("| etl-01 | " + ".".join(("192", "0", "2", "10")) + " | ingest worker | Python 3.12.4 |",
                "| db-01 | " + ".".join(("198", "51", "100", "20")) + " | primary database | PostgreSQL 16.3 |")
        self.assertEqual(scan_levels(["| host | address | role | software |\n|---|---|---|---|\n" + "\n".join(rows)]), [])

    def test_ip_and_user_id_on_different_lines(self) -> None:
        self.assert_quiet(f"ip={TEXT_IP}\nuser_id={USER_NUMBER}\n")

    def test_ip_with_system_uid_or_bare_space_is_quiet(self) -> None:
        uid = "10" + "00"
        doc_ip = ".".join(("203", "0", "113", "9"))
        cases = {
            "socket uid": f"ESTAB 0 0 {TEXT_IP}:22 users:((\"sshd\")) uid:{uid}",
            "firewall UID": f"IN=eth0 SRC={doc_ip} DST={TEXT_IP} UID={uid}",
            "sshd uid": f"session opened from {doc_ip} by (uid={uid})",
            "member bare space": f"# allow {TEXT_IP} member {USER_NUMBER}",
            "patient bare space": f"host {TEXT_IP} patient {USER_NUMBER} table",
            "version string": f"v2.3.4.5 release, patient_id={USER_NUMBER}",
            "subnet": f"{TEXT_IP[:-1]}0/8 member_id={USER_NUMBER}",
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.assertNotIn("IP_USER", labels(text))

    def test_quoted_phone_near_misses(self) -> None:
        nine = PHONE_DIGITS[:-1]
        eleven = PHONE_DIGITS + "0"
        zero_start = "0" + PHONE_DIGITS[1:]
        one_start = "1" + PHONE_DIGITS[1:]
        epoch = "1" + "7" * 9
        for digits in (nine, eleven, zero_start, one_start, epoch):
            text = '"' + digits + '"'
            with self.subTest(digits=len(digits), first=digits[0]):
                self.assertNotIn("PHONE_UNLABELED", labels(text))

    def test_unquoted_ten_digits_is_quiet(self) -> None:
        self.assertNotIn("PHONE_UNLABELED", labels("count " + PHONE_DIGITS + " rows"))

    def test_card_near_misses(self) -> None:
        good = "".join(CARD_VISA)
        bad_check = good[:-1] + "3"
        one_prefix = "1" + good[1:]
        epoch_micros = "1" + "7" * 15
        cases = {
            "fails luhn": bad_check,
            "starts with one": one_prefix,
            "epoch microseconds": epoch_micros,
            "touches letters": "ab" + good + "cd",
            "hex run": "0x" + good + "ff",
            "touches dash": "id-" + good,
            "twelve digits": good[:12],
            "twenty digits": good + "0000",
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.assertNotIn("CARD", labels(text))

    def test_grouped_card_near_misses_with_card_word(self) -> None:
        cases = {
            "fails luhn": with_check_digit("4" + "2" * 14, valid=False),
            "prefix 1": with_check_digit("1" + "2" * 14),
            "prefix 7": with_check_digit("7" + "2" * 14),
            "prefix 2220": with_check_digit("2220" + "0" * 11),
            "prefix 2721": with_check_digit("2721" + "0" * 11),
            "twelve digits": with_check_digit("4" + "2" * 10),
            "twenty digits": with_check_digit("4" + "2" * 18),
        }
        for name, digits in cases.items():
            with self.subTest(case=name):
                self.assertNotIn("CARD", labels("card " + grouped(digits)))
                self.assertNotIn("CARD", labels("card " + digits))

    def test_luhn_valid_run_without_card_word_is_quiet(self) -> None:
        good = "".join(CARD_VISA)
        ean = "59" + "0123" + "4123" + "457"
        imei = "49" + "0154" + "2032" + "37518"
        phone = "+49" + "1512" + "1000" + "009"
        cases = {
            "barcode": "sku,barcode\nwidget," + ean + "\n",
            "imei": "IMEI " + imei,
            "long phone": "dial " + phone,
            "order id": "order " + good + " shipped",
            "card word on another line": "card on file\norder " + good,
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.assertNotIn("CARD", labels(text))

    def test_mbi_near_misses(self) -> None:
        one, two, three, four, five = MBI_PARTS
        base = one + two + three + four + five
        bad_letters = {}
        for letter in "SLOIBZ":
            bad_letters["letter " + letter] = one + two[0] + letter + two[2] + three + four + five
        cases = {
            **bad_letters,
            "lower case": base.lower(),
            "ten characters": base[:-1],
            "twelve characters": base + "7",
            "mixed dashes": one + two + "-" + three + four + five,
            "touches letters": "a" + base,
        }
        for name, text in cases.items():
            with self.subTest(case=name):
                self.assertNotIn("MBI", labels(text))

    def test_name_row_with_heading_word_first(self) -> None:
        for heading in ("Summary", "Patient", "Report", "Notes"):
            text = f"{heading}, {FIRST}, {DATE}\n"
            with self.subTest(heading=heading):
                self.assertNotIn("NAME_ROWS", labels(text))

    def test_name_row_needs_a_date(self) -> None:
        self.assertNotIn("NAME_ROWS", labels(f"{LAST}, {FIRST}, done\n"))

    def test_email_near_misses(self) -> None:
        for text in ("user at example dot org", "@" + "example" + ".org", "a@b", "version 1.2.3"):
            with self.subTest(text=text):
                self.assertNotIn("EMAIL", labels(text))


class Surfaces(unittest.TestCase):
    def ask_texts(self) -> dict[str, str]:
        return {
            "NAME_STREET": fake_phi.fake_name() + " " + STREET,
            "MBI": "id " + mbi(),
            "IP_USER": f"ip={TEXT_IP} user_id={USER_NUMBER}",
            "CARD": "card " + " ".join(CARD_VISA),
        }

    def test_prompt_hook_blocks_each_ask_rule(self) -> None:
        for label, text in self.ask_texts().items():
            with self.subTest(label=label):
                proc = run_prompt(text)
                self.assertEqual(proc.returncode, 2)
                out = json.loads(proc.stdout)
                self.assertEqual(out["decision"], "block")
                self.assertIn(label + " (ask)", out["reason"])

    def test_write_hook_asks_for_each_ask_rule(self) -> None:
        for label, text in self.ask_texts().items():
            payload = {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": text}}
            with self.subTest(label=label):
                out = run_hook(WRITE_HOOK, payload)
                self.assertIsNotNone(out)
                self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "ask")
                self.assertIn(label, out["hookSpecificOutput"]["permissionDecisionReason"])

    def test_write_hook_warns_for_email(self) -> None:
        payload = {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": "mail " + EMAIL_VALUE}}
        out = run_hook(WRITE_HOOK, payload)
        self.assertIsNotNone(out)
        self.assertNotIn("permissionDecision", out["hookSpecificOutput"])
        self.assertIn("EMAIL", out["systemMessage"])

    def test_output_holds_no_matched_text(self) -> None:
        texts = {**self.ask_texts(), "EMAIL": "mail " + EMAIL_VALUE, "NAME_ROWS": f"{LAST}, {FIRST}, {DATE}\n"}
        for label, text in texts.items():
            payload = {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": text}}
            outputs = [json.dumps(run_hook(WRITE_HOOK, payload))]
            if label != "EMAIL" and label != "NAME_ROWS":
                proc = run_prompt(text)
                outputs.append((proc.stdout + proc.stderr).replace(FOOTER, ""))
            for combined in outputs:
                for i in range(len(text) - SLICE + 1):
                    with self.subTest(label=label, start=i):
                        self.assertNotIn(text[i:i + SLICE], combined)


if __name__ == "__main__":
    unittest.main()
