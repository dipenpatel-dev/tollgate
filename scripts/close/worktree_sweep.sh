#!/usr/bin/env bash
# Module:  worktree_sweep.sh
# Author:  Dipen Patel (dipenpatel-dev)
# Date:
# Scope:   Sweep the git worktrees under the worktrees folder. Remove only those whose
#          branch has a merged pull request, whose tip is on origin/<base>, and that are
#          clean. Dry run unless --apply.
# Ticket:  TG-21 (B-08)
# ChangeLog:
#   - QA round 2: regenerable cache folders do not block removal (never --force); --ticket matches whole names only; a symlink in the root is kept.
#   - QA round 1: keep a worktree with ignored files and the current worktree.
#   - Created, from the live dotfiles sweep. The local main check is dropped: a stale
#     local main gives false KEEPs. A merged pull request is the first check, so a fresh
#     branch with no commits is kept.
#
# Usage:
#   worktree_sweep.sh                 dry run: print REMOVE or KEEP (reason) per worktree
#   worktree_sweep.sh --apply         remove the REMOVE ones, then branch -d their branch
#   worktree_sweep.sh --root DIR      sweep DIR instead of the configured worktrees root
#   worktree_sweep.sh --ticket KEY    only worktrees whose branch is KEY or starts with KEY/, or whose
#                                     folder name is KEY or has KEY as a whole dash separated part
#
# A worktree with ignored files, or the one holding the current directory, is kept. The
# exception is the regenerable cache folders in REGENERABLE: they do not block removal. Git
# itself removes ignored files with the worktree (checked: no --force needed), and a link is
# never followed.
# A symlink inside the root is kept (reason symlink) and never followed.
# Exit: 0 done, 2 bad arguments or root not found. Never uses --force or branch -D.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CORE_PARENT="$SCRIPT_DIR/.."   # scripts folder, holds the core package
APPLY=0
ROOT=""
TICKET=""
FETCHED=" "
# Ignored folders that are rebuilt on demand. Matched by the folder's own name, as git reports it.
REGENERABLE=(__pycache__ .pytest_cache .mypy_cache .ruff_cache)

emit() { printf '%s\n' "$*"; }

# The root comes from the paths loader. Prints nothing when no worktrees line is set.
default_root() {
    PYTHONPATH="$CORE_PARENT${PYTHONPATH:+:$PYTHONPATH}" python3 -c "
from core import paths
print(paths.worktree_root())
" 2>/dev/null
}

# First of TOLLGATE_PROTECTED_BRANCHES (commas allowed) that has a remote ref, or nothing.
base_branch() {
    local repo="$1" list candidate
    list="${TOLLGATE_PROTECTED_BRANCHES:-main master}"
    for candidate in ${list//,/ }; do
        if git -C "$repo" rev-parse --verify --quiet "refs/remotes/origin/$candidate" >/dev/null 2>&1; then
            emit "$candidate"; return
        fi
    done
}

# Prints 0 when a merged pull request exists, 1 when none, 2 when the lookup failed.
pr_merged() {
    local repo="$1" branch="$2" out
    if ! out=$(cd "$repo" && gh pr list --state merged --head "$branch" --json number --limit 1 2>/dev/null); then
        emit 2; return
    fi
    if printf '%s' "$out" | grep -q '[0-9]'; then emit 0; else emit 1; fi
}

fetch_once() {
    local repo="$1" base="$2"
    case "$FETCHED" in *" $repo "*) return ;; esac
    FETCHED="$FETCHED$repo "
    git -C "$repo" fetch --quiet origin "$base" >/dev/null 2>&1 \
        || emit "        note: fetch of origin/$base failed, using the last known state"
}

# True when the caller's current directory is this worktree or inside it. The shell cwd is
# the caller's cwd and the script's own cwd, so one check covers both.
is_current() {
    local wt here
    wt=$(cd "$1" 2>/dev/null && pwd -P) || return 1
    here=$(pwd -P 2>/dev/null) || return 1
    case "$here/" in "$wt"/*) return 0 ;; esac
    return 1
}

# True when an ignored entry, as git prints it, is a real folder named in REGENERABLE.
is_regenerable() {
    local entry="$1" base name
    case "$entry" in */) ;; *) return 1 ;; esac
    base="${entry%/}"; base="${base##*/}"
    for name in "${REGENERABLE[@]}"; do
        [ "$base" = "$name" ] && return 0
    done
    return 1
}

# Ignored entries (relative paths, newline separated) that are not regenerable folders.
blocking_ignored() {
    local entry
    while IFS= read -r -d '' entry; do
        case "$entry" in '!! '*) entry="${entry#!! }" ;; *) continue ;; esac
        is_regenerable "$entry" || printf '%s\n' "$entry"
    done < <(git -C "$1" status --porcelain --ignored -z 2>/dev/null)
}

