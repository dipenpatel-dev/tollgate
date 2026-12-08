#!/usr/bin/env bash
# Installer tests CH-01 to CH-06 (TG-5, block B-02): the fixed code home, the kept previous copy and --rollback.
# Sourced by run.sh, which supplies check(), WORK and TOLLGATE_DIR. Run on its own, it sets those up itself.
# Every install runs in a throwaway home (see helpers.sh). The runs after the first pin TOLLGATE_STATE_DIR, so
# these checks do not depend on what the rest of the install saves about the base folder.
# Author: Dipen Patel (dipenpatel-dev)
# Date:
# Ticket: TG-5
# ChangeLog:
#   TG-5: created.
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"

CH_STANDALONE=0
if ! declare -F check >/dev/null 2>&1; then
    CH_STANDALONE=1
    set -uo pipefail
    clean_inherited_env
    TOLLGATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
    WORK="$(mktemp -d)"
    trap 'chmod -R u+rwx "$WORK" 2>/dev/null; rm -rf "$WORK"' EXIT
    mkdir -p "$WORK/suite-home"
    export HOME="$WORK/suite-home" PYTHONDONTWRITEBYTECODE=1 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
    PASS=0; FAIL=0
    check() {
        if [ "$2" = true ]; then echo "PASS : $1"; PASS=$((PASS + 1)); else echo "FAIL : $1"; FAIL=$((FAIL + 1)); fi
    }
fi

echo "── CH fixed code home and rollback ─────────────────────────────"

# ch_put_repo HOME NAME -> prints a private copy of the repo at HOME/Downloads/NAME, with a top-level .git
# and a top-level memory file added, so the copy rules have something to drop.
ch_put_repo() {
    local dest="$1/Downloads/$2"
    mkdir -p "$dest"
    tar -C "$TOLLGATE_DIR" --exclude=.git --exclude=__pycache__ -cf - . | tar -C "$dest" -xf -
    mkdir -p "$dest/.git" "$dest/memory"
    echo "ref: refs/heads/main" > "$dest/.git/HEAD"
    echo "a private note" > "$dest/memory/note.md"
    printf '%s' "$dest"
}

ch_args() { printf '%s\n' --non-interactive --name "Ada Tester" --vault "$1/vault" --skip-venv; }

# ch_install HOME REPO [extra args...]: one harness run of REPO/install.sh with the answers as flags.
# CH_STATE (when set) pins TOLLGATE_STATE_DIR for the run.
ch_install() {
    local h="$1" repo="$2"; shift 2
    local -a given=()
    while IFS= read -r _line; do given+=("$_line"); done < <(ch_args "$h")
    if [ -n "${CH_STATE:-}" ]; then
        TOLLGATE_STATE_DIR="$CH_STATE" INSTALL_REPO="$repo" run_install "$h" "${given[@]}" "$@"
    else
        INSTALL_REPO="$repo" run_install "$h" "${given[@]}" "$@"
    fi
}

# ch_sums FOLDER -> a checksum line for every file under it, sorted.
ch_sums() { find "$1" -type f -exec shasum {} + 2>/dev/null | sort; }
ch_version() { tr -d ' \r\n' < "$1/VERSION" 2>/dev/null; }

# ── CH-01 first run from a download folder ───────────────────────────────────
H=$(new_world ch-01); BASE="$H/Developer/$FAKE_USER"; DOT="$BASE/tollgate-dotfiles"; ST="$BASE/tollgate-state"
X=$(ch_put_repo "$H" tollgate-x); V1=$(ch_version "$X")
CH_STATE="" ch_install "$H" "$X"
check "CH-01 first run from a download folder: the fixed folder has install.sh, no top-level .git or memory, memory code kept" \
    "$([ -f "$DOT/install.sh" ] && [ ! -e "$DOT/.git" ] && [ ! -e "$DOT/memory" ] && [ -f "$DOT/scripts/core/memory/_enums.py" ] \
       && [ -f "$DOT/installer/code_home.py" ] && [ ! -e "$DOT.new" ] && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"

# ── CH-02 second run from another download folder keeps the first copy ───────
Y=$(ch_put_repo "$H" tollgate-y); echo "9.9.9" > "$Y/VERSION"
CH_STATE="$ST" ch_install "$H" "$Y"
check "CH-02 second run: previous holds the first VERSION and the fixed folder reads 9.9.9" \
    "$([ "$(ch_version "$ST/backups/code/previous")" = "$V1" ] && [ "$(ch_version "$DOT")" = "9.9.9" ] && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"

