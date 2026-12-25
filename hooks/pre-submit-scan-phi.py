#!/usr/bin/env python3
"""
Trigger: UserPromptSubmit - every prompt (this event has no matcher)
Scope: the text the user typed or pasted, in the prompt field of the payload
Action: scan with scan_levels. A deny or ask finding blocks the prompt; this event cannot ask.
A warn finding or no finding lets the prompt through with no output at all.
Block shape: exit 2, the reason on stderr, and JSON on stdout with decision block, the same reason, and
suppressOriginalPrompt so Claude Code does not print the prompt back in the block message.
Messages carry rule labels and levels only, never the matched text.
Fails closed: an unreadable payload, a missing prompt field or any internal error blocks the prompt.
"""

from __future__ import annotations

import json
import os
import sys

HOOK_EVENT = "UserPromptSubmit"
FOOTER = "Remove the patient details and send it again. The blocked text can remain in the local transcript and prompt history."


def _emit(text: str, stream) -> None:
    """Write one line and flush. A closed or broken pipe is ignored so the exit code stays 2."""
    try:
        print(text, file=stream, flush=True)
    except (OSError, ValueError):
        pass


def block(reason: str) -> None:
    _emit(json.dumps({
        "decision": "block",
        "reason": reason,
        "hookSpecificOutput": {"hookEventName": HOOK_EVENT, "suppressOriginalPrompt": True},
    }), sys.stdout)
    _emit(reason, sys.stderr)
    # os._exit skips the interpreter's final flush, which would turn a broken pipe into exit 120.
    os._exit(2)


def read_prompt(raw: str) -> str | None:
    """The prompt text, or None when the payload is not an object holding a string prompt."""
    try:
        payload = json.loads(raw)
    except ValueError:
        return None
    if not isinstance(payload, dict):
        return None
    prompt = payload.get("prompt")
    return prompt if isinstance(prompt, str) else None


def main() -> None:
    prompt = read_prompt(sys.stdin.read())
    if prompt is None:
        block("PHI scan could not read the prompt text. Prompt blocked as a precaution.")
    if not prompt.strip():
        sys.exit(0)
    stopping = [f for f in scan_levels([prompt]) if f.level in (Level.DENY, Level.ASK)]
    if stopping:
        block(f"Possible PHI in your prompt: {level_summary(stopping)}. {FOOTER}")
    sys.exit(0)


try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from phi_patterns import Level, level_summary, scan_levels  # noqa: E402
    main()
except SystemExit:
    raise
except Exception as exc:
    block(f"PHI scan failed internally ({type(exc).__name__}). Prompt blocked as a precaution.")
