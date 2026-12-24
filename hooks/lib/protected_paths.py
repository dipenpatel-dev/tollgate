#!/usr/bin/env python3
"""
Author: Dipen Patel (dipenpatel-dev)
Date:
Scope: shared list of Tollgate's own files that a model tool call must not write
Ticket: TG-3
ChangeLog:
  - TG-3: the owner approval folders (/Library/Tollgate and /var/lib/tollgate) are protected folders. The
    approvals scripts folder is already covered because the whole Tollgate code folder is protected.
  - TG-5: protects the whole Tollgate code folder and the state folder (TOLLGATE_STATE_DIR), except
    the contents of <state>/memory, which stay writable. The memory folder itself stays protected,
    and the exemption is built from the resolved state folder, so relinking memory exempts nothing.
    Old ~/.tollgate entries stay in the list.
  - Created.

Lives in hooks/lib so it is a helper module, not a hook entry. Used by pre-tool-write-guard-path.sh (Write, Edit) and pre-tool-bash-guard-code-dir.py (Bash).
Protected: ~/.claude/settings.json, ~/.claude/credentials.sh, ~/.tollgate/, the shell profiles
(.zshrc, .bashrc, .bash_profile, .profile) in HOME, the whole Tollgate code folder (found from this
file's own location, TOLLGATE_HOME and CLAUDE_DOTFILES) and the state folder (TOLLGATE_STATE_DIR).
Exception: files below <state>/memory are writable, typed directly or through a parent folder link
that resolves into it. Both the path's own entry (resolved parent plus last name) and its final
target must sit below memory, so a link inside memory that points at a protected path, and a
protected link that points into memory, both stay protected.
Method: every path is made absolute, symlinks are resolved, and the result is compared in lower
case so case-insensitive file systems cannot be used to slip past. The typed path and the
resolved path are both checked. Reads are never blocked here; callers only ask about writes.
Command line: `protected_paths.py <path>` exits 10 when the path is protected, 0 when it is not,
and 2 on any error (the caller blocks on 2, so the guard fails closed).
"""

from __future__ import annotations

import os
import sys
from typing import Dict, List, Optional, Tuple

PROTECTED_EXIT = 10
HOME_FILES = (".claude/settings.json", ".claude/credentials.sh", ".claude/tollgate-config",
              ".zshrc", ".bashrc", ".bash_profile", ".profile")
HOME_DIRS = (".tollgate", ".claude/tollgate")
SYSTEM_DIRS = ("/Library/Tollgate", "/var/lib/tollgate")
REPO_FILES = ("settings.json",)
ENV_DIR_VARS = ("TOLLGATE_STATE_DIR",)
EXEMPT_SUBDIRS = ("memory",)
ENV_HOME = "HOME"
ENV_REPO_VARS = ("TOLLGATE_HOME", "CLAUDE_DOTFILES")
ENV_FILE_VARS = ("TOLLGATE_CONNECTORS", "TOLLGATE_PATHS", "TOLLGATE_CONFIG")
EXPANDED_VARS = (ENV_HOME,) + ENV_REPO_VARS + ENV_DIR_VARS

Root = Tuple[str, bool]  # (lower case path, is_dir)


def _norm(path: str) -> str:
    return os.path.normpath(os.path.abspath(path)).lower()


def _real(path: str) -> str:
    return os.path.realpath(path).lower()


def _both(path: str) -> List[str]:
    """The typed (normalised) form and the symlink-resolved form, lower case, without duplicates."""
    forms = [_norm(path)]
    real = _real(path)
    if real not in forms:
        forms.append(real)
    return forms


def protected_roots(env: Optional[Dict[str, str]] = None) -> List[Root]:
    """All protected files and folders for this machine, typed and resolved forms."""
    env = os.environ if env is None else env
    home = env.get(ENV_HOME) or os.path.expanduser("~")
    repo_dirs = [os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))]
    repo_dirs += [env[name] for name in ENV_REPO_VARS if env.get(name)]
    roots: List[Root] = []
    for name in HOME_FILES:
        roots += [(form, False) for form in _both(os.path.join(home, name))]
    for name in HOME_DIRS:
        roots += [(form, True) for form in _both(os.path.join(home, name))]
    for name in SYSTEM_DIRS:
        roots += [(form, True) for form in _both(name)]
    for name in ENV_FILE_VARS:
        roots += [(form, False) for form in _both(env[name])] if env.get(name) else []
    for repo in repo_dirs:
        for name in REPO_FILES:
            roots += [(form, False) for form in _both(os.path.join(repo, name))]
        roots += [(form, True) for form in _both(repo)]
    for name in ENV_DIR_VARS:
        roots += [(form, True) for form in _both(env[name])] if env.get(name) else []
    return roots


def exempt_roots(env: Optional[Dict[str, str]] = None) -> List[str]:
    """Folders under the state folder whose contents stay writable, as resolved lower case paths.

    Built from the resolved state folder joined with the name, never from the resolved name itself,
    so a memory folder replaced by a link to a protected folder exempts nothing.
    """
    env = os.environ if env is None else env
    roots: List[str] = []
    for var in ENV_DIR_VARS:
        if env.get(var):
            roots += [os.path.join(_real(env[var]), name.lower()) for name in EXEMPT_SUBDIRS]
    return roots


def _inside(form: str, root: str, is_dir: bool) -> bool:
    return form == root or (is_dir and form.startswith(root.rstrip("/") + "/"))


def dir_root(path: str) -> List[Root]:
    """A whole folder as protected roots (used for the read-only code directory)."""
    return [(form, True) for form in _both(path)]


def _exempt(path: str, resolved: str, exempt: List[str]) -> bool:
    """True when both the path's own entry and its final target sit below an exempt folder.

    The own entry is the resolved parent folder plus the last name, so a link that lives in a
    protected folder and points into memory is not exempt and cannot be replaced or removed.
    """
    typed = os.path.normpath(os.path.abspath(path))
    entry = os.path.join(_real(os.path.dirname(typed)), os.path.basename(typed).lower())
    return any(entry.startswith(root + "/") and resolved.startswith(root + "/") for root in exempt)


def is_protected(path: str, roots: List[Root], cwd: Optional[str] = None,
                 env: Optional[Dict[str, str]] = None) -> bool:
    """True when path is a protected file, or is or sits inside a protected folder.

    A path is allowed when its own entry and its final target both sit below an exempt folder.
    The exempt folder itself is not, so it cannot be removed or replaced by a link.
    """
    if not path or path.startswith("-"):
        return False
    base = cwd or os.getcwd()
    joined = os.path.join(base, os.path.expanduser(path))
    forms = _both(joined)
    if _exempt(joined, forms[-1], exempt_roots(env)):
        return False
    return any(_inside(form, root, is_dir) for form in forms for root, is_dir in roots)


def expand_vars(text: str, env: Optional[Dict[str, str]] = None) -> str:
    """Replace $NAME and ${NAME} for HOME, TOLLGATE_HOME, CLAUDE_DOTFILES and TOLLGATE_STATE_DIR with their values."""
    env = os.environ if env is None else env
    for name in EXPANDED_VARS:
        value = env.get(name) or (os.path.expanduser("~") if name == ENV_HOME else "")
        if value:
            text = text.replace("${%s}" % name, value).replace("$" + name, value)
    return text


def main(argv: List[str]) -> int:
    try:
        if len(argv) != 2:
            return 2
        return PROTECTED_EXIT if is_protected(argv[1], protected_roots()) else 0
    except Exception:
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
