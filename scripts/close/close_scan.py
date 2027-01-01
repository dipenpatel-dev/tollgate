#!/usr/bin/env python3
# Module:      close_scan.py
# Description: Secret and PHI scan of the files a close wrote. Prints path, line and label only.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       Reads the files named on the command line. Writes nothing.
# Version:     1.0
# ChangeLog:
#   Initial version (TG-21, B-06)
"""Usage:
    close_scan.py FILE...

Each line goes through the shared vault_write_scan (secret labels and blocking PHI labels) plus
EXTRA_PATTERNS with word boundaries. The weak label list is ignored, so the bare word "patient"
is never a finding. Output is `PATH:LINE LABEL` per finding and never any matched text.
Exit codes: 0 clean, 1 a finding or an unreadable file, 2 no files given.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sync"))

from _common import EXIT_FAIL, EXIT_OK, EXIT_USAGE, emit  # noqa: E402

EXTRA_PATTERNS = (
    ("SLACK_TOKEN", re.compile(r"\bxoxb-[A-Za-z0-9-]{10,}")),
    ("MRN", re.compile(r"\bMRN[:\s#]?\d{6,10}\b")),
)
LABEL_SUFFIX = re.compile(r"\s*\((?:deny|ask)\)$")


class Finding(NamedTuple):
    line: int
    label: str


def _line_labels(line: str, scanner) -> list[str]:
    """Labels for one line, without duplicates, in first seen order."""
    result = scanner.scan_text(line)
    labels = list(result.redacted) + [LABEL_SUFFIX.sub("", item) for item in result.phi]
    labels += [name for name, pattern in EXTRA_PATTERNS if pattern.search(line)]
    return list(dict.fromkeys(labels))


def scan_file(path: Path) -> list[Finding]:
    """Findings for one file. Raises OSError or UnicodeDecodeError when it cannot be read."""
    import vault_write_scan  # imported late so a missing hook module is a scan error, not an import error

    findings: list[Finding] = []
    text = path.read_text(encoding="utf-8")
    for number, line in enumerate(text.splitlines(), start=1):
        for label in _line_labels(line, vault_write_scan):
            findings.append(Finding(number, label))
    return findings


def main(argv: list[str]) -> int:
    if not argv:
        emit("usage: close_scan.py FILE...")
        return EXIT_USAGE
    status = EXIT_OK
    for name in argv:
        try:
            findings = scan_file(Path(name))
        except (OSError, UnicodeDecodeError):
            emit("%s unreadable" % name)
            status = EXIT_FAIL
            continue
        except Exception:
            emit("%s scan unavailable" % name)
            status = EXIT_FAIL
            continue
        for item in findings:
            emit("%s:%d %s" % (name, item.line, item.label))
            status = EXIT_FAIL
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
