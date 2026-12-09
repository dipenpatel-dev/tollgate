#!/usr/bin/env python3
"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: one-shot move of an old install's state into the fixed state folder. Copies, never moves or
       overwrites, rewrites a few paths in the copied config files, verifies, then writes the layout marker.
       Standard library only.
Ticket: TG-5
ChangeLog:
  - TG-5: created.

Folders (S = state root, H = home, C = old code folder, V = vault, D = new code folder):
  H/.claude/tollgate/          -> S/config/
  H/.claude/tollgate-config    -> S/config/tollgate-config
  H/.tollgate/state/ (no venv) -> S/
  H/.tollgate/{index,cache,logs} -> S/{index,cache,logs}
  C/memory and the real memory folders of the two project slugs -> S/memory/
  H/.cache/huggingface/hub/models--<org>--<name> -> S/cache/models/

Rule for every copy: never overwrite. A same-name file with identical bytes is skipped. A different file is
copied as <stem>.from-legacy<suffix> and listed under "conflicts". Comparing bytes is the only time file
content is read, besides MEMORY.md lines and the KEY= lines of the config files. Output holds names and
counts only.

The project slug rule is the one install.sh uses (line 1461) and scripts/core/session_cost.py uses
(derive_project_slug, line 62): every character that is not a letter or digit becomes "-".

Usage:
  migrate_state.py migrate --state-root S --home H --vault V --dotfiles D --model M --rerank R [--legacy-code C]

