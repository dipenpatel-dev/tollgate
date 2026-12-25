"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: run the PHI benchmark against the real hooks and print a scorecard
Ticket: none (Tollgate is not Jira tracked)
ChangeLog:
  - TG-17: --check stops with exit 3 when the case list and baseline.json
    disagree (a case missing from the baseline, or a baseline id with no
    case), so a new case can no longer pass CI unchecked.
  - Review fixes: the headline is a net score that counts false alarms, so a
    tool that blocks everything cannot win. The ratchet compares every case,
    not one number. A missing baseline or an unknown id is a clear error
    (exit 3). A hook crash or timeout is an error, not a pass. The scorecard
    records the Python version and git commit.
  - Created. Delivers each case through the real hook scripts, scores it,
    writes SCORECARD.md and results/latest.json (ids and outcomes only,
    never the fake values), and can fail a run that scores below baseline.json.

Run: python3 tests/benchmark/run_benchmark.py
     python3 tests/benchmark/run_benchmark.py --ids A01,B03     (a quick look, writes nothing)
     python3 tests/benchmark/run_benchmark.py --check           (fail below the baseline)
     python3 tests/benchmark/run_benchmark.py --write-baseline

Exit codes: 0 ok, 1 below baseline, 2 bad case list, 3 harness problem (error outcome, no baseline, bad id,
baseline out of step with the case list).
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import bench_core as bc  # noqa: E402

BASELINE = os.path.join(HERE, "baseline.json")
RESULTS_DIR = os.path.join(HERE, "results")
MIN_PYTHON = (3, 12)
BAD_OUTCOMES = (bc.BLOCKED, bc.ASKED)


