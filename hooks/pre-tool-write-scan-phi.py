#!/usr/bin/env python3
"""
Trigger: PreToolUse - Write|Edit|NotebookEdit
Scope: text content being written to disk by Write, Edit, and NotebookEdit tools
Action: scan content for PHI with scan_levels (MRN, SSN, DOB, address, phone, names, context clues)
TG-14: the target path (file_path, or notebook_path for NotebookEdit) is scanned too, as written and
with / \\ _ . + , ~ ( ) [ ] | and ; turned into spaces. Findings from it are reported under "file path".
deny level: prints JSON with hookEventName + permissionDecision:deny + permissionDecisionReason, exit 0
ask level: same shape with permissionDecision:ask, so Claude Code prompts the user
warn level: the write goes through the normal permission flow; prints a systemMessage and
additionalContext warning with no permissionDecision
Messages carry rule labels only, never the matched text
ChangeLog:
  - TG-14: also scans the target path (file_path and notebook_path), reported as "file path".
Fails closed: unreadable payload or any internal error denies the write (a broken PHI gate must not open)
If filter: none - matcher already limits scope; PHI scan is fast
"""

from __future__ import annotations

import json
import os
import re
import sys

HOOK_EVENT = "PreToolUse"
# Characters turned into spaces in the path copy, so a label and its value split by one of them
# read as separate words. A hyphen is left alone: the shared rules already read it as a separator.
PATH_SEPARATORS = re.compile(r"[/\\_.+,~()\[\]|;]")


def deny(reason: str) -> None:
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": HOOK_EVENT,
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }
    }))
    sys.exit(0)


def extract_content(payload: dict) -> list[str]:
    tool = payload.get("tool_name", "")
    inp = payload.get("tool_input") or {}
    if tool == "Write":
        texts = [inp.get("content")]
    elif tool == "Edit":
        texts = [inp.get("new_string")]
    elif tool == "MultiEdit":  # not a current tool name; kept so an old payload parses harmlessly
        texts = [edit.get("new_string") for edit in inp.get("edits") or []]
    elif tool == "NotebookEdit":
        texts = [inp.get("new_source")]
    else:
        texts = []
    return [t for t in texts if isinstance(t, str) and t]


def extract_path(payload: dict) -> list[str]:
    """The target path as written, then with separators turned into spaces. Empty when none."""
    inp = payload.get("tool_input") or {}
    paths = [inp.get("file_path"), inp.get("notebook_path")]
    texts: list[str] = []
    for path in paths:
        if isinstance(path, str) and path:
            texts.extend([path, PATH_SEPARATORS.sub(" ", path)])
    return texts


def main() -> None:
    try:
        payload = json.loads(sys.stdin.read())
    except Exception:
        deny("PHI scan could not read the tool payload. Write blocked as a precaution.")

    texts = extract_content(payload)
    paths = extract_path(payload)
    if not texts and not paths:
        sys.exit(0)

    sources = []
    if texts:
        sources.append(("write content", scan_levels(texts)))
    if paths:
        sources.append(("file path", scan_levels(paths)))
    output = pre_tool_decision(sources)
    if output:
        print(json.dumps(output))
    sys.exit(0)


try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from phi_patterns import pre_tool_decision, scan_levels  # noqa: E402
    main()
except SystemExit:
    raise
except Exception as exc:
    deny(f"PHI scan failed internally ({type(exc).__name__}). Write blocked as a precaution.")