Prints a JSON report. Returns 0 on success (marker written) and 1 on failure (no marker).
"""

from __future__ import annotations

import argparse
import filecmp
import json
import os
import re
import shutil
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

EXIT_OK = 0
EXIT_FAILED = 1
LAYOUT_VERSION = "2"
LAYOUT_FILE = "layout-version"
CONFIG_FOLDER = "config"
CONFIG_FILE = "tollgate-config"
PATHS_FILE = "paths.yaml"
MEMORY_FOLDER = "memory"
MEMORY_INDEX = "MEMORY.md"
CONFLICT_MARK = ".from-legacy"
OLD_CLAUDE = ".claude"
OLD_SHARED = ".tollgate"
OLD_STATE = "state"
OLD_VENV = "venv"
DERIVED_FOLDERS = ("index", "cache", "logs")
MODEL_CACHE = Path("cache") / "models"
HUB_FOLDER = Path(".cache") / "huggingface" / "hub"
DEFAULT_ORG = "sentence-transformers"
KEY_HOME = "TOLLGATE_HOME"
KEY_PATHS = "TOLLGATE_PATHS"
KEY_CONNECTORS = "TOLLGATE_CONNECTORS"
FILE_KEYS = (KEY_PATHS, KEY_CONNECTORS)
SETTINGS_FILE = "settings.json"
SLUG_PATTERN = re.compile(r"[^A-Za-z0-9]")
KEY_LINE = re.compile(r'^(?P<key>[A-Z_]+)=(?P<quote>["\']?)(?P<value>.*?)(?P=quote)\s*$')
YAML_LINE = re.compile(r'^(?P<head>\s*[\w.\-]+\s*:\s*)(?P<quote>["\']?)(?P<value>.*?)(?P=quote)\s*$')

Handler = Callable[[Path, Path, Path], bool]


@dataclass
class Report:
    """Counts and names collected while copying. Never holds file contents."""

    copied: int = 0
    skipped: int = 0
    missing: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    pairs: list[tuple[Path, Path]] = field(default_factory=list)
    merges: list[tuple[Path, Path]] = field(default_factory=list)
    presence: list[tuple[Path, Path]] = field(default_factory=list)


def slug(folder: str) -> str:
    """Return the name Claude Code gives the project folder of a path."""
    return SLUG_PATTERN.sub("-", folder)


def _model_folder(name: str) -> str:
    org, _, short = name.rpartition("/")
    return "models--%s--%s" % (org or DEFAULT_ORG, short)


def _conflict_path(target: Path) -> Path:
    return target.with_name(target.stem + CONFLICT_MARK + target.suffix)


def _same(src: Path, dst: Path) -> bool:
    if src.is_symlink() or dst.is_symlink():
        return src.is_symlink() and dst.is_symlink() and os.readlink(src) == os.readlink(dst)
    return dst.is_file() and filecmp.cmp(src, dst, shallow=False)


def _put(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        os.symlink(os.readlink(src), dst)
    else:
        shutil.copy2(src, dst)


def _copy_entry(src: Path, dst: Path, report: Report, state: Path) -> None:
    """Copy one file or link under the never-overwrite rule and record it for verification."""
    try:
        target = dst
        if os.path.lexists(dst) and _same(src, dst):
            report.skipped += 1
        elif os.path.lexists(dst):
            target = _conflict_path(dst)
            if os.path.lexists(target) and _same(src, target):
                report.skipped += 1
            elif os.path.lexists(target):
                raise OSError("conflict copy name is taken")
            else:
                _put(src, target)
                report.copied += 1
                report.conflicts.append(str(target.relative_to(state)))
        else:
            _put(src, dst)
            report.copied += 1
        report.pairs.append((src, target))
    except OSError:
        report.failed.append(src.name)


def _copy_tree(src: Path, dst: Path, report: Report, state: Path, handler: Handler | None = None,
               relative: Path = Path()) -> None:
    """Copy every file and link under src into dst. A handler may take over a file by returning True."""
    try:
        names = sorted(os.listdir(src))
    except OSError:
        report.failed.append(src.name)
        return
    for name in names:
        child = src / name
        if child.is_dir() and not child.is_symlink():
            _copy_tree(child, dst / name, report, state, handler, relative / name)
        elif handler is None or not handler(relative / name, child, dst / name):
            _copy_entry(child, dst / name, report, state)


def _write_atomic(path: Path, text: str) -> None:
    handle, temp_name = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(handle, "w") as stream:
        stream.write(text)
    os.replace(temp_name, path)


def _present_only(report: Report, src: Path, dst: Path) -> bool:
    """Copy only when dst is absent. The copy gets rewritten, so verification checks it exists, not its size."""
    try:
        if os.path.lexists(dst):
            report.skipped += 1
        else:
            _put(src, dst)
            report.copied += 1
        report.presence.append((src, dst))
    except OSError:
        report.failed.append(src.name)
    return True


def _rewrite_config(path: Path, home: Path, old_code: str | None, new_code: str, state: Path) -> None:
    """Rewrite TOLLGATE_PATHS, TOLLGATE_CONNECTORS and TOLLGATE_HOME values in a copied config file."""
    claude_prefix = "%s/" % (home / OLD_CLAUDE)
    lines = path.read_text().splitlines(keepends=True)
    changed = False
    for index, line in enumerate(lines):
        match = KEY_LINE.match(line)
        if not match:
            continue
        key, value = match.group("key"), match.group("value")
        if key in FILE_KEYS and value.startswith(claude_prefix):
            value = str(state / CONFIG_FOLDER / Path(value).name)
        elif key == KEY_HOME and old_code is not None and value == old_code:
            value = new_code
        else:
            continue
        quote = match.group("quote")
        lines[index] = "%s=%s%s%s\n" % (key, quote, value, quote)
        changed = True
    if changed:
        _write_atomic(path, "".join(lines))


def _rewrite_paths_yaml(path: Path, home: Path, state: Path) -> None:
    """Move values under H/.tollgate/ (and its state/ folder) to the same name under S."""
    old_root = "%s/" % (home / OLD_SHARED)
    old_state = "%s%s/" % (old_root, OLD_STATE)
    lines = path.read_text().splitlines(keepends=True)
    changed = False
    for index, line in enumerate(lines):
        match = YAML_LINE.match(line)
        if not match or not match.group("value").startswith(old_root):
            continue
        value = match.group("value")
        rest = value[len(old_state):] if value.startswith(old_state) else value[len(old_root):]
        quote = match.group("quote")
        lines[index] = "%s%s%s%s\n" % (match.group("head"), quote, state / rest if rest else state, quote)
        changed = True
    if changed:
        _write_atomic(path, "".join(lines))


def _read_key(path: Path, key: str) -> str | None:
    try:
        with open(path) as stream:
            for line in stream:
                match = KEY_LINE.match(line)
                if match and match.group("key") == key:
                    return match.group("value")
    except OSError:
        return None
    return None


def _settings_home(settings: Path) -> str | None:
    try:
        env = json.loads(settings.read_text()).get("env", {})
        value = env.get(KEY_HOME)
        return value if isinstance(value, str) and value else None
    except (OSError, ValueError, AttributeError):
        return None


def find_legacy_code(home: Path, given: str | None) -> str | None:
    """C: the argument, else TOLLGATE_HOME in the old config, else settings.json env, else None."""
    if given:
        return given
    from_config = _read_key(home / OLD_CLAUDE / CONFIG_FILE, KEY_HOME)
    return from_config or _settings_home(home / OLD_CLAUDE / SETTINGS_FILE)


def _merge_memory_index(src: Path, dst: Path, report: Report) -> bool:
    """Append the lines of src that dst lacks, in order. Copies src when dst is absent.

    A first copy is checked as a merge, not by size, because a later pool may append to it.
    """
    if not os.path.lexists(dst):
        try:
            _put(src, dst)
            report.copied += 1
            report.merges.append((src, dst))
        except OSError:
            report.failed.append(src.name)
        return True
    try:
        present = set(dst.read_text().splitlines())
        missing = [line for line in src.read_text().splitlines() if line.strip() and line not in present]
        if missing:
            existing = dst.read_text()
            joiner = "" if not existing or existing.endswith("\n") else "\n"
            _write_atomic(dst, existing + joiner + "\n".join(missing) + "\n")
            report.copied += 1
        else:
            report.skipped += 1
        report.merges.append((src, dst))
    except (OSError, ValueError):
        report.failed.append(src.name)
    return True


def _memory_handler(report: Report) -> Handler:
    def handler(relative: Path, src: Path, dst: Path) -> bool:
        return relative == Path(MEMORY_INDEX) and _merge_memory_index(src, dst, report)

    return handler


def _config_handler(report: Report) -> Handler:
    def handler(relative: Path, src: Path, dst: Path) -> bool:
        return relative == Path(PATHS_FILE) and _present_only(report, src, dst)

    return handler


def _real_folder(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink()


def memory_sources(home: Path, vault: Path, legacy: str | None, extra: list[Path] | None = None) -> list[Path]:
    """C/memory plus the memory folder of each project slug, then each extra folder, when it is a real folder."""
    projects = home / OLD_CLAUDE / "projects"
    folders = [Path(legacy) / MEMORY_FOLDER] if legacy else []
    folders += [projects / slug(path) / MEMORY_FOLDER for path in ([legacy] if legacy else []) + [str(vault)]]
    folders += list(extra or [])
    seen: list[Path] = []
    for folder in folders:
        if _real_folder(folder) and folder not in seen:
            seen.append(folder)
    return seen


def _step_config(home: Path, state: Path, report: Report) -> None:
    old = home / OLD_CLAUDE
    (state / CONFIG_FOLDER).mkdir(parents=True, exist_ok=True)
    if _real_folder(old / "tollgate"):
        _copy_tree(old / "tollgate", state / CONFIG_FOLDER, report, state, _config_handler(report))
    if os.path.lexists(old / CONFIG_FILE):
        _present_only(report, old / CONFIG_FILE, state / CONFIG_FOLDER / CONFIG_FILE)
    else:
        report.missing.append(CONFIG_FILE)


def _step_rewrite(home: Path, state: Path, old_code: str | None, new_code: str) -> None:
    config = state / CONFIG_FOLDER / CONFIG_FILE
    if config.is_file():
        _rewrite_config(config, home, old_code, new_code, state)
    paths = state / CONFIG_FOLDER / PATHS_FILE
    if paths.is_file():
        _rewrite_paths_yaml(paths, home, state)


def _step_state(home: Path, state: Path, report: Report) -> None:
    old_state = home / OLD_SHARED / OLD_STATE
    if _real_folder(old_state):
        for name in sorted(os.listdir(old_state)):
            if name == OLD_VENV:
                continue
            child = old_state / name
            if child.is_dir() and not child.is_symlink():
                _copy_tree(child, state / name, report, state)
            else:
                _copy_entry(child, state / name, report, state)
    for name in DERIVED_FOLDERS:
        old = home / OLD_SHARED / name
        if _real_folder(old):
            _copy_tree(old, state / name, report, state)


def _step_memory(home: Path, state: Path, vault: Path, legacy: str | None, report: Report,
                 extra: list[Path] | None = None) -> None:
    target = state / MEMORY_FOLDER
    target.mkdir(parents=True, exist_ok=True)
    for folder in memory_sources(home, vault, legacy, extra):
        _copy_tree(folder, target, report, state, _memory_handler(report))


def _step_models(home: Path, state: Path, names: list[str], report: Report) -> None:
    for name in names:
        folder = _model_folder(name)
        source = home / HUB_FOLDER / folder
        if _real_folder(source):
            _copy_tree(source, state / MODEL_CACHE / folder, report, state)
        else:
            report.missing.append(folder)


def _verify_pair(src: Path, dst: Path) -> bool:
    if not os.path.lexists(dst):
        return False
    if src.is_symlink():
        return dst.is_symlink()
    return dst.is_file() and os.stat(src).st_size == os.stat(dst).st_size


def _verify_merge(src: Path, dst: Path) -> bool:
    try:
        present = set(dst.read_text().splitlines())
        return all(line in present for line in src.read_text().splitlines() if line.strip())
    except (OSError, ValueError):
        return False


def verify(report: Report) -> list[str]:
    """Return the names of source files that have no copy in the target under any accepted name."""
    problems = [src.name for src, dst in report.pairs if not _verify_pair(src, dst)]
    problems += [src.name for src, dst in report.merges if not _verify_merge(src, dst)]
    problems += [src.name for src, dst in report.presence if not os.path.lexists(dst)]
    return problems


def migrate(state: Path, home: Path, vault: Path, dotfiles: Path, models: list[str],
            legacy_arg: str | None, extra_memory: list[Path] | None = None) -> tuple[int, dict[str, object]]:
    """Run steps 1 to 7. Returns the exit code and the report as a dictionary."""
    report = Report()
    legacy = find_legacy_code(home, legacy_arg)
    try:
        _step_config(home, state, report)
        _step_rewrite(home, state, legacy, str(dotfiles))
        _step_state(home, state, report)
        _step_memory(home, state, vault, legacy, report, extra_memory)
        _step_models(home, state, models, report)
    except OSError as error:
        report.failed.append(error.filename and Path(str(error.filename)).name or "unknown")
    except ValueError:
        report.failed.append("unreadable text file")
    report.failed += verify(report)
    ok = not report.failed
    if ok:
        _write_atomic(state / CONFIG_FOLDER / LAYOUT_FILE, LAYOUT_VERSION)
    return (EXIT_OK if ok else EXIT_FAILED), {
        "ok": ok,
        "copied": report.copied,
        "skipped": report.skipped,
        "conflicts": sorted(report.conflicts),
        "missing": sorted(report.missing),
        "failed": sorted(set(report.failed)),
        "legacy_code_found": legacy is not None,
        "extra_memory_sources": sum(1 for folder in (extra_memory or []) if _real_folder(folder)),
    }


def merge_memory(state: Path, src: Path) -> tuple[int, dict[str, object]]:
    """Copy one more memory folder into the state memory folder under the same rules, then verify.

    Used by the installer for a real memory folder found at a link path after migration, so its
    notes join the shared memory before the folder is set aside. Writes no marker.
    """
    report = Report()
    target = state / MEMORY_FOLDER
    try:
        target.mkdir(parents=True, exist_ok=True)
        _copy_tree(src, target, report, state, _memory_handler(report))
    except OSError:
        report.failed.append(src.name)
    report.failed += verify(report)
    ok = not report.failed
    return (EXIT_OK if ok else EXIT_FAILED), {
        "ok": ok,
        "copied": report.copied,
        "skipped": report.skipped,
        "conflicts": sorted(report.conflicts),
        "failed": sorted(set(report.failed)),
    }


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Move an old install's state to the fixed state folder.")
    commands = parser.add_subparsers(dest="command", required=True)
    sub = commands.add_parser("migrate")
    for name in ("state-root", "home", "vault", "dotfiles"):
        sub.add_argument("--" + name, required=True, type=Path)
    sub.add_argument("--model", required=True)
    sub.add_argument("--rerank", required=True)
    sub.add_argument("--legacy-code", default=None)
    sub.add_argument("--extra-memory", action="append", default=None, type=Path)
    extra = commands.add_parser("merge-memory")
    extra.add_argument("--state-root", required=True, type=Path)
    extra.add_argument("--src", required=True, type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse(sys.argv[1:] if argv is None else argv)
    if args.command == "merge-memory":
        code, report = merge_memory(args.state_root, args.src)
        print(json.dumps(report, sort_keys=True))
        return code
    code, report = migrate(args.state_root, args.home, args.vault, args.dotfiles,
                           [args.model, args.rerank], args.legacy_code, args.extra_memory)
    print(json.dumps(report, sort_keys=True))
    return code


if __name__ == "__main__":
    sys.exit(main())