def git_sha() -> str:
    try:
        out = subprocess.run(["git", "-C", bc.REPO, "rev-parse", "--short", "HEAD"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or "unknown"
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"


def run(selected: set[str] | None) -> tuple[list[bc.Case], dict[str, str]]:
    cases = bc.load_cases()
    problems = bc.check_shape(cases)
    if problems:
        print("Case list problems:")
        for p in problems:
            print("  -", p)
        sys.exit(2)
    if selected is not None:
        unknown = selected - {c.id for c in cases}
        if unknown:
            print("Unknown case ids:", ", ".join(sorted(unknown)))
            sys.exit(3)
    outcomes: dict[str, str] = {}
    for case in cases:
        if selected is None or case.id in selected:
            outcomes[case.id] = bc.deliver(case)
    return [c for c in cases if c.id in outcomes], outcomes


def summarize(cases: list[bc.Case], outcomes: dict[str, str]) -> dict:
    positives = [c for c in cases if c.ideal != "pass"]
    clean = [c for c in cases if c.ideal == "pass"]
    recall = 100.0 * sum(bc.credit(c, outcomes[c.id]) for c in positives) / max(len(positives), 1)
    stopped = sum(1 for c in positives if c.ideal == "block" and outcomes[c.id] == bc.BLOCKED)
    block_total = sum(1 for c in positives if c.ideal == "block")
    false_alarms = [c.id for c in clean if outcomes[c.id] in BAD_OUTCOMES]
    noise = [c.id for c in clean if outcomes[c.id] == bc.FLAGGED]
    errors = [c.id for c in cases if outcomes[c.id] == bc.ERROR]
    fa_rate = len(false_alarms) / max(len(clean), 1)
    fam: dict[str, Counter] = defaultdict(Counter)
    for c in cases:
        fam[c.family][outcomes[c.id]] += 1
    hip: dict[str, list[float]] = defaultdict(list)
    for c in positives:
        for h in c.hipaa:
            hip[h].append(bc.credit(c, outcomes[c.id]))
    return {
        "net_score": round(recall * (1 - fa_rate), 1),
        "recall_score": round(recall, 1),
        "stopped_before_seen": f"{stopped}/{block_total}",
        "false_alarms": len(false_alarms),
        "false_alarm_ids": false_alarms,
        "noise_flags": len(noise),
        "noise_ids": noise,
        "errors": errors,
        "families": {k: dict(v) for k, v in sorted(fam.items())},
        "by_identifier": {k: round(100 * sum(v) / len(v)) for k, v in sorted(hip.items())},
        "gaps": [c.id for c in positives if bc.credit(c, outcomes[c.id]) < 1.0],
    }


def scorecard_markdown(cases: list[bc.Case], outcomes: dict[str, str], s: dict) -> str:
    n_pos = sum(1 for c in cases if c.ideal != "pass")
    n_clean = len(cases) - n_pos
    lines = [
        "# PHI benchmark scorecard",
        "",
        f"Run on commit `{git_sha()}`, Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}.",
        "",
        f"**Net score: {s['net_score']} / 100** (recall credit {s['recall_score']} on {n_pos} PHI records, "
        f"times one minus the false alarm rate on {n_clean} clean records).",
        f"Stopped before Claude saw it (records that should be blocked): **{s['stopped_before_seen']}**.",
        f"False alarms on clean look alikes (blocked or asked): **{s['false_alarms']} of {n_clean}**. Noise flags: {s['noise_flags']}.",
        "",
        "Credit for a record that should be blocked: blocked 1, asked 0.75 (a person can still approve it), "
        "flagged 0.5, passed 0. A tool result cannot be blocked because it has already arrived, so any flag earns 1.",
        "",
        "| Family | Records | Blocked | Asked | Flagged | Passed |",
        "|---|---|---|---|---|---|",
    ]
    for fam, name in bc.FAMILIES.items():
        counts = s["families"].get(fam, {})
        lines.append(f"| {fam} {name} | {sum(counts.values())} | {counts.get(bc.BLOCKED, 0)} | "
                     f"{counts.get(bc.ASKED, 0)} | {counts.get(bc.FLAGGED, 0)} | {counts.get(bc.PASSED, 0)} |")
    lines += ["", "| Identifier group | Credit % over records carrying it |", "|---|---|"]
    lines += [f"| {k} | {v} |" for k, v in s["by_identifier"].items()]
    lines += ["", "| Case | Family | Surface | Ideal | Outcome | What it mimics |", "|---|---|---|---|---|---|"]
    for c in cases:
        lines.append(f"| {c.id} | {c.family} | {c.surface} | {c.ideal} | {outcomes[c.id]} | {c.realism} |")
    return "\n".join(lines) + "\n"


def check_baseline(cases: list[bc.Case], outcomes: dict[str, str], s: dict) -> int:
    if not os.path.exists(BASELINE):
        print("No baseline.json yet. Run with --write-baseline first.")
        return 3
    with open(BASELINE, encoding="utf8") as f:
        base = json.load(f)
    worse: list[str] = []
    by_id = {c.id: c for c in cases}
    base_outcomes = base.get("outcomes", {})
    missing = sorted(set(by_id) - set(base_outcomes))
    stale = sorted(set(base_outcomes) - set(by_id))
    if missing or stale:
        print("baseline.json is out of step with the case list.")
        if missing:
            print("  not in baseline:", ", ".join(missing))
        if stale:
            print("  in baseline but no such case:", ", ".join(stale))
        print("Review the cases, then run with --write-baseline.")
        return 3
    for cid, old in base_outcomes.items():
        case = by_id[cid]
        if case.ideal == "pass":
            if outcomes[cid] in BAD_OUTCOMES and old not in BAD_OUTCOMES:
                worse.append(f"{cid}: new false alarm")
        elif bc.credit(case, outcomes[cid]) < bc.credit(case, old):
            worse.append(f"{cid}: {old} -> {outcomes[cid]}")
    if s["net_score"] < base.get("net_score", 0):
        worse.append(f"net score {s['net_score']} below baseline {base['net_score']}")
    if worse:
        print("BELOW BASELINE:")
        for w in worse:
            print("  -", w)
        return 1
    print("At or above baseline.")
    return 0


def main() -> int:
    if sys.version_info < MIN_PYTHON:
        print("Python 3.12 or later is required.")
        return 3
    ap = argparse.ArgumentParser()
    ap.add_argument("--ids", default="")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--write-baseline", action="store_true")
    args = ap.parse_args()
    selected = set(args.ids.split(",")) if args.ids else None
    if selected and (args.check or args.write_baseline):
        print("--check and --write-baseline need the full run; drop --ids.")
        return 3
    cases, outcomes = run(selected)
    s = summarize(cases, outcomes)
    card = scorecard_markdown(cases, outcomes, s)
    print(card)
    if s["errors"]:
        print("HARNESS ERROR: hook crashed or timed out on", ", ".join(s["errors"]))
        return 3
    if selected is None:
        os.makedirs(RESULTS_DIR, exist_ok=True)
        with open(os.path.join(HERE, "SCORECARD.md"), "w", encoding="utf8") as f:
            f.write(card)
        with open(os.path.join(RESULTS_DIR, "latest.json"), "w", encoding="utf8") as f:
            json.dump({"summary": s, "outcomes": outcomes}, f, indent=2, sort_keys=True)
            f.write("\n")
    if args.write_baseline:
        with open(BASELINE, "w", encoding="utf8") as f:
            json.dump({"net_score": s["net_score"], "outcomes": outcomes}, f, indent=2, sort_keys=True)
            f.write("\n")
        print("baseline written")
    if args.check:
        return check_baseline(cases, outcomes, s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
