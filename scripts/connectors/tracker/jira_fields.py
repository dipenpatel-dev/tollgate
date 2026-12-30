# Module:      jira_fields.py
# Description: Text tools for the Jira tracker: Markdown to Jira wiki markup, length cut, comment keys, section extracts, summary and description.
# Author:      Dipen Patel (dipenpatel-dev)
# Date:
# Scope:       pure functions on strings, plus load_defaults which reads defaults.json beside this file
# Version:     1.0
# ChangeLog:
#   - First version, ported from the live Jira sync tool without its personal prefixes or paths.

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from connectors.tracker.ticket_files import TicketState

DEFAULTS_PATH = Path(__file__).resolve().parent / "defaults.json"
KEY_LENGTH = 12
SECTION = "## "
MERMAID_OPEN = "```mermaid"
SPEC_SECTIONS = ("Requirements", "Acceptance Criteria")
DESIGN_PLAN = "Implementation Plan"
TABLE_SEPARATOR = re.compile(r"^:?-{2,}:?$")
FRONT_BLOCK = re.compile(r"\A---\n.*?\n---\n", re.S)
SUMMARY_LIMIT = 250
STATE_SHA_PREFIX = "state-sha: "
STATE_SHA_PATTERN = re.compile(r"state-sha: ([0-9a-f]{12})")
EMPTY = ("", "None", "null", "not_set", "unset")
FIELDS = (
    ("status", "Vault status"), ("priority", "Priority"), ("release", "Release"), ("task_type", "Type"),
    ("repo", "Repo"), ("parent", "Parent"), ("depends_on", "Depends on"), ("blocks", "Blocks"),
    ("opened", "Opened"),
)


def load_defaults() -> dict:
    return json.loads(DEFAULTS_PATH.read_text(encoding="utf-8"))


def comment_key(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:KEY_LENGTH]


def cut_to_limit(text: str, limit: int, pointer: str) -> str:
    if len(text) <= limit:
        return text
    return text[:max(0, limit - len(pointer) - 1)] + "\n" + pointer


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _inline(line: str) -> str:
    line = line.replace("{", "\\{").replace("}", "\\}")
    line = re.sub(r"^(#{1,6})\s+", lambda m: f"h{len(m.group(1))}. ", line)
    line = re.sub(r"\*\*(.+?)\*\*", r"*\1*", line)
    line = re.sub(r"`([^`]+)`", r"{{\1}}", line)
    line = re.sub(r"\[\[([^\]|]+)\|?([^\]]*)\]\]", lambda m: m.group(2) or m.group(1), line)
    line = re.sub(r"\[([^\]]+)\]\((http[^)]+)\)", r"[\1|\2]", line)
    bullet = re.match(r"^(\s*)[-*]\s+(.*)$", line)
    if bullet:
        return "*" * (len(bullet.group(1)) // 2 + 1) + " " + bullet.group(2)
    numbered = re.match(r"^(\s*)\d+\.\s+(.*)$", line)
    if numbered:
        return "#" * (len(numbered.group(1)) // 2 + 1) + " " + numbered.group(2)
    return line


def _is_header_row(lines: list[str], index: int) -> bool:
    """A table line followed by a separator row."""
    if not lines[index].strip().startswith("|") or index + 1 >= len(lines):
        return False
    following = lines[index + 1]
    return following.strip().startswith("|") and all(TABLE_SEPARATOR.match(c) for c in _cells(following) if c)


def _fence(line: str, in_code: bool) -> str:
    if in_code:
        return "{code}"
    lang = line[3:].strip()
    return f"{{code:title={lang}}}" if lang else "{code}"


def wiki(markdown: str) -> str:
    """Markdown to Jira wiki markup. Readable, not perfect. Curly braces are escaped so no macro fires."""
    lines = FRONT_BLOCK.sub("", markdown, count=1).splitlines()
    out: list[str] = []
    in_code = skip_next = False
    for index, line in enumerate(lines):
        if skip_next:
            skip_next = False
        elif line.startswith("```"):
            out.append(_fence(line, in_code))
            in_code = not in_code
        elif in_code:
            out.append(line)
        elif _is_header_row(lines, index):
            out.append("||" + "||".join(_inline(c) for c in _cells(line)) + "||")
            skip_next = True
        elif line.strip().startswith("|"):
            out.append("|" + "|".join(_inline(c) or " " for c in _cells(line)) + "|")
        else:
            out.append(_inline(line))
    return "\n".join(out)


def extract_markdown_section(text: str, heading: str) -> str:
    collected: list[str] = []
    inside = False
    for line in text.splitlines():
        if inside and line.startswith(SECTION):
            break
        if line.rstrip() == f"{SECTION}{heading}":
            inside = True
        if inside:
            collected.append(line)
    return "\n".join(collected).strip("\n")


def _first_mermaid(text: str, after_heading: str) -> str:
    lines = text.splitlines()
    start = next((i for i, ln in enumerate(lines) if ln.rstrip() in (f"## {after_heading}", f"### {after_heading}")), None)
    if start is None:
        return ""
    block: list[str] = []
    for line in lines[start + 1:]:
        if not block and line.strip() == MERMAID_OPEN:
            block.append(line)
        elif block:
            block.append(line)
            if line.strip() == "```":
                return "\n".join(block)
    return ""


def build_spec_extras(spec_text: str, design_text: str) -> str:
    parts = [
        extract_markdown_section(spec_text, heading) or f"(extras: section {heading} not found in the spec)"
        for heading in SPEC_SECTIONS
    ]
    diagram = _first_mermaid(design_text, DESIGN_PLAN)
    parts.append(f"### Final diagram\n\n{diagram}" if diagram
                 else f"(extras: diagram under {DESIGN_PLAN} not found in the design)")
    return "\n\n".join(parts)


def build_dev_extras(validation_text: str) -> str:
    lines = validation_text.splitlines()
    if lines and lines[0].rstrip() == "---":
        for index, line in enumerate(lines[1:], start=1):
            if line.rstrip() == "---":
                return "\n".join(lines[index + 1:]).strip("\n")
    return validation_text.strip("\n")


def summary_for(title: str) -> str:
    return title[:SUMMARY_LIMIT]


def _front_text(state: TicketState, name: str) -> str:
    value = str(state.front.get(name, "")).strip()
    if name == "opened" and value in EMPTY:
        value = str(state.front.get("date", "")).strip()
    return value


def description_for(state: TicketState, key: str, sha: str, limit: int | None = None) -> str:
    """The Jira description for a vault ticket. It ends with a state-sha line that drift reads back."""
    limit = limit if limit is not None else load_defaults()["description_max_chars"]
    lines = [f"Tollgate ticket *{key}*.", ""]
    for name, label in FIELDS:
        value = _front_text(state, name)
        if value not in EMPTY:
            lines.append(f"* {label}: {wiki(value)}")
    scope = _front_text(state, "scope")
    if scope not in EMPTY:
        lines += ["", "h3. Scope", wiki(scope)]
    current = extract_markdown_section(state.body_text, "Current state")
    if current:
        lines += ["", wiki(current).replace("h2. Current state", "h3. Current state", 1)]
    pointer = f"(cut; full text in the {key} files in the vault)"
    body = cut_to_limit("\n".join(lines), limit, pointer)
    return f"{body}\n\n{STATE_SHA_PREFIX}{sha}"
