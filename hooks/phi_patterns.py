"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: shared PHI detection and tool payload text extraction for all Tollgate hooks
Ticket: none (Tollgate is not Jira tracked)
ChangeLog:
  - TG-11 QA fixes: PID-3 ids may start with spaces or punctuation (first component is found after
    them), and a birthTime attribute named data-value no longer counts as value.
  - TG-11: rules for structured clinical formats, seen only through scan_levels: an HL7 v2 PID
    segment with a filled PID-3 (HL7_PID), a DICOM dump line for a patient tag with a bracketed
    value (DICOM_PATIENT), an X12 NM1 subscriber or patient person name (X12_NAME) and DMG birth
    date (DOB), and a C-CDA birthTime value (DOB), all deny. Placeholder values do not count. A
    text with a closing tag is also scanned with every tag replaced by a space.
  - TG-11 review fix: HL7_PID judges every PID-3 repeat, so an ID followed by a filler repeat
    still counts.
  - TG-15: free text clue tuning. The context window is 300 characters. A title
    followed by one capitalized word is a name clue. A bare phone may end a sentence
    (a period not followed by a digit). gentleman and lady are sex words. No level
    or label changed.
  - TG-12: eight identifier rules. Insurance id and policy number join the column names (deny).
    NAME_STREET, MBI, IP_USER and CARD ask; NAME_ROWS, EMAIL and a quoted ten digit phone
    (PHONE_UNLABELED) warn.
  - TG-12 review fixes: a card number written as one run needs a card word on its line. The IP
    rule needs a user, patient or member id joined by _ - = : or #, drops the system uid word,
    and skips version strings and subnets.
  - TG-13: scan_levels also scans decoded copies, one layer deep (percent escapes, base64
    tokens of 24 or more characters). Findings keep the label and level they have in the clear.
  - TG-14: the word MRN may sit directly against its digits, with no separator and nothing
    between (MRN plus letters or underscores before the digits still needs a separator).
  - TG-10: three false alarms removed. An MRN value of one repeated digit is read as a
    placeholder and skipped. A date before the care event word counts only on the same
    line. A full street address with Suite, Floor or Building inside it gives
    ADDRESS_OFFICE at warn instead of ADDRESS at deny.
  - TG-10 review fixes: the office word counts only after the street suffix and only as a
    unit (Suite 300, Floor 2, Building B, 3rd Floor). A placeholder MRN must not be
    followed by a word character, a dash, or a dot and a digit.
  - Created. Single source for PHI patterns previously duplicated in
    pre-tool-write-scan-phi.py and post-tool-result-scan-phi.py.
    Extraction handles real Claude Code payload shapes (Bash stdout/stderr,
    Read file.content, MCP content arrays) plus a serialized fallback.
  - Added Level, Finding and scan_levels (deny, ask, warn). Every existing
    rule maps to deny, so scan_for_phi and scan_structured are unchanged.
  - Added strong rules: month name and birth phrase dates (DOB), full street
    address (ADDRESS, both deny) and phone numbers (PHONE ask when labeled,
    PHONE_UNLABELED warn). Phone rules live in LEVELED_PATTERNS and are seen
    only through scan_levels, so scan_for_phi never blocks on a phone number.
  - Added context rules: name anchors (NAME deny), clue types (title name,
    age and sex, event date, street part, phone, clinical term), a 200
    character window where two different clue types raise CONTEXT to ask, a
    lone clue warning as CONTEXT_CLUE, and chunked scanning with overlap.
    Seen only through scan_levels; scan_for_phi and scan_structured unchanged.
  - Added pre_tool_decision and level_summary: one place that turns findings
    into PreToolUse output (deny, ask, or a warn message with no decision).
    Messages carry rule labels only, never the matched text.
  - Column findings report as COLUMN only; the column name is no longer in
    the label. Inline regex bounds replaced with named constants (same patterns).
  - Review fixes: text is normalized (zero width removed, lookalike letters
    and punctuation folded) before matching; DOB covers D.O.B., dashed
    labels and more date shapes; a phone label with a wide gap stays ask;
    generic words in a name value give ask instead of deny; accented and
    lowercase names; yo age phrase; Medical Record Number; event date on
    the next line.
  - TG-9: a dash before the SSN shape blocks the match only after a digit, and the
    SSN word must be a whole word at the window edge (a cut word like a word plus
    a trailing letter no longer counts).
  - TG-9: the SSN label now allows a quote or equals sign before the value. A
    dashed SSN shape denies (SSN) with an SSN word within 200 characters and asks
    (SSN_UNLABELED) without one. Two capitalized name words then nine bare
    digits warn (NAME_DIGITS).
  - TG-8: two ask rules for text typed in chat. Nurse shorthand (pt or Pt, then a
    first and last name, no colon) reports NAME at ask, skipping font sizes, locale
    codes and form or team words. The only case phrase (the only diagnosed case in
    the county) reports ONLY_CASE at ask.