# True when a worktree matches --ticket: whole names only, so TG-2 never matches TG-21.
matches_ticket() {
    local name="$1" branch="$2"
    case "$branch" in "$TICKET"|"$TICKET"/*) return 0 ;; esac
    case "$name" in "$TICKET"|"$TICKET"-*|*-"$TICKET"|*-"$TICKET"-*) return 0 ;; esac
    return 1
}

# Prints the failed check for a worktree, or nothing when all pass.
failed_check() {
    local wt="$1" repo="$2" branch="$3" base="$4" merged
    merged=$(pr_merged "$repo" "$branch")
    if [ "$merged" = "2" ]; then emit "pull request lookup failed"; return; fi
    if [ "$merged" != "0" ]; then emit "no merged pull request"; return; fi
    fetch_once "$repo" "$base"
    if ! git -C "$repo" merge-base --is-ancestor "$branch" "origin/$base" 2>/dev/null; then
        emit "branch not on origin/$base"; return
    fi
    if [ -n "$(git -C "$wt" status --porcelain 2>/dev/null)" ]; then
        emit "uncommitted or untracked files"; return
    fi
    if [ -n "$(blocking_ignored "$wt")" ]; then
        emit "ignored files"; return
    fi
    if is_current "$wt"; then emit "current worktree"; return; fi
}

REMOVED_N=0
KEPT_N=0

keep() { emit "KEEP    $1"; KEPT_N=$((KEPT_N + 1)); }

apply_removal() {
    local wt="$1" repo="$2" branch="$3" name="$4"
    if git -C "$repo" worktree remove "$wt"; then
        git -C "$repo" branch -d "$branch" >/dev/null 2>&1 \
            || emit "        note: branch $branch kept (branch -d refused)"
        emit "REMOVED $name [$branch]"; REMOVED_N=$((REMOVED_N + 1))
    else
        keep "$name [$branch] (git worktree remove refused)"
    fi
}

sweep_one() {
    local wt="$1" name branch common repo base reason
    name=$(basename "$wt")
    if ! git -C "$wt" rev-parse --git-dir >/dev/null 2>&1; then
        keep "$name (not a git worktree)"; return
    fi
    branch=$(git -C "$wt" branch --show-current 2>/dev/null)
    if [ -n "$TICKET" ] && ! matches_ticket "$name" "$branch"; then return; fi
    if [ -z "$branch" ]; then keep "$name (detached HEAD)"; return; fi
    common=$(git -C "$wt" rev-parse --path-format=absolute --git-common-dir 2>/dev/null)
    repo="${common%/.git}"
    base=$(base_branch "$repo")
    if [ -z "$base" ]; then keep "$name [$branch] (no remote base branch)"; return; fi
    reason=$(failed_check "$wt" "$repo" "$branch" "$base")
    if [ -n "$reason" ]; then keep "$name [$branch] ($reason)"; return; fi
    if [ "$APPLY" -eq 0 ]; then
        emit "REMOVE  $name [$branch] (dry run)"; REMOVED_N=$((REMOVED_N + 1)); return
    fi
    apply_removal "$wt" "$repo" "$branch" "$name"
}

parse_args() {
    while [ $# -gt 0 ]; do
        case "$1" in
            --apply) APPLY=1 ;;
            --root) shift; ROOT="${1:-}" ;;
            --ticket) shift; TICKET="${1:-}" ;;
            *) echo "usage: worktree_sweep.sh [--apply] [--root DIR] [--ticket KEY]" >&2; exit 2 ;;
        esac
        shift
    done
}

main() {
    local wt
    parse_args "$@"
    [ -n "$ROOT" ] || ROOT=$(default_root)
    if [ -z "$ROOT" ] || [ ! -d "$ROOT" ]; then
        echo "worktree root not found: ${ROOT:-not configured}" >&2; exit 2
    fi
    for wt in "$ROOT"/*/; do
        [ -d "$wt" ] || continue
        if [ -L "${wt%/}" ]; then
            if [ -z "$TICKET" ] || matches_ticket "$(basename "$wt")" ""; then keep "$(basename "$wt") (symlink)"; fi
            continue
        fi
        sweep_one "${wt%/}"
    done
    emit "---"
    if [ "$APPLY" -eq 0 ]; then
        emit "dry run: $REMOVED_N would be removed, $KEPT_N kept. Rerun with --apply to remove."
    else
        emit "applied: $REMOVED_N removed, $KEPT_N kept."
    fi
}

main "$@"
