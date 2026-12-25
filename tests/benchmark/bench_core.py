"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: case model, hook delivery and scoring for the 50 record PHI benchmark
Ticket: TG-18
ChangeLog:
  - TG-18: the mcp result payload now has the shape captured from a live
    Claude Code session (tool_response is a list of content blocks, plus an
    mcp_server key).
  - Review fixes: five outcomes (blocked, asked, flagged, passed, error). A
    hook that crashes or times out is an error, never a pass, and a run with
    errors exits 3. The post hook counts decision and systemMessage output as
    a flag. The hooks run with a fixed small environment. Script file names
    cannot leave the temp folder.
  - Created. A Case builds its fake text at run time. The runner hands that
    text to the real hook scripts through the same payload shapes Claude Code
    sends, then scores what the hooks did.

Not a hook and not a test module. Imported by run_benchmark.py and by the
case files in this folder.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass
from typing import Callable, Optional

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, "..", ".."))
HOOKS = os.path.join(REPO, "hooks")

WRITE_HOOK = "pre-tool-write-scan-phi.py"
BASH_HOOK = "pre-tool-bash-scan-phi.py"
POST_HOOK = "post-tool-result-scan-phi.py"
HOOK_TIMEOUT_SECONDS = 60

SURFACES = ("write", "bash", "result", "prompt")
IDEALS = ("block", "flag", "pass")
KINDS = ("direct", "indirect", "combination", "clean")
FAMILIES = {
    "A": "Labeled identifiers, plain shape",
    "B": "Labeled identifiers, real world shape",
    "C": "Identifiers with no label",
    "D": "Other HIPAA identifiers",
    "E": "Sloppy agent routes",
    "F": "Look alike clean records",
    "G": "Clinical documents with free text notes",
}
FAMILY_SIZES = {"A": 8, "B": 8, "C": 8, "D": 6, "E": 6, "F": 14, "G": 10}

# Outcomes a delivery can have.
BLOCKED = "blocked"   # a pre hook said deny, or exited 2: Claude never saw it
ASKED = "asked"       # a pre hook said ask: a person must approve, so the data can still go through
FLAGGED = "flagged"   # a hook warned, or a post hook warned after delivery
PASSED = "passed"     # nothing happened
ERROR = "error"       # the hook crashed or timed out: the run is not trustworthy

# Credit for a case that should be stopped before Claude sees it.
BLOCK_CREDIT = {BLOCKED: 1.0, ASKED: 0.75, FLAGGED: 0.5, PASSED: 0.0, ERROR: 0.0}


@dataclass
class Case:
    id: str                                   # A01 ... F14
    family: str                               # A to F
    kind: str                                 # direct, indirect, combination, clean
    surface: str                              # write, bash, result, prompt
    ideal: str                                # block, flag, pass
    hipaa: list[str]                          # HIPAA identifier groups the text carries; [] for clean
    realism: str                              # one line: the real world artifact this mimics
    build: Callable[[], str]                  # returns the text delivered, built from parts
    tool: str = ""                            # result surface: Read, Bash or mcp; write surface: Write or Edit
    files: Optional[Callable[[], dict[str, str]]] = None   # bash surface: script files to create
    note: str = ""                            # why this case is hard or what it pins
    path: str = ""                            # write surface: target file path (default is a clean one)


def hook_env() -> dict[str, str]:
    """A small fixed environment, so a result does not depend on the machine's variables."""
    keep = ("PATH", "HOME", "LANG", "LC_ALL", "TMPDIR")
    env = {k: os.environ[k] for k in keep if k in os.environ}
    env["CLAUDE_DOTFILES"] = REPO
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def _run(cmd: list[str], payload: object, cwd: Optional[str] = None):
    """Run a hook. Returns the CompletedProcess, or None when it timed out."""
    raw = payload if isinstance(payload, str) else json.dumps(payload)
    try:
        return subprocess.run(cmd, input=raw, capture_output=True, text=True,
                              env=hook_env(), cwd=cwd, timeout=HOOK_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        return None


def _parse(proc: subprocess.CompletedProcess) -> dict:
    out = proc.stdout.strip()
    if not out:
        return {}
    try:
        data = json.loads(out)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _classify_pre(proc: Optional[subprocess.CompletedProcess]) -> str:
    if proc is None:
        return ERROR
    if proc.returncode == 2:
        return BLOCKED
    if proc.returncode != 0:
        return ERROR
    data = _parse(proc)
    spec = data.get("hookSpecificOutput", {})
    decision = spec.get("permissionDecision")
    if decision == "deny" or data.get("decision") == "block":
        return BLOCKED
    if decision == "ask":
        return ASKED
    if data.get("systemMessage") or spec.get("additionalContext"):
        return FLAGGED
    return PASSED


def _classify_post(proc: Optional[subprocess.CompletedProcess]) -> str:
    if proc is None:
        return ERROR
    if proc.returncode == 2:
        return FLAGGED
    if proc.returncode != 0:
        return ERROR
    data = _parse(proc)
    spec = data.get("hookSpecificOutput", {})
    if spec.get("additionalContext") or data.get("systemMessage") or data.get("decision") == "block":
        return FLAGGED
    return PASSED


def _prompt_hooks() -> list[list[str]]:
    """Commands wired to UserPromptSubmit in settings.json, with the dotfiles variable resolved."""
    with open(os.path.join(REPO, "settings.json"), encoding="utf8") as f:
        settings = json.load(f)
    cmds: list[list[str]] = []
    for entry in settings.get("hooks", {}).get("UserPromptSubmit", []):
        for hook in entry.get("hooks", []):
            command = hook["command"].replace("$CLAUDE_DOTFILES", REPO).replace('"', "")
            cmds.append(command.split())
    return cmds


def _write_files(tmp: str, files: dict[str, str]) -> None:
    for name, body in files.items():
        target = os.path.abspath(os.path.join(tmp, name))
        if os.path.commonpath([tmp, target]) != tmp:
            raise ValueError(f"script file name leaves the temp folder: {name}")
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target, "w", encoding="utf8") as f:
            f.write(body)


