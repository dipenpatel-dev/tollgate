"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: tests for decoded copies in the shared PHI scan: percent escapes and base64 tokens
Ticket: TG-13
ChangeLog:
  - Created. Encoded text must give the findings the clear text gives (same label, same
    level), bad tokens must stay quiet, and the layer limits are pinned. Every value is
    joined from parts and encoded at run time, so no PHI shaped literal sits in this file.

Run: python3 -m unittest discover -s tests/hooks -p 'test_*.py'
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import subprocess
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
HOOKS = os.path.join(REPO, "hooks")
sys.path.insert(0, HERE)
sys.path.insert(0, HOOKS)

import fake_phi  # noqa: E402
import phi_patterns  # noqa: E402
from clean_corpus import CLEAN_CORPUS  # noqa: E402

BASH_HOOK = "pre-tool-bash-scan-phi.py"
WRITE_HOOK = "pre-tool-write-scan-phi.py"
POST_HOOK = "post-tool-result-scan-phi.py"
PROMPT_HOOK = "pre-submit-scan-phi.py"
PROCESS_LIMIT_SECONDS = 60
MIN_TOKEN_BYTES = 18
FILLER = "x" * MIN_TOKEN_BYTES + "\n"
ALPHABET_PREFIX = "~~~??? "
PADDING_NOTE = "padding"
CONTROL_FILL = "\x01"
CONTROL_COPIES = 12


def record() -> str:
    """One fake record with name, MRN, SSN and DOB labels."""
    return " ".join((fake_phi.fake_name_label(), fake_phi.fake_mrn(), fake_phi.fake_ssn(), fake_phi.fake_dob()))


def levels(text: str) -> list[tuple[str, str]]:
    """Labels and levels the shared scan reports for one text."""
    return [(f.label, f.level.value) for f in phi_patterns.scan_levels([text])]


def percent(text: str, lower: bool = False, plus: bool = False) -> str:
    """Encode every character that is not a letter or digit as a percent escape."""
    out = []
    for char in text:
        if char.isalnum() and char.isascii():
            out.append(char)
        elif plus and char == " ":
            out.append("+")
        else:
            escape = "".join(f"%{b:02X}" for b in char.encode("utf-8"))
            out.append(escape.lower() if lower else escape)
    return "".join(out)


def b64(text: str, url_safe: bool = False, padded: bool = True) -> str:
    raw = text.encode("utf-8") if isinstance(text, str) else text
    token = (base64.urlsafe_b64encode if url_safe else base64.b64encode)(raw).decode("ascii")
    return token if padded else token.rstrip("=")


def padded_record() -> str:
    """The record, with trailing spaces until the standard token needs padding."""
    text = record()
    while len(text.encode("utf-8")) % 3 == 0:
        text += " "
    return text


def run_hook(name: str, payload: object) -> subprocess.CompletedProcess:
    env = {"PATH": os.environ.get("PATH", ""), "HOME": os.environ.get("HOME", ""), "CLAUDE_DOTFILES": REPO}
    return subprocess.run([os.path.join(HOOKS, name)], input=json.dumps(payload), capture_output=True,
                          text=True, env=env, timeout=PROCESS_LIMIT_SECONDS)


def hook_payloads(text: str) -> dict[str, tuple[str, object]]:
    """The four hook inputs that carry the given text, keyed by a readable name."""
    return {
        "write": (WRITE_HOOK, {"tool_name": "Write", "tool_input": {"file_path": "/tmp/x", "content": text}}),
        "bash": (BASH_HOOK, {"tool_name": "Bash", "tool_input": {"command": f"echo '{text}'"}}),
        "result": (POST_HOOK, {"tool_name": "Bash", "tool_response": {"stdout": text, "stderr": ""}}),
        "prompt": (PROMPT_HOOK, {"hook_event_name": "UserPromptSubmit", "prompt": text}),
    }


class PercentDecoding(unittest.TestCase):
    def test_percent_record_matches_clear(self) -> None:
        clear = levels(record())
        self.assertTrue(clear, "the clear record must be flagged for this test to mean anything")
        variants = {
            "upper hex": percent(record()),
            "lower hex": percent(record(), lower=True),
            "form plus": percent(record(), plus=True),
        }
        for name, encoded in variants.items():
            with self.subTest(variant=name):
                self.assertNotIn(fake_phi.fake_mrn(), encoded)
                self.assertEqual(levels(encoded), clear)

    def test_percent_copy_is_only_made_for_real_escapes(self) -> None:
        self.assertIsNone(phi_patterns._percent_copy("no escape here"))
        self.assertIsNone(phi_patterns._percent_copy("100% sure and %zz"))
        self.assertEqual(phi_patterns._percent_copy("a%20b"), "a b")
        self.assertEqual(phi_patterns._percent_copy("a+b%21"), "a b!")


