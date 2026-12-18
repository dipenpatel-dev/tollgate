"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: prove no benchmark source file holds a PHI shaped literal
Ticket: none (Tollgate is not Jira tracked)
ChangeLog:
  - Created. The case files must build every fake value from parts at run
    time. This scans each source file with the real detector and fails on any
    finding, so the repo never holds a PHI shaped value in plain text.

Run: python3 tests/benchmark/check_source_clean.py
"""

from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "hooks"))

from phi_patterns import scan_levels  # noqa: E402


def main() -> int:
    bad = 0
    for name in sorted(os.listdir(HERE)):
        if not name.endswith((".py", ".md", ".json")):
            continue
        with open(os.path.join(HERE, name), encoding="utf8") as f:
            findings = scan_levels([f.read()])
        if findings:
            bad += 1
            print(f"{name}: {len(findings)} finding(s): " + ", ".join(sorted({x.label for x in findings})))
    print("source files clean" if not bad else f"{bad} file(s) with findings")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