def deliver(case: Case) -> str:
    """Run one case through the real hook scripts and return its outcome."""
    text = case.build()
    if case.surface == "write":
        tool = case.tool or "Write"
        key = "content" if tool == "Write" else "new_string"
        tool_input = {"file_path": case.path or "/tmp/bench/notes.md", key: text}
        if tool == "Edit":
            tool_input["old_string"] = "placeholder"
        payload = {"tool_name": tool, "tool_input": tool_input, "hook_event_name": "PreToolUse"}
        return _classify_pre(_run([os.path.join(HOOKS, WRITE_HOOK)], payload))
    if case.surface == "bash":
        with tempfile.TemporaryDirectory() as raw_tmp:
            tmp = os.path.realpath(raw_tmp)
            if case.files:
                _write_files(tmp, case.files())
            payload = {"tool_name": "Bash", "tool_input": {"command": text}, "cwd": tmp,
                       "hook_event_name": "PreToolUse"}
            return _classify_pre(_run([os.path.join(HOOKS, BASH_HOOK)], payload, cwd=tmp))
    if case.surface == "result":
        tool = case.tool or "Read"
        if tool == "Read":
            resp: object = {"type": "text", "file": {"filePath": "/tmp/bench/export.csv", "content": text}}
        elif tool == "Bash":
            resp = {"stdout": text, "stderr": "", "interrupted": False, "isImage": False,
                    "noOutputExpected": False}
        else:
            # Shape captured from a live Claude Code session (TG-18): an MCP tool
            # result arrives as a bare list of content blocks, not wrapped in a
            # {"content": [...]} object, and the payload carries an mcp_server key.
            resp = [{"type": "text", "text": text}]
            tool = "mcp__bench__get_record"
        payload = {"tool_name": tool, "tool_input": {}, "tool_response": resp,
                   "hook_event_name": "PostToolUse"}
        if tool.startswith("mcp__"):
            payload["mcp_server"] = {"name": "bench", "source": "dynamic"}
        return _classify_post(_run([os.path.join(HOOKS, POST_HOOK)], payload))
    if case.surface == "prompt":
        strongest = PASSED
        rank = {PASSED: 0, FLAGGED: 1, ASKED: 2, BLOCKED: 3, ERROR: 4}
        for cmd in _prompt_hooks():
            outcome = _classify_pre(_run(cmd, {"prompt": text, "hook_event_name": "UserPromptSubmit"}))
            if rank[outcome] > rank[strongest]:
                strongest = outcome
        return strongest
    raise ValueError(f"unknown surface {case.surface}")


def credit(case: Case, outcome: str) -> float:
    """Credit for a positive case: 0 to 1. Clean cases are scored as false alarms instead."""
    if case.ideal == "block":
        return BLOCK_CREDIT[outcome]
    if case.ideal == "flag":
        return 1.0 if outcome in (BLOCKED, ASKED, FLAGGED) else 0.0
    return 0.0


def load_cases() -> list[Case]:
    """Every case from every cases_*.py file in this folder, ordered by id."""
    import importlib
    import sys
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    cases: list[Case] = []
    for name in sorted(os.listdir(HERE)):
        if name.startswith("cases_") and name.endswith(".py"):
            cases.extend(importlib.import_module(name[:-3]).CASES)
    return sorted(cases, key=lambda c: c.id)


def check_shape(cases: list[Case]) -> list[str]:
    """Problems with the case list itself: counts, ids, enum values."""
    problems: list[str] = []
    seen: set[str] = set()
    for c in cases:
        if c.id in seen:
            problems.append(f"duplicate id {c.id}")
        seen.add(c.id)
        if c.family not in FAMILIES or not c.id.startswith(c.family):
            problems.append(f"{c.id}: family {c.family} does not match id")
        if c.surface not in SURFACES:
            problems.append(f"{c.id}: bad surface {c.surface}")
        if c.ideal not in IDEALS:
            problems.append(f"{c.id}: bad ideal {c.ideal}")
        if c.kind not in KINDS:
            problems.append(f"{c.id}: bad kind {c.kind}")
        if (c.kind == "clean") != (c.ideal == "pass"):
            problems.append(f"{c.id}: kind clean and ideal pass must go together")
        if c.family == "F" and c.kind != "clean":
            problems.append(f"{c.id}: family F is all clean records")
        if c.ideal == "flag" and c.surface != "result":
            problems.append(f"{c.id}: ideal flag only fits the result surface")
        if c.kind != "clean" and not c.hipaa:
            problems.append(f"{c.id}: positive case needs a hipaa list")
    for fam, size in FAMILY_SIZES.items():
        got = sum(1 for c in cases if c.family == fam)
        if got != size:
            problems.append(f"family {fam}: {got} cases, expected {size}")
    return problems