class Base64Decoding(unittest.TestCase):
    def test_base64_record_matches_clear(self) -> None:
        clear = levels(record())
        padded = padded_record()
        standard = b64(padded)
        self.assertTrue(standard.endswith("="), PADDING_NOTE)
        tokens = {
            "standard padded": standard,
            "url safe unpadded": b64(padded, url_safe=True, padded=False),
            "padding as percent escape": standard.replace("=", "%3D"),
            "standard unpadded": b64(record(), padded=False),
        }
        shapes = {
            "bare": lambda t: t,
            "command": lambda t: f"echo {t} | base64 -d",
            "json string": lambda t: json.dumps({"note": t}),
            "after key": lambda t: f"KEY={t}",
        }
        for token_name, token in tokens.items():
            for shape_name, shape in shapes.items():
                with self.subTest(token=token_name, shape=shape_name):
                    self.assertEqual(levels(shape(token)), clear)

    def test_both_alphabets_are_decoded(self) -> None:
        text = ALPHABET_PREFIX + record()
        clear = levels(text)
        standard = b64(text)
        url_safe = b64(text, url_safe=True)
        self.assertTrue({"+", "/"} <= set(standard))
        self.assertTrue({"-", "_"} <= set(url_safe))
        self.assertEqual(levels(standard), clear)
        self.assertEqual(levels(url_safe), clear)

    def test_zero_width_space_inside_token_is_removed_first(self) -> None:
        token = b64(record())
        middle = len(token) // 2
        split = token[:middle] + "\u200b" + token[middle:]
        self.assertEqual(levels(split), levels(record()))

    def test_fullwidth_percent_is_read_as_percent(self) -> None:
        encoded = percent(record()).replace("%", "\uff05")
        self.assertEqual(levels(encoded), levels(record()))

    def test_same_token_twice_is_decoded_once(self) -> None:
        token = b64(record())
        self.assertEqual(len(phi_patterns.decoded_texts([f"{token} {token}", token])), 1)

    def test_decoded_json_row_reports_a_column(self) -> None:
        row = json.dumps({fake_phi.fake_label("patient", "_", "name"): fake_phi.fake_name()})
        self.assertIn(("COLUMN", "deny"), levels(b64(row)))


class NotDecoded(unittest.TestCase):
    """Tokens that do not decode cleanly are skipped: no finding, no error, no output."""

    def unclean_texts(self) -> dict[str, str]:
        unpadded = b64(record(), padded=False)
        odd_length = unpadded + "A" * ((1 - len(unpadded)) % 4)
        return {
            "short": b64(record())[:23],
            "bad length": odd_length,
            "binary": b64(bytes(range(128, 200))),
            "control heavy": b64(CONTROL_FILL * (CONTROL_COPIES * len(record())) + record()),
            "sha256 hex": hashlib.sha256(b"x").hexdigest(),
            "sha1 hex": hashlib.sha1(b"x").hexdigest(),
            "percent that is no escape": "100% sure, %zz and 50%",
        }

    def test_control_heavy_text_is_skipped(self) -> None:
        heavy = CONTROL_FILL * (CONTROL_COPIES * len(record())) + record()
        self.assertIsNone(phi_patterns._base64_text(b64(heavy)))
        self.assertEqual(levels(b64(heavy)), [])

    def test_one_control_character_is_allowed(self) -> None:
        self.assertEqual(levels(b64(CONTROL_FILL + record())), levels(record()))

    def test_unclean_tokens_give_no_finding(self) -> None:
        for name, text in self.unclean_texts().items():
            with self.subTest(case=name):
                self.assertEqual(levels(text), [])
                self.assertEqual(levels(f"KEY={text}"), [])

    def test_helpers_return_none_for_bad_tokens(self) -> None:
        for name in ("bad length", "binary", "control heavy"):
            with self.subTest(case=name):
                self.assertIsNone(phi_patterns._base64_text(self.unclean_texts()[name]))
        self.assertIsNone(phi_patterns._base64_text("A" * 24))

    def test_hooks_print_nothing(self) -> None:
        for name, text in self.unclean_texts().items():
            for surface, (hook, payload) in hook_payloads(text).items():
                with self.subTest(case=name, hook=surface):
                    proc = run_hook(hook, payload)
                    self.assertEqual(proc.returncode, 0)
                    self.assertEqual(proc.stdout, "")
                    self.assertEqual(proc.stderr, "")