Not a hook. Imported by hooks via sys.path from the hooks directory.
"""

from __future__ import annotations

import base64
import binascii
import json
import re
import unicodedata
import urllib.parse
from dataclasses import dataclass
from enum import Enum
from typing import Iterator

# Label/value pairs in free text. (?<![A-Za-z]) instead of \b so prefixes like
# patient_mrn still match; [=:] and optional quotes cover key=value and JSON.
# Whitespace on each side of the separator is capped. The old open ended \s* on both
# sides of a whitespace capable class made a long run of spaces cost time quadratic in
# the run length. A cap this size still covers any realistic gap between a label and its value.
SEP_SPACE_MAX = 200
LABEL_SUFFIX_MAX = 100
# Bounds for the repeats in the patterns below. The number in each name is the upper bound
# or the exact count. Lower bounds of 0 and 1 stay written in the pattern.
DAY_DIGITS_MAX = 2
YEAR_DIGITS_MIN = 2
YEAR_DIGITS_MAX = 4
FULL_YEAR_DIGITS = 4
DATE_PART_DIGITS = 2
COMPACT_DATE_DIGITS = 8
SPACE_RUN_MAX = 3
SPACE_OPT_MAX = 3
SPACE_SHORT_MAX = 2
VALUE_SPACE_MAX = 5
WORD_MAX = 19
ADDRESS_NUMBER_MAX = 5
ADDRESS_WORDS_MAX = 4
ADDRESS_EXTRA_WORDS_MAX = 3
STATE_LETTERS = 2
ZIP_DIGITS = 5
ZIP_PLUS4_DIGITS = 4
MRN_DIGITS_MIN = 5
MRN_DIGITS_MAX = 10
SSN_GAP_MAX = 25
SSN_FIRST_DIGITS = 3
SSN_MIDDLE_DIGITS = 2
SSN_LAST_DIGITS = 4
SSN_WORD_WINDOW = 200
BARE_ID_DIGITS = 9
NPI_DIGITS = 10
INSURANCE_ID_MIN = 6
INSURANCE_ID_MAX = 20
PHONE_AREA_TAIL_DIGITS = 2
PHONE_EXCHANGE_DIGITS = 3
PHONE_LINE_DIGITS = 4
PHONE_SEP_RUN_MAX = 2
HEADER_CELL_MAX = 63
NAME_EXTRA_WORDS_MAX = 2
AGE_DIGITS_MAX = 3


def _repeat(low: int, high: int) -> str:
    """Regex repeat suffix with both bounds, for example _repeat(1, 3) gives {1,3}."""
    return "{" + str(low) + "," + str(high) + "}"


def _exact(count: int) -> str:
    """Regex repeat suffix for an exact count, for example _exact(4) gives {4}."""
    return "{" + str(count) + "}"


_SEP = (r'["\']?\s{0,' + str(SEP_SPACE_MAX) + r'}[:=#\s\-]\s{0,' + str(SEP_SPACE_MAX)
        + r'}["\']?')
_DATE = (r'(?:\d' + _repeat(1, DAY_DIGITS_MAX) + r'[/\-]\d' + _repeat(1, DAY_DIGITS_MAX)
         + r'[/\-]\d' + _repeat(YEAR_DIGITS_MIN, YEAR_DIGITS_MAX) + r'|\d' + _exact(FULL_YEAR_DIGITS)
         + r'-\d' + _exact(DATE_PART_DIGITS) + r'-\d' + _exact(DATE_PART_DIGITS) + r')')
# Wider date shapes, used only right after a birth label: year first with / or ., dotted
# day first, and eight digits with no separator.
_DOB_DATE = (r'(?:\d' + _repeat(1, DAY_DIGITS_MAX) + r'[/\-.]\d' + _repeat(1, DAY_DIGITS_MAX)
             + r'[/\-.]\d' + _repeat(YEAR_DIGITS_MIN, YEAR_DIGITS_MAX) + r'|\d'
             + _exact(FULL_YEAR_DIGITS) + r'[/\-.]\d' + _repeat(1, DAY_DIGITS_MAX)
             + r'[/\-.]\d' + _repeat(1, DAY_DIGITS_MAX)
             + r'|(?<!\d)\d' + _exact(COMPACT_DATE_DIGITS) + r'(?!\d))')
_DOB_LABEL = (r'(?:D\.O\.B\.?|DOB|date[\s_\-]?of[\s_\-]?birth|birth[\s_\-]?date|birthday|born)')

# Bounded building blocks for the strong rules. Every repeat has an upper limit so a
# long run of letters, digits or spaces cannot make matching slow.
_MONTH = (r'(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?'
          r'|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)\.?')
_MONTH_DATE = (r'(?:' + _MONTH + r'\s' + _repeat(1, SPACE_RUN_MAX) + r'\d' + _repeat(1, DAY_DIGITS_MAX)
               + r'(?:st|nd|rd|th)?,?\s' + _repeat(1, SPACE_RUN_MAX) + r'\d' + _exact(FULL_YEAR_DIGITS)
               + r'|\d' + _repeat(1, DAY_DIGITS_MAX) + r'(?:st|nd|rd|th)?\s' + _repeat(1, SPACE_RUN_MAX)
               + r'(?:of\s' + _repeat(1, SPACE_RUN_MAX) + r')?' + _MONTH + r',?\s' + _repeat(1, SPACE_RUN_MAX)
               + r'\d' + _exact(FULL_YEAR_DIGITS) + r')')
_SEP_B = r'["\']?\s' + _repeat(0, SPACE_OPT_MAX) + r'[:=#\-]?\s' + _repeat(0, SPACE_OPT_MAX) + r'["\']?'
_WORD = r'[A-Za-z0-9][A-Za-z0-9.\'\-]' + _repeat(0, WORD_MAX)
_STREET_SUFFIX = r'(?:Street|St|Avenue|Ave|Road|Rd|Lane|Ln|Drive|Dr|Boulevard|Blvd|Court|Ct|Way)'
_ADDRESS = (r'(?<!\w)\d' + _repeat(1, ADDRESS_NUMBER_MAX) + r'\s' + _repeat(1, SPACE_RUN_MAX)
            + r'(?:' + _WORD + r'\s' + _repeat(1, SPACE_RUN_MAX) + r')' + _repeat(1, ADDRESS_WORDS_MAX)
            + _STREET_SUFFIX
            + r'\b\.?,?\s' + _repeat(1, SPACE_RUN_MAX) + r'(?:' + _WORD + r',?\s'
            + _repeat(1, SPACE_RUN_MAX) + r')' + _repeat(0, ADDRESS_EXTRA_WORDS_MAX) + r'?' + _WORD
            + r',?\s' + _repeat(1, SPACE_RUN_MAX) + r'(?-i:[A-Z]' + _exact(STATE_LETTERS) + r')\s'
            + _repeat(1, SPACE_RUN_MAX) + r'\d' + _exact(ZIP_DIGITS) + r'(?:-\d'
            + _exact(ZIP_PLUS4_DIGITS) + r')?(?!\d)')
PHONE_GAP_MAX = 50
_PHONE_LABEL = r'(?<![A-Za-z])(?:phone|telephone|tel|cell|mobile|fax)(?:[\s_]?(?:number|num|no))?'
_PHONE_SEP = r'["\']?(?:\s{0,' + str(PHONE_GAP_MAX) + r'}[:=#\-]\s{0,' + str(PHONE_GAP_MAX) + r'}|\s{1,' + str(PHONE_GAP_MAX) + r'})["\']?'
_PHONE_LABELED = (r'(?:\+?1[-.\s]' + _repeat(1, PHONE_SEP_RUN_MAX) + r')?(?:\([2-9]\d'
                  + _exact(PHONE_AREA_TAIL_DIGITS) + r'\)\s' + _repeat(0, SPACE_SHORT_MAX)
                  + r'|[2-9]\d' + _exact(PHONE_AREA_TAIL_DIGITS) + r'[-.\s])\d'
                  + _exact(PHONE_EXCHANGE_DIGITS) + r'[-.\s]\d' + _exact(PHONE_LINE_DIGITS) + r'(?![\d\-])')
_PHONE_BARE = (r'(?<![\d\-.])(?:\([2-9]\d' + _exact(PHONE_AREA_TAIL_DIGITS) + r'\)\s'
               + _repeat(0, SPACE_SHORT_MAX) + r'|[2-9]\d' + _exact(PHONE_AREA_TAIL_DIGITS)
               + r'[-.])\d' + _exact(PHONE_EXCHANGE_DIGITS) + r'[-.]\d' + _exact(PHONE_LINE_DIGITS)
               + r'(?![\d\-]|\.\d)')

PHI_PATTERNS: list[tuple[str, str]] = [
    (r'(?<![A-Za-z])(?:(?:MRN\w{0,' + str(LABEL_SUFFIX_MAX) + r'}|medical[\s_]record[\s_]?(?:number|num|no)\.?)'
     + _SEP + r'|MRN)' + r'(?!(?P<rep>\d)(?P=rep)' + _repeat(MRN_DIGITS_MIN - 1, MRN_DIGITS_MAX - 1) + r'(?![\w\-]|\.\d))'
     + r'\d' + _repeat(MRN_DIGITS_MIN, MRN_DIGITS_MAX) + r'\b', 'MRN'),
    (r'\b(?:SSN|social[\s_]security(?:[\s_]number)?)["\']?[,:=\s][^.\n\d]' + _repeat(0, SSN_GAP_MAX)
     + r'\d' + _exact(SSN_FIRST_DIGITS) + r'[-\s]\d' + _exact(SSN_MIDDLE_DIGITS)
     + r'[-\s]\d' + _exact(SSN_LAST_DIGITS) + r'\b', 'SSN'),
    (r'(?<![A-Za-z])' + _DOB_LABEL + _SEP + _DOB_DATE, 'DOB'),
    (r'(?<![A-Za-z])(?:patient|member|pt)[\s_]?id' + _SEP + r'\d+\b', 'PATIENT_ID'),
    (r'\bNPI' + _SEP + r'\d' + _exact(NPI_DIGITS) + r'\b', 'NPI'),
    (r'\b(?:insurance[\s_]?id|policy[\s_]?number|subscriber[\s_]?id)' + _SEP + r'[A-Za-z0-9\-]'
     + _repeat(INSURANCE_ID_MIN, INSURANCE_ID_MAX) + r'\b', 'INSURANCE_ID'),
    (_DOB_LABEL + r'(?:\s' + _repeat(1, SPACE_RUN_MAX) + r'(?:on|is))?' + _SEP_B + r'(?:' + _DOB_DATE + '|' + _MONTH_DATE + ')', 'DOB'),
]

# Rules seen only by scan_levels. Their levels are below deny, so scan_for_phi (which
# the hooks treat as block) must never report them.
LEVELED_PATTERNS: list[tuple[str, str]] = [
    (_PHONE_LABEL + _PHONE_SEP + _PHONE_LABELED, 'PHONE'),
]

# Column names are normalized (lowercase, no _ - space) then substring matched.
# Tokens cover common EHR export naming: MRN and patient ID variants, birth date, name and phone fields.
# "fullname" deliberately excluded: Unity Catalog uses full_name for catalog.schema.table.
PHI_COLUMN_TOKENS: tuple[str, ...] = (
    "mrn", "ssn", "socialsecurity", "birthdate", "dateofbirth", "dob",
    "patientid", "patientidentifier", "patientname", "memberid", "subscriberid",
    "firstname", "lastname", "middlename",
    "phone", "email", "streetaddress", "homeaddress", "address1", "address2",
    "insuranceid", "policynumber",
)
MIN_HEADER_COLUMNS = 2
# Two or more spaces in a row separate CLI table columns.
CLI_COLUMN_MIN_SPACES = 2
# A header cell must look like a column name; stops prose or log lines being read as headers.
HEADER_CELL = re.compile(r"[A-Za-z_][A-Za-z0-9_ ]" + _repeat(0, HEADER_CELL_MAX))

COMPILED: list[tuple[re.Pattern[str], str]] = [
    (re.compile(pat, re.IGNORECASE), label) for pat, label in PHI_PATTERNS
]
LABELED_PHONE_RULE = re.compile(LEVELED_PATTERNS[0][0], re.IGNORECASE)
BARE_PHONE_RULE = re.compile(_PHONE_BARE)
ADDRESS_RULE = re.compile(_ADDRESS, re.IGNORECASE)
OFFICE_WORDS: tuple[str, ...] = ("suite", "floor", "building")
UNIT_ID_MAX = 4
FLOOR_ORDINAL_DIGITS_MAX = 3
OFFICE_WORD_RULE = re.compile(r'(?<![A-Za-z])(?:(?:' + "|".join(OFFICE_WORDS) + r')\s' + _repeat(1, SPACE_RUN_MAX)
                              + r'(?:\d[A-Za-z0-9]' + _repeat(0, UNIT_ID_MAX) + r'|[A-Za-z])'
                              + r'|\d' + _repeat(1, FLOOR_ORDINAL_DIGITS_MAX) + r'(?:st|nd|rd|th)\s'
                              + _repeat(1, SPACE_RUN_MAX) + r'floor)(?![A-Za-z0-9])', re.IGNORECASE)
_SSN_SHAPE = (r'(?<!\d)(?<!\d-)\d' + _exact(SSN_FIRST_DIGITS) + r'-\d' + _exact(SSN_MIDDLE_DIGITS)
              + r'-\d' + _exact(SSN_LAST_DIGITS) + r'(?![\d\-])')
SSN_SHAPE_RULE = re.compile(_SSN_SHAPE)
SSN_WORD_RULE = re.compile(r'(?<![A-Za-z])(?:ssns?|social[\s_]security)(?![A-Za-z])', re.IGNORECASE)



class Level(str, Enum):
    """How a finding is handled: deny blocks, ask prompts the user, warn only reports."""

    DENY = "deny"
    ASK = "ask"
    WARN = "warn"


# Lower number means stronger. Used to sort findings and pick the strongest one.
LEVEL_RANK: dict[Level, int] = {Level.DENY: 0, Level.ASK: 1, Level.WARN: 2}

# A label missing from this map is treated as DENY, so a new rule fails safe.
COLUMN_LABEL = "COLUMN"
LABEL_LEVELS: dict[str, Level] = {
    COLUMN_LABEL: Level.DENY,
    "DOB": Level.DENY,
    "ADDRESS": Level.DENY,
    "ADDRESS_OFFICE": Level.WARN,
    "PHONE": Level.ASK,
    "PHONE_UNLABELED": Level.WARN,
    "SSN_UNLABELED": Level.ASK,
    "NAME_DIGITS": Level.WARN,
    "NAME": Level.DENY,
    "CONTEXT": Level.ASK,
    "CONTEXT_CLUE": Level.WARN,
    "ONLY_CASE": Level.ASK,
    "NAME_STREET": Level.ASK,
    "NAME_ROWS": Level.WARN,
    "MBI": Level.ASK,
    "EMAIL": Level.WARN,
    "IP_USER": Level.ASK,
    "CARD": Level.ASK,
    "HL7_PID": Level.DENY,
    "DICOM_PATIENT": Level.DENY,
    "X12_NAME": Level.DENY,
}
DEFAULT_LEVEL = Level.DENY


@dataclass(frozen=True)
class Finding:
    """One PHI finding: the rule label and the level it is handled at."""

    label: str
    level: Level


TEXT_KEYS: tuple[str, ...] = ("stdout", "stderr", "output", "text", "result", "content")


ZERO_WIDTH = dict.fromkeys(map(ord, "\u200b\u200c\u200d\u200e\u200f\u2060\ufeff\u00ad"))
# Letters and punctuation from other scripts that look like the ASCII ones the rules use.
LOOKALIKES = str.maketrans({
    "\u0410": "A", "\u0412": "B", "\u0415": "E", "\u041a": "K", "\u041c": "M",
    "\u041d": "H", "\u041e": "O", "\u0420": "P", "\u0421": "C", "\u0422": "T",
    "\u0430": "a", "\u0435": "e", "\u043e": "o", "\u0440": "p", "\u0441": "c",
    "\u0445": "x", "\u0391": "A", "\u0392": "B", "\u039f": "O", "\u03bf": "o",
    "\u2215": "/", "\u2044": "/", "\u2010": "-", "\u2011": "-", "\u2012": "-",
    "\u2013": "-", "\u2014": "-", "\u2212": "-", "\u2024": ".",
})


def normalize_text(text: str) -> str:
    """Drop zero width characters, fold compatibility forms (NFKC), map lookalikes."""
    if text.isascii():
        return text
    folded = unicodedata.normalize("NFKC", text.translate(ZERO_WIDTH))
    return folded.translate(LOOKALIKES)


def scan_for_phi(texts: list[str]) -> list[str]:
    """Return sorted PHI type labels found in any of the given texts."""
    found: set[str] = set()
    for text in map(normalize_text, texts):
        for pattern, label in COMPILED:
            if pattern.search(text):
                found.add(label)
        if "ADDRESS" in address_labels(text):
            found.add("ADDRESS")
    return sorted(found)


def scan_phone_labels(texts: list[str]) -> set[str]:
    """
    PHONE for a phone number next to a phone label. PHONE_UNLABELED for a separated
    number with no label. A labeled number is blanked first so it is not counted twice.
    """
    found: set[str] = set()
    for text in map(normalize_text, texts):
        if LABELED_PHONE_RULE.search(text):
            found.add("PHONE")
        remainder = LABELED_PHONE_RULE.sub(" ", text)
        if BARE_PHONE_RULE.search(remainder):
            found.add("PHONE_UNLABELED")
    return found


def address_labels(text: str) -> set[str]:
    """
    ADDRESS for a full street address. ADDRESS_OFFICE for one where, after the street
    suffix, Suite, Floor or Building reads as a unit (the word then a unit id such as
    300, 2 or B, or an ordinal then Floor), which is probably a company office.
    Text is expected to be normalized already.
    """
    found: set[str] = set()
    for m in ADDRESS_RULE.finditer(text):
        street = STREET_PART_RULE.match(text, m.start())
        tail_start = street.end() if street else m.end()
        office = OFFICE_WORD_RULE.search(text, tail_start, m.end())
        found.add("ADDRESS_OFFICE" if office else "ADDRESS")
    return found


def scan_office_addresses(texts: list[str]) -> set[str]:
    """ADDRESS_OFFICE when any full street address in the texts holds an office word."""
    return {"ADDRESS_OFFICE"} if any("ADDRESS_OFFICE" in address_labels(t)
                                     for t in map(normalize_text, texts)) else set()


# Context rules. A clue is weak on its own. Two clues of different kinds inside one
# window raise the level. Every repeat below has an upper limit.
CONTEXT_WINDOW = 300
CHUNK_SIZE = 65536
CHUNK_OVERLAP = 1024
EVENT_GAP = 40

KIND_NAME = "NAME"
KIND_AGE_SEX = "AGE_SEX"
KIND_EVENT_DATE = "EVENT_DATE"
KIND_STREET = "STREET"
KIND_PHONE = "PHONE"
KIND_CLINICAL = "CLINICAL"
# Kinds that warn when alone. A street part or clinical term alone is never a finding.
WARN_ALONE_KINDS = frozenset({KIND_NAME, KIND_AGE_SEX, KIND_EVENT_DATE})

# Generic clinical words only. No drug or disease names, by decision.
CLINICAL_TERMS: tuple[str, ...] = (
    "diagnosis", "diagnoses", "diagnosed", "presented with", "presents with",
    "presenting with", "chief complaint", "complains of", "complained of", "admitted",
    "admission", "discharged", "discharge summary", "history of", "past medical history",
    "assessment", "medication", "medications", "prescribed", "prognosis", "symptom",
    "symptoms", "treatment plan", "treated for", "treated with", "hospitalized",
    "surgery", "surgical", "biopsy", "lab results", "vital signs", "vitals",
    "blood pressure", "allergic to", "allergies", "dosage", "clinical notes",
    "progress note", "inpatient", "outpatient",
)
# First words that mark a heading or placeholder, never a person.
NAME_STOPWORDS = frozenset({
    "summary", "data", "record", "records", "table", "registry", "model", "the", "a", "an",
    "this", "that", "none", "null", "unknown", "name", "names", "number", "id", "info",
    "information", "list", "type", "class", "object", "field", "value", "status", "report",
    "overview", "details", "history", "notes", "note", "service", "team", "user", "users",
    "group", "member", "members", "patient", "patients", "and", "of", "for", "in", "is",
    "not", "tbd", "redacted",
})

# Words that show a value is a form, team or system name and not a person. A name value
# holding one of these is handled at ask, not deny.
NAME_ASK_WORDS = frozenset({
    "form", "forms", "platform", "team", "teams", "intake", "portal", "system", "app",
    "application", "page", "dashboard", "workflow", "queue", "process", "program",
    "pipeline", "engineering", "support", "survey", "template", "review", "project",
    "service", "services", "department", "committee", "board", "channel",
})

_LETTER_UP = "A-ZÀ-ÖØ-Þ"
_LETTER_ANY = "A-Za-zÀ-ÖØ-öø-ÿ"
_NAME_WORD = "[" + _LETTER_UP + "][" + _LETTER_ANY + "'\\-]" + _repeat(1, WORD_MAX)
_LOOSE_WORD = "[" + _LETTER_ANY + "][" + _LETTER_ANY + "'\\-]" + _repeat(1, WORD_MAX)
_NAME_VALUE = (_NAME_WORD + r"(?:,?\s" + _repeat(1, SPACE_RUN_MAX) + _NAME_WORD + r")"
               + _repeat(1, NAME_EXTRA_WORDS_MAX))
_NAME_LABEL = (r"(?i:(?<![A-Za-z])(?:patient|member|pt)(?:[\s_]" + _repeat(0, SPACE_OPT_MAX)
               + r"name)?)" + r"[\"']?\s" + _repeat(0, SPACE_OPT_MAX) + r"[:=]\s"
               + _repeat(0, VALUE_SPACE_MAX) + r"[\"']?(?P<value>" + _NAME_VALUE + r")")
_LOOSE_NAME_LABEL = (r"(?i:(?<![A-Za-z])(?:patient|member|pt)[\s_]" + _repeat(0, SPACE_OPT_MAX)
                     + r"name)" + r"[\"']?\s" + _repeat(0, SPACE_OPT_MAX) + r"[:=]\s"
                     + _repeat(0, VALUE_SPACE_MAX) + r"[\"']?(?P<value>" + _LOOSE_WORD
                     + r"(?:,?\s" + _repeat(1, SPACE_RUN_MAX) + _LOOSE_WORD + r")"
                     + _repeat(1, NAME_EXTRA_WORDS_MAX) + r")")
_BARE_LABEL_VALUE = (r"(?i:(?<![A-Za-z])(?:patient|member|pt))[\"']?\s" + _repeat(0, SPACE_OPT_MAX)
                     + r":\s" + _repeat(0, VALUE_SPACE_MAX) + r"[\"']?"
                     + r"(?P<value>" + _NAME_VALUE + r")")
_TITLE_NAME = (r"(?i:(?<![A-Za-z])(?:Mr|Mrs|Ms|Mx)\b)\.?\s" + _repeat(1, SPACE_RUN_MAX)
               + r"(?P<value>" + _NAME_WORD + r"(?:\s" + _repeat(1, SPACE_RUN_MAX) + _NAME_WORD + r")?)")
_AGE_NUM = r"(?<![\d.])\d" + _repeat(1, AGE_DIGITS_MAX) + r"(?![\d.])"
_SEX_WORD = r"(?:male|female|man|woman|boy|girl|gentleman|lady)\b"
_AGE_SEX = (r"(?:" + _AGE_NUM + r"[\s\-]" + _repeat(1, SPACE_RUN_MAX) + r"(?:years?|yrs?)[\s\-]"
            + _repeat(1, SPACE_RUN_MAX) + r"old[\s,\-]" + _repeat(1, SPACE_RUN_MAX) + _SEX_WORD
            + r"|" + _AGE_NUM + r"\s" + _repeat(0, SPACE_SHORT_MAX) + r"yo\s" + _repeat(1, SPACE_RUN_MAX)
            + _SEX_WORD + r"|" + _AGE_NUM + r"\s" + _repeat(0, SPACE_SHORT_MAX) + r"(?:y/o|y\.o\.)(?:\s"
            + _repeat(1, SPACE_RUN_MAX) + _SEX_WORD + r")?)")
_ANY_DATE = r"(?:" + _DATE + r"|" + _MONTH_DATE + r")"
_EVENT_WORD = (r"(?<![A-Za-z0-9_])(?:admit(?:ted)?|admission|discharged?|seen|visit|surgery"
               r"|procedure)(?![A-Za-z0-9_])")
_GAP = (r"(?:[^\n]{0," + str(EVENT_GAP) + r"}?|[^\n]{0," + str(EVENT_GAP) + r"}\n[^\n]{0,"
        + str(EVENT_GAP) + r"}?)")
_SAME_LINE_GAP = r"[^\n]{0," + str(EVENT_GAP) + r"}?"
_EVENT_DATE = (r"(?:" + _EVENT_WORD + _GAP + _ANY_DATE + r"|" + _ANY_DATE + _SAME_LINE_GAP + _EVENT_WORD + r")")
_STREET_PART = (r"(?<!\w)\d" + _repeat(1, ADDRESS_NUMBER_MAX) + r"\s" + _repeat(1, SPACE_RUN_MAX)
                + r"(?:" + _WORD + r"\s" + _repeat(1, SPACE_RUN_MAX) + r")"
                + _repeat(1, ADDRESS_WORDS_MAX) + r"(?P<suffix>" + _STREET_SUFFIX + r")\b")
_CLINICAL = (r"(?<![A-Za-z0-9_])(?:"
             + "|".join((r"\s" + _repeat(1, SPACE_RUN_MAX)).join(re.escape(w) for w in t.split())
                        for t in CLINICAL_TERMS)
             + r")(?![A-Za-z0-9_])")

NAME_RULES = [re.compile(_NAME_LABEL), re.compile(_BARE_LABEL_VALUE)]
LOOSE_NAME_RULE = re.compile(_LOOSE_NAME_LABEL)
TITLE_NAME_RULE = re.compile(_TITLE_NAME)

# Nurse shorthand: pt or Pt, then a first and last name, no colon. The lookbehinds skip a
# letter, digit or path character before pt, and a number one to three spaces before it
# (12 pt Times New Roman).
_SHORTHAND_NAME = (r"(?<![A-Za-z0-9_.\-/])(?<!\d\s)(?<!\d\s\s)(?<!\d\s\s\s)[Pp]t\s" + _repeat(1, SPACE_RUN_MAX)
                   + r"(?P<value>" + _NAME_VALUE + r")")
SHORTHAND_NAME_RULE = re.compile(_SHORTHAND_NAME)

# The only diagnosed case in the county: a person singled out by where they live.
_ONLY_CASE = (r"(?i:\bonly\s" + _repeat(1, SPACE_RUN_MAX)
              + r"(?:(?:diagnosed|known|reported|documented|confirmed|recorded)\s" + _repeat(1, SPACE_RUN_MAX) + r")?"
              + r"(?:case|patient)\s" + _repeat(1, SPACE_RUN_MAX) + r"(?:in|of|within|at)\s" + _repeat(1, SPACE_RUN_MAX)
              + r"(?:(?:the|our|this|that)\s" + _repeat(1, SPACE_RUN_MAX) + r")?"
              + r"(?:county|town|city|village|hospital|clinic|ward|district|region|province|country|island|school"
              + r"|state\s" + _repeat(1, SPACE_RUN_MAX) + r"of\s" + _repeat(1, SPACE_RUN_MAX) + r"(?-i:[A-Z])[A-Za-z]*)\b)")
ONLY_CASE_RULE = re.compile(_ONLY_CASE)
AGE_SEX_RULE = re.compile(_AGE_SEX, re.IGNORECASE)
EVENT_DATE_RULE = re.compile(_EVENT_DATE, re.IGNORECASE)
STREET_PART_RULE = re.compile(_STREET_PART, re.IGNORECASE)
CLINICAL_RULE = re.compile(_CLINICAL, re.IGNORECASE)
_NAME_DIGITS = (r'(?P<value>' + _NAME_WORD + r'\s' + _repeat(1, SPACE_RUN_MAX) + _NAME_WORD + r')'
                r',?\s' + _repeat(1, SPACE_RUN_MAX) + r'\d' + _exact(BARE_ID_DIGITS) + r'(?![\d\-])')
NAME_DIGITS_RULE = re.compile(_NAME_DIGITS)

# TG-12 identifier rules. Each one is read by scan_other_identifiers.
NAME_STREET_OFFICE_TAIL = 40
ORG_WORDS = frozenset({
    "inc", "llc", "ltd", "corp", "corporation", "company", "co", "systems", "health", "hospital",
    "clinic", "center", "centre", "office", "offices", "headquarters", "hq", "university", "bank",
    "group", "labs", "partners",
})
# Case sensitive on purpose: the street suffix must be capitalized.
NAME_STREET_RULE = re.compile(r'(?P<value>' + _NAME_VALUE + r'),?[ \t]' + _repeat(1, SPACE_RUN_MAX)
                              + r'(?P<street>' + _STREET_PART + r')')
_ROW_SEP = r'["\']?[,\t]\s' + _repeat(0, SPACE_SHORT_MAX) + r'["\']?'
NAME_DATE_ROW_RULE = re.compile(
    r'^[ \t]' + _repeat(0, SPACE_RUN_MAX) + r'["\']?(?P<last>' + _NAME_WORD + r')' + _ROW_SEP
    + r'(?P<first>' + _NAME_WORD + r')' + _ROW_SEP + _DATE + r'(?!\d)', re.MULTILINE)
PHONE_QUOTED_RULE = re.compile(
    r'(?<=["\'])(?:\+?1)?[2-9]\d' + _exact(PHONE_AREA_TAIL_DIGITS) + r'[2-9]\d'
    + _exact(PHONE_EXCHANGE_DIGITS - 1) + r'\d' + _exact(PHONE_LINE_DIGITS) + r'(?=["\'])')
# Medicare beneficiary identifier letters: A to Z without S, L, O, I, B, Z.
MBI_LETTERS = "AC-HJKMNP-RT-Y"
_MBI_L = "[" + MBI_LETTERS + "]"
_MBI_LN = "[" + MBI_LETTERS + "0-9]"
MBI_RULE = re.compile(
    r'(?<![A-Za-z0-9_\-])[1-9]' + _MBI_L + _MBI_LN + r'\d(?P<mbi_dash>-?)' + _MBI_L + _MBI_LN + r'\d(?P=mbi_dash)'
    + _MBI_L + _exact(2) + r'\d' + _exact(2) + r'(?![A-Za-z0-9_\-])')
EMAIL_LOCAL_MAX = 64
EMAIL_LABEL_MAX = 63
EMAIL_LABELS_MAX = 8
EMAIL_TLD_MIN = 2
EMAIL_TLD_MAX = 24
EMAIL_RULE = re.compile(
    r'(?<![A-Za-z0-9._%+\-])[A-Za-z0-9._%+\-]' + _repeat(1, EMAIL_LOCAL_MAX) + r'@(?:[A-Za-z0-9\-]'
    + _repeat(1, EMAIL_LABEL_MAX) + r'\.)' + _repeat(1, EMAIL_LABELS_MAX) + r'[A-Za-z]'
    + _repeat(EMAIL_TLD_MIN, EMAIL_TLD_MAX) + r'(?![A-Za-z0-9\-])')
_OCTET = r'(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)'
# A letter before the first octet (v2.3.4.5) is a version, and a slash after the last (10.0.0.0/8)
# is a subnet; neither is a host address.
IPV4_RULE = re.compile(r'(?<![A-Za-z\d.])' + _OCTET + r'(?:\.' + _OCTET + r')' + _exact(3) + r'(?!\d|\.\d|/\d)')
USER_ID_DIGITS_MIN = 3
USER_ID_DIGITS_MAX = 20
# The id must be joined to its word by _ - = : or #. A bare space (member 10000) and the system
# uid word (uid=1000 in sshd, firewall and socket output) do not count.
USER_ID_RULE = re.compile(
    r'(?i:(?<![A-Za-z])(?:user|patient|member)(?:[\s_\-]?id)?)["\']?\s' + _repeat(0, SPACE_RUN_MAX)
    + r'[_\-=:#]\s' + _repeat(0, SPACE_RUN_MAX) + r'["\']?\d'
    + _repeat(USER_ID_DIGITS_MIN, USER_ID_DIGITS_MAX) + r'(?!\d)')
CARD_DIGITS_MIN = 13
CARD_DIGITS_MAX = 19
CARD_MC2_LOW = 2221
CARD_MC2_HIGH = 2720
CARD_FIRST_DIGITS = "3456"
CARD_RULE = re.compile(
    r'(?<![A-Za-z0-9_\-.])(?:\d' + _exact(4) + r'(?P<card_sep>[ \-])\d' + _exact(4)
    + r'(?P=card_sep)\d' + _exact(4) + r'(?P=card_sep)\d' + _repeat(1, 7)
    + r'|\d' + _exact(4) + r'[ \-]\d' + _exact(6) + r'[ \-]\d' + _repeat(4, 5)
    + r'|\d' + _repeat(CARD_DIGITS_MIN, CARD_DIGITS_MAX) + r')(?![A-Za-z0-9_\-]|\.\d)')
# A run of digits with no separator counts only with one of these words on its line, so barcodes,
# IMEIs, long phone numbers and ids that pass the Luhn check by chance stay quiet.
CARD_WORD_RULE = re.compile(r'(?<![A-Za-z])(?:cards?|visa|mastercard|amex|credit|debit|payment|pan|ccn)'
                            r'(?![A-Za-z])', re.IGNORECASE)


@dataclass(frozen=True)
class Clue:
    """One weak signal: its kind and where it sits in the scanned text."""

    kind: str
    start: int
    end: int


def _is_name(value: str) -> bool:
    """True unless the first word is a heading or placeholder word."""
    first = re.split(r"[\s,]", value, maxsplit=1)[0]
    return first.lower() not in NAME_STOPWORDS


def _value_level(value: str, strict: bool) -> Level | None:
    """DENY for a clear name, ASK for a doubtful one, None for a heading or placeholder."""
    if not _is_name(value):
        return None
    words = {w.lower() for w in re.split(r"[\s,]+", value)}
    if strict and not words & NAME_ASK_WORDS:
        return Level.DENY
    return Level.ASK


def _shorthand_level(value: str) -> Level | None:
    """ASK for a first and last name after pt. None for a heading, or a form, team or system name."""
    if not _is_name(value):
        return None
    words = {w.lower() for w in re.split(r"[\s,]+", value)}
    return None if words & NAME_ASK_WORDS else Level.ASK


def name_label_level(text: str) -> Level | None:
    """
    Level for a person name placed right after a patient style label, or None.
    Capitalized values deny unless a generic word (form, team) shows it is not a person.
    Lowercase values after an explicit name label only ask.
    """
    levels: list[Level] = []
    for rule in NAME_RULES:
        levels += [_value_level(m.group("value"), True) for m in rule.finditer(text)]
    levels += [_value_level(m.group("value"), False) for m in LOOSE_NAME_RULE.finditer(text)]
    levels += [_shorthand_level(m.group("value")) for m in SHORTHAND_NAME_RULE.finditer(text)]
    found = [lv for lv in levels if lv is not None]
    return min(found, key=lambda lv: LEVEL_RANK[lv]) if found else None


def _clues_for(rule: re.Pattern[str], kind: str, text: str, offset: int) -> set[Clue]:
    return {Clue(kind, offset + m.start(), offset + m.end()) for m in rule.finditer(text)}


def _title_name_clues(text: str, offset: int) -> set[Clue]:
    return {Clue(KIND_NAME, offset + m.start(), offset + m.end())
            for m in TITLE_NAME_RULE.finditer(text) if _is_name(m.group("value"))}


def _street_clues(text: str, offset: int) -> set[Clue]:
    """Street parts only count when the suffix is capitalized, so plain prose is skipped."""
    return {Clue(KIND_STREET, offset + m.start(), offset + m.end())
            for m in STREET_PART_RULE.finditer(text) if m.group("suffix")[0].isupper()}


def collect_clues(text: str, offset: int = 0) -> set[Clue]:
    """All clues in one piece of text, positions shifted by offset."""
    clues = _title_name_clues(text, offset) | _street_clues(text, offset)
    clues |= _clues_for(AGE_SEX_RULE, KIND_AGE_SEX, text, offset)
    clues |= _clues_for(EVENT_DATE_RULE, KIND_EVENT_DATE, text, offset)
    clues |= _clues_for(CLINICAL_RULE, KIND_CLINICAL, text, offset)
    clues |= _clues_for(LABELED_PHONE_RULE, KIND_PHONE, text, offset)
    clues |= _clues_for(BARE_PHONE_RULE, KIND_PHONE, text, offset)
    return clues


def iter_chunks(text: str) -> Iterator[tuple[int, str]]:
    """Yield (offset, piece) so no input is skipped. Pieces overlap by CHUNK_OVERLAP."""
    step = CHUNK_SIZE - CHUNK_OVERLAP
    for offset in range(0, max(len(text), 1), step):
        yield offset, text[offset:offset + CHUNK_SIZE]
        if offset + CHUNK_SIZE >= len(text):
            return


def _pairs_with(first: Clue, second: Clue) -> bool:
    """first starts no later than second. Different kinds that do not overlap pair."""
    return first.kind != second.kind and second.start >= first.end


def _has_partner(ordered: list[Clue], index: int) -> bool:
    """True when some clue within CONTEXT_WINDOW of ordered[index] pairs with it."""
    me = ordered[index]
    after = index + 1
    while after < len(ordered) and ordered[after].start - me.start <= CONTEXT_WINDOW:
        if _pairs_with(me, ordered[after]):
            return True
        after += 1
    before = index - 1
    while before >= 0 and me.start - ordered[before].start <= CONTEXT_WINDOW:
        if _pairs_with(ordered[before], me):
            return True
        before -= 1
    return False


def paired_clues(clues: set[Clue]) -> set[Clue]:
    """
    Clues that sit with a clue of a different kind inside CONTEXT_WINDOW characters.
    Clues whose text overlaps never pair, so one word cannot count twice. Each clue
    stops searching at its first partner, so dense mixed text stays fast.
    """
    ordered = sorted(clues, key=lambda c: (c.start, c.end, c.kind))
    return {clue for index, clue in enumerate(ordered) if _has_partner(ordered, index)}


def scan_context(texts: list[str]) -> list[Finding]:
    """
    NAME (deny) for a name after a patient label. CONTEXT (ask) for two clue kinds in one
    window. CONTEXT_CLUE (warn) for a lone name, age or event date clue. Large text is
    scanned in overlapping chunks.
    """
    found: set[Finding] = set()
    for text in map(normalize_text, texts):
        clues: set[Clue] = set()
        for offset, piece in iter_chunks(text):
            name_level = name_label_level(piece)
            if name_level is not None:
                found.add(Finding("NAME", name_level))
            clues |= collect_clues(piece, offset)
            if ONLY_CASE_RULE.search(piece):
                found.add(Finding("ONLY_CASE", _level_for("ONLY_CASE")))
        paired = paired_clues(clues)
        if paired:
            found.add(Finding("CONTEXT", _level_for("CONTEXT")))
        if any(c.kind in WARN_ALONE_KINDS for c in clues - paired):
            found.add(Finding("CONTEXT_CLUE", _level_for("CONTEXT_CLUE")))
    return sorted(found, key=lambda f: (LEVEL_RANK[f.level], f.label))


def _level_for(label: str) -> Level:
    return LABEL_LEVELS.get(label, DEFAULT_LEVEL)


def _structured_labels(texts: list[str]) -> set[str]:
    """COLUMN when any PHI column is found. The column name itself never becomes a label."""
    return {COLUMN_LABEL} if scan_structured(texts) else set()


def _ssn_word_in_window(text: str, lo: int, hi: int) -> bool:
    """
    True when a whole SSN word lies inside text[lo:hi]. The search runs one character
    past hi so the trailing letter check sees real text, and a match must end by hi.
    The leading check already sees real text before lo.
    """
    return any(m.end() <= hi for m in SSN_WORD_RULE.finditer(text, lo, min(len(text), hi + 1)))


def scan_ssn_shapes(texts: list[str]) -> set[str]:
    """
    SSN for a dashed SSN shape with an SSN word within SSN_WORD_WINDOW characters on
    either side. SSN_UNLABELED for a shape with no word nearby. NAME_DIGITS for two
    capitalized name words followed by nine bare digits.
    """
    found: set[str] = set()
    for text in map(normalize_text, texts):
        for shape in SSN_SHAPE_RULE.finditer(text):
            start = max(0, shape.start() - SSN_WORD_WINDOW)
            near_word = _ssn_word_in_window(text, start, shape.end() + SSN_WORD_WINDOW)
            found.add("SSN" if near_word else "SSN_UNLABELED")
        if any(_is_name(m.group("value")) for m in NAME_DIGITS_RULE.finditer(text)):
            found.add("NAME_DIGITS")
    return found


PERCENT_ESCAPE_RULE = re.compile(r"%[0-9A-Fa-f]{2}")
BASE64_MIN_CHARS = 24
BASE64_CLASS = r"A-Za-z0-9+/_\-"
# The class repeat has no upper bound on purpose. The lookbehind stops a match from
# restarting inside a token, so the cost stays linear (1 MB of A then === took 1.0 s).
# The speed tests in test_phi_safety_speed.py pin this.
BASE64_TOKEN_RULE = re.compile(
    r"(?<![" + BASE64_CLASS + r"])[" + BASE64_CLASS + r"]{" + str(BASE64_MIN_CHARS) + r",}={0,2}(?![" + BASE64_CLASS + r"=])"
)
CONTROL_CHAR_RULE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
CONTROL_SHARE_DIVISOR = 10


def _percent_copy(text: str) -> str | None:
    """The text with percent escapes decoded and plus read as space, or None when it has none."""
    if not PERCENT_ESCAPE_RULE.search(text):
        return None
    copy = urllib.parse.unquote_plus(text)
    return copy if copy != text else None


def _base64_text(token: str) -> str | None:
    """The UTF-8 text inside a base64 token (standard or URL safe, padding optional), or None."""
    body = token.rstrip("=").replace("-", "+").replace("_", "/")
    if len(body) % 4 == 1:
        return None
    body += "=" * (-len(body) % 4)
    try:
        text = base64.b64decode(body, validate=True).decode("utf-8")
    except (binascii.Error, ValueError):
        return None
    if not text:
        return None
    controls = len(text) - len(CONTROL_CHAR_RULE.sub("", text))
    if controls * CONTROL_SHARE_DIVISOR > len(text):
        return None
    return text


def decoded_texts(texts: list[str]) -> list[str]:
    """
    Extra texts built from the given ones: a percent decoded copy, and the text inside each
    distinct base64 token. One layer only: the result is never passed back through here.
    """
    extra: list[str] = []
    seen: set[str] = set()
    for text in map(normalize_text, texts):
        copy = _percent_copy(text)
        if copy is not None:
            extra.append(copy)
        for match in BASE64_TOKEN_RULE.finditer(text):
            token = match.group(0)
            if token in seen:
                continue
            seen.add(token)
            decoded = _base64_text(token)
            if decoded is not None:
                extra.append(decoded)
    return extra


def _luhn_ok(digits: str) -> bool:
    """True when the digits pass the Luhn check: double every second digit from the right."""
    total = 0
    for index, char in enumerate(reversed(digits)):
        value = int(char)
        if index % 2:
            value *= 2
            if value > 9:
                value -= 9
        total += value
    return total % 10 == 0


def _card_like(raw: str) -> bool:
    """True for a card number: 13 to 19 digits, a card prefix, and a valid Luhn check digit."""
    digits = re.sub(r"\D", "", raw)
    if not CARD_DIGITS_MIN <= len(digits) <= CARD_DIGITS_MAX:
        return False
    if digits[0] not in CARD_FIRST_DIGITS and not CARD_MC2_LOW <= int(digits[:4]) <= CARD_MC2_HIGH:
        return False
    return _luhn_ok(digits)


def _line_bounds(text: str, start: int, end: int) -> tuple[int, int]:
    """Start of the line holding start, and end of the line holding end."""
    low = text.rfind("\n", 0, start) + 1
    high = text.find("\n", end)
    return low, (len(text) if high < 0 else high)


def _card_found(text: str) -> bool:
    """
    True for a card number. A grouped number counts alone. A run with no separator counts only
    with a card word on its line. Each line is searched for the word once.
    """
    word_line_end = -1
    word_on_line = False
    for match in CARD_RULE.finditer(text):
        raw = match.group(0)
        if not _card_like(raw):
            continue
        if not raw.isdigit():
            return True
        if match.start() > word_line_end:
            low, word_line_end = _line_bounds(text, match.start(), match.end())
            word_on_line = CARD_WORD_RULE.search(text, low, word_line_end) is not None
        if word_on_line:
            return True
    return False


def _name_street(text: str) -> bool:
    """True for a person name then a street on one line, unless a full address or an office unit follows."""
    for match in NAME_STREET_RULE.finditer(text):
        value = match.group("value")
        words = {w.lower().strip(".,") for w in re.split(r"[\s,]+", value)}
        if not _is_name(value) or words & NAME_ASK_WORDS or words & ORG_WORDS:
            continue
        if "\n" in match.group(0) or ADDRESS_RULE.match(text, match.start("street")):
            continue
        tail_end = min(len(text), match.end() + NAME_STREET_OFFICE_TAIL)
        newline = text.find("\n", match.end(), tail_end)
        if OFFICE_WORD_RULE.search(text, match.end(), tail_end if newline < 0 else newline):
            continue
        return True
    return False


def _name_rows(text: str) -> bool:
    """True when a line starts with a last name, a first name and a date."""
    return any(_is_name(m.group("last")) and _is_name(m.group("first"))
               for m in NAME_DATE_ROW_RULE.finditer(text))


def _ip_user(text: str) -> bool:
    """True when an IPv4 address shares a line with a user id. Each line is searched once."""
    checked_until = -1
    for match in IPV4_RULE.finditer(text):
        if match.start() <= checked_until:
            continue
        low, high = _line_bounds(text, match.start(), match.end())
        checked_until = high
        if USER_ID_RULE.search(text, low, high):
            return True
    return False


def scan_other_identifiers(texts: list[str]) -> set[str]:
    """
    Labels for the TG-12 identifier rules, one pass per normalized text:
      NAME_STREET (ask): a person name then a street on one line, no full address, no office unit.
      NAME_ROWS (warn): a line of last name, first name and date.
      PHONE_UNLABELED (warn): a quoted ten digit phone with no separators.
      MBI (ask): a Medicare beneficiary identifier, plain or dashed.
      EMAIL (warn): an email address.
      IP_USER (ask): an IPv4 address and a user, patient or member id joined by _ - = : or # on one line.
      CARD (ask): a 13 to 19 digit number with a card prefix that passes the Luhn check, grouped
        or, when written as one run, with a card word on its line.
    """
    found: set[str] = set()
    for text in map(normalize_text, texts):
        checks = (
            ("NAME_STREET", _name_street(text)),
            ("NAME_ROWS", _name_rows(text)),
            ("PHONE_UNLABELED", PHONE_QUOTED_RULE.search(text) is not None),
            ("MBI", MBI_RULE.search(text) is not None),
            ("EMAIL", EMAIL_RULE.search(text) is not None),
            ("IP_USER", _ip_user(text)),
            ("CARD", _card_found(text)),
        )
        found.update(label for label, hit in checks if hit)
    return found


# Structured clinical formats (TG-11). Every repeat has an upper limit.
HL7_FIELD_MAX = 250
HL7_ID_FIELD_MAX = 2 * HL7_FIELD_MAX
DICOM_GAP_MAX = 20
DICOM_VALUE_MAX = 200
X12_ELEMENT_MAX = 60
TAG_CHARS_MAX = 500
TAG_ATTR_MAX = 300
BIRTH_DATE_DIGITS = 8

# Start of the text or of a line, or right after a written \r or \n escape (a message inside JSON).
_SEG_START = r"(?:(?<![^\r\n])|(?<=\\r)|(?<=\\n))"

# Segment ids, qualifiers and XML element names are case sensitive in these formats.
HL7_PID_RULE = re.compile(
    _SEG_START + r"[ \t]" + _repeat(0, SPACE_RUN_MAX) + r"PID\|[^|\r\n]" + _repeat(0, HL7_FIELD_MAX)
    + r"\|[^|\r\n]" + _repeat(0, HL7_FIELD_MAX) + r"\|(?P<value>[^|\r\n]" + _repeat(1, HL7_ID_FIELD_MAX) + r")")
# The first component of one PID-3 repeat: components split on ^ and subcomponents on &. Leading
# characters that are not a letter, digit or separator are skipped; an empty first component fails.
HL7_ID_COMPONENT_RULE = re.compile(r"[^A-Za-z0-9^&]*(?P<id>[A-Za-z0-9][^^&]*)")
# Patient tags in group 0010 that DICOM PS3.15 Table E.1-1 lists for removal or replacement:
# 0010 name, 0020 ID, 0030 birth date, 1000 other IDs, 1001 other names, 1005 birth name,
# 1040 address, 1060 mother's birth name, 2154 telephone numbers.
DICOM_PATIENT_TAGS: tuple[str, ...] = ("0010", "0020", "0030", "1000", "1001", "1005", "1040", "1060", "2154")
DICOM_PATIENT_RULE = re.compile(
    r"\(0010,\s?(?:" + "|".join(DICOM_PATIENT_TAGS) + r")\)[^\[\n]" + _repeat(0, DICOM_GAP_MAX)
    + r"\[(?P<value>[^\]\n]" + _repeat(1, DICOM_VALUE_MAX) + r")\]")
X12_NAME_RULE = re.compile(
    r"(?<![A-Za-z0-9])NM1\*(?:IL|QC)\*1\*(?P<value>[A-Za-z][^*~\r\n]" + _repeat(0, X12_ELEMENT_MAX) + r")")
X12_BIRTH_RULE = re.compile(r"(?<![A-Za-z0-9])DMG\*D8\*(?P<value>\d" + _exact(BIRTH_DATE_DIGITS) + r")(?!\d)")
BIRTH_TIME_RULE = re.compile(
    r"<(?:[A-Za-z][A-Za-z0-9._\-]" + _repeat(0, WORD_MAX) + r":)?birthTime\b[^<>]" + _repeat(0, TAG_ATTR_MAX)
    + r"?(?<![\w-])value\s" + _repeat(0, SPACE_OPT_MAX) + r"=\s" + _repeat(0, SPACE_OPT_MAX)
    + r"[\"'](?P<value>\d" + _exact(BIRTH_DATE_DIGITS) + r")")
MARKUP_TAG_RULE = re.compile(r"<[A-Za-z/!?][^<>]" + _repeat(0, TAG_CHARS_MAX) + r">")
CLOSING_TAG_RULE = re.compile(
    r"</[A-Za-z][A-Za-z0-9:._\-]" + _repeat(0, WORD_MAX) + r"\s" + _repeat(0, SPACE_OPT_MAX) + r">")

FORMAT_PLACEHOLDER_WORDS = frozenset({
    "anonymized", "anonymised", "anonymous", "anon", "removed", "redacted", "deidentified", "unknown",
    "none", "null", "test", "patient", "sample", "example", "dummy", "placeholder",
})
# Each row: a literal that must be in the text before the rule runs, the rule, the label.
FORMAT_RULES: tuple[tuple[str, re.Pattern[str], str], ...] = (
    ("PID|", HL7_PID_RULE, "HL7_PID"),
    ("(0010,", DICOM_PATIENT_RULE, "DICOM_PATIENT"),
    ("NM1*", X12_NAME_RULE, "X12_NAME"),
    ("DMG*", X12_BIRTH_RULE, "DOB"),
    ("birthTime", BIRTH_TIME_RULE, "DOB"),
)


def _format_placeholder(value: str) -> bool:
    """True for a value with no letter or digit, one repeated character, or only placeholder words."""
    chars = re.sub(r"[^A-Za-z0-9]", "", value).lower()
    if len(set(chars)) <= 1:
        return True
    words = [w for w in re.split(r"[^a-z0-9]+", value.lower()) if w]
    return all(w in FORMAT_PLACEHOLDER_WORDS for w in words)


def _format_value_counts(label: str, value: str) -> bool:
    """True when a matched value is real. For HL7_PID the value is all of PID-3: any repeat counts."""
    if label != "HL7_PID":
        return not _format_placeholder(value)
    for repeat in value.split("~"):
        component = HL7_ID_COMPONENT_RULE.match(repeat)
        if component and not _format_placeholder(component.group("id")):
            return True
    return False


def scan_format_rules(texts: list[str]) -> set[str]:
    """
    Labels for the TG-11 structured format rules, all deny:
      HL7_PID: an HL7 v2 PID segment whose PID-3 has a repeat with a filled first component.
      DICOM_PATIENT: a DICOM dump line for a patient tag with a bracketed value.
      X12_NAME: an X12 NM1 subscriber (IL) or patient (QC) person name.
      DOB: an X12 DMG D8 birth date, or a C-CDA birthTime value.
    A placeholder value does not count. A label already found is not searched again.
    """
    found: set[str] = set()
    for text in map(normalize_text, texts):
        for literal, rule, label in FORMAT_RULES:
            if label in found or literal not in text:
                continue
            for match in rule.finditer(text):
                if _format_value_counts(label, match.group("value")):
                    found.add(label)
                    break
    return found


def markup_free_texts(texts: list[str]) -> list[str]:
    """
    A copy of each text that holds a closing tag, with every markup tag replaced by one space,
    so a value split across cells or elements reads as one line. Built from the original texts
    only: never called on its own output or on decoded texts.
    """
    extra: list[str] = []
    for text in map(normalize_text, texts):
        if CLOSING_TAG_RULE.search(text):
            extra.append(MARKUP_TAG_RULE.sub(" ", text))
    return extra


def scan_levels(texts: list[str]) -> list[Finding]:
    """
    All findings with levels, strongest first, then by label. Covers the labeled
    patterns and the structured column checks. Duplicate labels are reported once.
    Decoded copies (percent escapes, base64 tokens) are scanned as well as the originals.
    scan_other_identifiers adds the TG-12 rules (name and street, name rows, quoted phone,
    Medicare id, email, IP with user id, card).
    Markup free copies of texts with a closing tag are scanned too, and scan_format_rules adds
    the TG-11 rules (HL7 PID, DICOM patient tags, X12 names and birth dates, C-CDA birthTime).
    """
    texts = texts + decoded_texts(texts) + markup_free_texts(texts)
    labels = (set(scan_for_phi(texts)) | _structured_labels(texts) | scan_phone_labels(texts)
              | scan_ssn_shapes(texts) | scan_office_addresses(texts) | scan_other_identifiers(texts)
              | scan_format_rules(texts))
    findings = {Finding(label, _level_for(label)) for label in labels}
    findings.update(scan_context(texts))
    return sorted(findings, key=lambda f: (LEVEL_RANK[f.level], f.label))


def strongest_level(findings: list[Finding]) -> Level | None:
    """The strongest level among the findings, or None when there are none."""
    if not findings:
        return None
    return min((f.level for f in findings), key=lambda lv: LEVEL_RANK[lv])


PRE_TOOL_EVENT = "PreToolUse"


def level_summary(findings: list[Finding]) -> str:
    """Rule labels with their level, for example 'PHONE (ask)'. Never the matched text."""
    return ", ".join(f"{f.label} ({f.level.value})" for f in findings)


def _sources_text(sources: list[tuple[str, list[Finding]]]) -> str:
    return "; ".join(f"{name}: {level_summary(found)}" for name, found in sources if found)


def pre_tool_decision(sources: list[tuple[str, list[Finding]]]) -> dict | None:
    """
    PreToolUse output for findings grouped by source name, or None when there are none.
    deny blocks. ask makes Claude Code prompt the user. warn carries no permission
    decision, so the normal permission flow still runs; it only adds a visible
    systemMessage and context for Claude.
    """
    flat = [f for _, found in sources for f in found]
    level = strongest_level(flat)
    if level is None:
        return None
    text = _sources_text(sources)
    if level is Level.WARN:
        note = f"PHI signal (warn level) in {text}. The action was allowed. Check it before relying on it."
        return {"systemMessage": note,
                "hookSpecificOutput": {"hookEventName": PRE_TOOL_EVENT, "additionalContext": note}}
    if level is Level.ASK:
        reason = f"Possible PHI in {text}. Approve only if the content is synthetic or safe."
    else:
        reason = f"PHI detected in {text}. Remove patient identifiers before this runs."
    return {"hookSpecificOutput": {"hookEventName": PRE_TOOL_EVENT,
                                   "permissionDecision": level.value,
                                   "permissionDecisionReason": reason}}


def phi_column(name: object) -> bool:
    """True if a column name looks like a PHI field (case and separator insensitive)."""
    if not isinstance(name, str):
        return False
    norm = re.sub(r'[\s_\-]', '', name.lower())
    return any(token in norm for token in PHI_COLUMN_TOKENS)


def _has_value(value: object) -> bool:
    return value not in (None, "", [], {})


def _scan_json_node(node: object, found: set[str], depth: int = 0) -> None:
    """
    Flag PHI columns only when paired with data:
      - dict key that is a PHI column name holding a non-empty scalar value (JSON rows)
      - Statement API: manifest.schema.columns names + non-empty result.data_array
    Metadata ({"name": "mrn", "type_name": ...}) never matches: the name is a value, not a key.
    """
    if depth > 20:
        return
    if isinstance(node, list):
        for item in node:
            _scan_json_node(item, found, depth + 1)
        return
    if not isinstance(node, dict):
        return
    columns = ((node.get("manifest") or {}).get("schema") or {}).get("columns") or []
    rows = (node.get("result") or {}).get("data_array") or []
    if columns and rows:
        found.update(f"COLUMN:{c.get('name')}" for c in columns if isinstance(c, dict) and phi_column(c.get("name")))
    for key, value in node.items():
        # Dotted keys are properties (spark.sql.statistics.colStats.<col>...), never row columns.
        if "." not in key and phi_column(key) and _has_value(value) and not isinstance(value, (dict, list)):
            found.add(f"COLUMN:{key}")
        elif isinstance(value, (dict, list)):
            _scan_json_node(value, found, depth + 1)


def _split_row(line: str) -> list[str]:
    """Split a CLI table row on pipes, tabs, commas, or runs of 2+ spaces."""
    cells = re.split(r'\s*\|\s*|\t|,|\s{' + str(CLI_COLUMN_MIN_SPACES) + r',}', line.strip().strip('|'))
    return [c.strip() for c in cells if c.strip()]


def _scan_text_table(text: str, found: set[str]) -> None:
    """
    First multi-column line is the header; flag its PHI column names if a data row follows.
    Only the first such line counts, so schema listings (DESCRIBE: col_name / mrn string)
    are not mistaken for data: their header is col_name, not mrn.
    """
    lines = [ln for ln in text.splitlines() if ln.strip() and not re.fullmatch(r'[\s\-+=|:]+', ln)]
    for i, line in enumerate(lines[:-1]):
        header = _split_row(line)
        if len(header) < MIN_HEADER_COLUMNS:
            continue
        if not all(HEADER_CELL.fullmatch(h) for h in header):
            return
        phi_cols = [h for h in header if phi_column(h)]
        if phi_cols and len(_split_row(lines[i + 1])) >= MIN_HEADER_COLUMNS:
            found.update(f"COLUMN:{h}" for h in phi_cols)
        return


def scan_structured(texts: list[str]) -> list[str]:
    """PHI column findings from JSON payloads and CLI tables inside the given texts."""
    found: set[str] = set()
    for text in texts:
        stripped = text.strip()
        if stripped[:1] in ("{", "["):
            try:
                _scan_json_node(json.loads(stripped), found)
                continue
            except (ValueError, RecursionError):
                pass
        _scan_text_table(text, found)
    return sorted(found)


def _collect(node: object, parts: list[str]) -> None:
    """Walk a tool_response of any shape and append every text value found."""
    if isinstance(node, str):
        parts.append(node)
    elif isinstance(node, list):
        for item in node:
            _collect(item, parts)
    elif isinstance(node, dict):
        for key in TEXT_KEYS:
            if key in node:
                _collect(node[key], parts)
        # Read tool nests file text: {"type": "text", "file": {"content": ...}}
        if isinstance(node.get("file"), dict):
            _collect(node["file"].get("content"), parts)


def collect_texts(tool_response: object) -> list[str]:
    """Structured text values from a tool_response (stdout, stderr, file content, MCP text)."""
    parts: list[str] = []
    _collect(tool_response, parts)
    return [p for p in parts if p and p.strip()]


def extract_response_texts(tool_response: object) -> list[str]:
    """
    Texts to scan from a PostToolUse tool_response.
    Structured extraction first, then the full serialized response as a fallback
    so unknown or future payload shapes are still scanned.
    """
    parts = collect_texts(tool_response)
    try:
        parts.append(json.dumps(tool_response, ensure_ascii=False))
    except (TypeError, ValueError):
        parts.append(str(tool_response))
    return [p for p in parts if p and p.strip()]