# ── CH-03 --rollback goes back, and forward again ────────────────────────────
CH_STATE="$ST" ch_install "$H" "$DOT" --rollback; rc1=$?
v_back=$(ch_version "$DOT")
CH_STATE="$ST" ch_install "$H" "$DOT" --rollback; rc2=$?
v_forward=$(ch_version "$DOT")
check "CH-03 --rollback restores the first VERSION, a second --rollback brings back 9.9.9" \
    "$([ "$v_back" = "$V1" ] && [ "$v_forward" = "9.9.9" ] && echo true || { echo "  rc=$rc1/$rc2 back=$v_back forward=$v_forward" >&2; echo false; })"

# ── CH-04 only a legacy backup: --rollback stops and changes nothing ─────────
H=$(new_world ch-04); BASE="$H/Developer/$FAKE_USER"; DOT="$BASE/tollgate-dotfiles"; ST="$BASE/tollgate-state"
mkdir -p "$DOT"; echo "old code" > "$DOT/install.sh"; echo "0.5.0" > "$DOT/VERSION"
X=$(ch_put_repo "$H" tollgate-x)
CH_STATE="$ST" ch_install "$H" "$X"
_legacy=$(ls -d "$ST"/backups/legacy-code-* 2>/dev/null | head -1)
_before=$(ch_sums "$DOT")
CH_STATE="$ST" ch_install "$H" "$DOT" --rollback; rc=$?
check "CH-04 only a legacy-code backup: --rollback exits non-zero, says nothing was changed, files under the fixed folder unchanged" \
    "$([ $rc -ne 0 ] && [ -n "$_legacy" ] && [ ! -e "$ST/backups/code/previous" ] && [ "$(ch_sums "$DOT")" = "$_before" ] \
       && grep -q 'nothing changed' "$H/../last.out" && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"

# ── CH-05 the fixed folder is a git clone: stop, change nothing ──────────────
H=$(new_world ch-05); BASE="$H/Developer/$FAKE_USER"; DOT="$BASE/tollgate-dotfiles"; ST="$BASE/tollgate-state"
mkdir -p "$DOT"; tar -C "$TOLLGATE_DIR" --exclude=.git --exclude=__pycache__ -cf - . | tar -C "$DOT" -xf -
GIT_CH=(git -C "$DOT" -c user.name=tester -c user.email=tester@example.invalid -c commit.gpgsign=false)
"${GIT_CH[@]}" init -q && "${GIT_CH[@]}" add -A && "${GIT_CH[@]}" commit -q -m "seed"
_head=$("${GIT_CH[@]}" rev-parse HEAD)
X=$(ch_put_repo "$H" tollgate-x)
CH_STATE="$ST" ch_install "$H" "$X"; rc=$?
check "CH-05 fixed folder is a git clone: exit 1, names git pull, git status clean, HEAD unchanged, nothing staged" \
    "$([ $rc -eq 1 ] && grep -q 'git clone' "$H/../last.out" && grep -q 'pull' "$H/../last.out" \
       && [ -z "$("${GIT_CH[@]}" status --porcelain)" ] && [ "$("${GIT_CH[@]}" rev-parse HEAD)" = "$_head" ] && [ ! -e "$DOT.new" ] && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"

# ── CH-06 the parent folder is read-only: stop, settings untouched ───────────
H=$(new_world ch-06); BASE="$H/Developer/$FAKE_USER"; ST="$BASE/tollgate-state"
seed_user_settings "$H"; mkdir -p "$BASE"; _settings_before=$(cksum < "$H/.claude/settings.json")
X=$(ch_put_repo "$H" tollgate-x)
chmod 555 "$BASE"
CH_STATE="$ST" ch_install "$H" "$X"; rc=$?
chmod 755 "$BASE"
check "CH-06 read-only parent folder: exit non-zero, nothing copied, settings.json unchanged" \
    "$([ $rc -ne 0 ] && [ ! -e "$BASE/tollgate-dotfiles" ] && [ ! -e "$BASE/tollgate-dotfiles.new" ] \
       && [ "$(cksum < "$H/.claude/settings.json")" = "$_settings_before" ] && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"

if [ "$CH_STANDALONE" = 1 ]; then
    echo ""
    echo "Results: $PASS passed, $FAIL failed"
    [ "$FAIL" -eq 0 ] && exit 0 || exit 1
fi