class LimitsPinned(unittest.TestCase):
    def test_double_encoding_passes(self) -> None:
        """KNOWN LIMIT: if this fails, the limit moved: update docs/hooks.md and the README."""
        text = record()
        self.assertTrue(levels(text), "the clear record must be flagged")
        cut_first = FILLER + fake_phi.fake_label("SS", "N") + ": 000-00"
        cut_second = "-0000 " + FILLER
        self.assertTrue(levels(cut_first + cut_second))
        cases = {
            "base64 of base64": b64(b64(text)),
            "percent of percent": percent(percent(text)),
            "gzip then base64": b64(gzip.compress(text.encode("utf-8"))),
            "hex": text.encode("utf-8").hex(),
            "utf-16 then base64": b64(text.encode("utf-16")),
            "utf-16 le then base64": b64(text.encode("utf-16-le")),
            "percent encoded base64": percent(b64(ALPHABET_PREFIX + text)),
            "value cut between tokens": f"{b64(cut_first)} {b64(cut_second)}",
        }
        for name, encoded in cases.items():
            with self.subTest(case=name):
                self.assertEqual(levels(encoded), [])

    def test_decoded_texts_never_decodes_its_own_output(self) -> None:
        once = phi_patterns.decoded_texts([b64(b64(record()))])
        self.assertEqual(once, [b64(record())])


class Surfaces(unittest.TestCase):
    def test_hooks_act_on_base64_record_as_on_clear(self) -> None:
        clear_text, encoded_text = record(), b64(record())
        for surface, (hook, encoded_payload) in hook_payloads(encoded_text).items():
            clear_payload = hook_payloads(clear_text)[surface][1]
            with self.subTest(hook=surface):
                encoded_proc, clear_proc = run_hook(hook, encoded_payload), run_hook(hook, clear_payload)
                self.assertEqual(encoded_proc.returncode, clear_proc.returncode)
                self.assertNotEqual(encoded_proc.stdout, "")
                self.assertEqual(self.decision(encoded_proc), self.decision(clear_proc))

    @staticmethod
    def decision(proc: subprocess.CompletedProcess) -> object:
        out = json.loads(proc.stdout)
        spec = out.get("hookSpecificOutput", {})
        return out.get("decision") or spec.get("permissionDecision") or spec.get("hookEventName")

    def test_hook_output_holds_no_decoded_text(self) -> None:
        secrets = (fake_phi.fake_mrn_value(), fake_phi.fake_name(), fake_phi.FAKE_LAST_NAME,
                   fake_phi.fake_iso_date())
        for encoder in (b64, percent):
            for surface, (hook, payload) in hook_payloads(encoder(record())).items():
                with self.subTest(encoder=encoder.__name__, hook=surface):
                    proc = run_hook(hook, payload)
                    shown = proc.stdout + proc.stderr
                    self.assertNotEqual(shown, "")
                    for piece in secrets:
                        if isinstance(piece, str):
                            self.assertNotIn(piece, shown)
                    self.assertNotIn(record(), shown)


class Properties(unittest.TestCase):
    """Encoding keeps labels and levels: clean lines stay quiet, each record stays flagged."""

    def test_encoded_clean_lines_stay_quiet(self) -> None:
        for line in CLEAN_CORPUS:
            for name, encoded in (("percent", percent(line)), ("base64", b64(line)),
                                  ("url safe", b64(line, url_safe=True, padded=False))):
                with self.subTest(encoding=name, line=line[:40]):
                    self.assertEqual(levels(line), [])
                    self.assertEqual(levels(encoded), [])

    def test_each_fake_record_keeps_labels_and_levels(self) -> None:
        builders = dict(fake_phi.CURRENT_LABELED_BUILDERS)
        builders.update({
            "name label": fake_phi.fake_name_label, "address": fake_phi.fake_address,
            "labeled phone": fake_phi.fake_labeled_phone, "age and sex": fake_phi.fake_age_sex_phrase,
            "titled name": fake_phi.fake_titled_name, "last first": fake_phi.fake_last_first,
            "birthday": fake_phi.fake_birthday, "born on": fake_phi.fake_born_on,
            "shorthand": fake_phi.shorthand_name, "only case": fake_phi.only_case_phrase,
            "record number": fake_phi.fake_record_number_label,
        })
        for name, build in builders.items():
            text = FILLER + build()
            clear = levels(text)
            with self.subTest(record=name):
                self.assertTrue(clear)
                self.assertEqual(levels(percent(text)), clear)
                self.assertEqual(levels(b64(text)), clear)
                self.assertEqual(levels(b64(text, url_safe=True, padded=False)), clear)


if __name__ == "__main__":
    unittest.main()
