#!/usr/bin/env bash
# Installer tests TG6-01 to TG6-17 (TG-6): a rerun keeps a skill the person changed or linked,
# --replace-commands replaces it after a backup, and the manifest records a fingerprint per skill written.
# TG6-01 to TG6-06 (block B-01) cover the basic keep rule. TG6-07 to TG6-17 (block B-03) cover an older installer
# that ran in between, a run killed at each stop point, a failed record write, a move between two versions that
# both keep fingerprints, and links that are never moved by an upgrade, a drop or --uninstall.
# Sourced by run.sh, which supplies check(), WORK and TOLLGATE_DIR. Run on its own, it sets those up itself.
# Every install runs in a throwaway home (see helpers.sh). Shipped text is changed only in a private repo copy.
# Author: Dipen Patel (dipenpatel-dev)
# Date:
# Ticket: TG-6
# ChangeLog:
#   TG-6: created.
#   TG-6 (B-03): added TG6-07 to TG6-17 and the helpers tk_old_repo, tk_kill_repo and tk_fail_repo.
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"

TK_STANDALONE=0
if ! declare -F check >/dev/null 2>&1; then
    TK_STANDALONE=1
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

echo "── TG6 keep edited skills on upgrade ───────────────────────────"

TK_SKILL="tg-start.md"
TK_EDIT="my own line, added after install"
TK_SHIPPED_CHANGE="shipped change for the TG6 tests"

# tk_install HOME REPO [extra args...]: one harness run of REPO/install.sh with the answers as flags.
tk_install() {
    local h="$1" repo="$2"; shift 2
    INSTALL_REPO="$repo" run_install "$h" --non-interactive --name "Ada Tester" --vault "$h/../vault" --skip-venv "$@"
}

tk_sha() { python3 -I -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$1" 2>/dev/null; }
tk_manifest() { echo "$(state_home "$1")/config/manifest.json"; }

# tk_record HOME NAME -> the fingerprint recorded for NAME, or nothing.
tk_record() {
    python3 -I - "$(tk_manifest "$1")" "$2" <<'PY'
import json, sys
try:
    print(json.load(open(sys.argv[1])).get("command_hashes", {}).get(sys.argv[2], ""))
except (OSError, ValueError):
    print("")
PY
}

# tk_all_recorded HOME -> "true" when every tg-*.md in the commands folder has a record equal to its checksum.
tk_all_recorded() {
    python3 -I - "$(tk_manifest "$1")" "$1/.claude/commands" <<'PY'
import glob, hashlib, json, os, sys
rec = json.load(open(sys.argv[1])).get("command_hashes", {})
files = sorted(glob.glob(os.path.join(sys.argv[2], "tg-*.md")))
ok = bool(files) and len(rec) == len(files) and all(
    rec.get(os.path.basename(f)) == hashlib.sha256(open(f, "rb").read()).hexdigest() for f in files)
print("true" if ok else "false")
PY
}

tk_sums() { find "$1" -name 'tg-*.md' -type f -exec cksum {} + 2>/dev/null | sort; }
tk_fail() { tail -8 "$1/../last.out" >&2; echo false; }

# A TG6_* variable set in the caller must never reach a run, so the hooks below are the only source of them.
for _tk_v in $(compgen -v | grep -E '^TG6_' || true); do unset "$_tk_v" 2>/dev/null || true; done

TK_M1="TG6 shipped change one"
TK_M2="TG6 shipped change two"
TK_OLD_LINE="TG6 line written by the older installer"
TK_NAMES=()
for _tk_f in "$TOLLGATE_DIR/commands/"tg-*.md; do TK_NAMES+=("$(basename "$_tk_f")"); done

# tk_need HOME MESSAGE CMD...: run CMD; when it fails, say which assertion failed and show the end of the last run.
tk_need() {
    local h="$1" m="$2"; shift 2
    "$@" && return 0
    echo "TG6 assertion failed: $m" >&2
    tail -8 "$h/../last.out" >&2
    return 1
}

tk_has() { grep -qF -- "$2" "$1"; }
tk_lacks() { ! grep -qF -- "$2" "$1"; }
tk_unmarked() { ! tk_marked "$1"; }
tk_is_link() { [ -L "$1" ]; }
tk_is_file() { [ -f "$1" ] && [ ! -L "$1" ]; }
tk_is_gone() { [ ! -e "$1" ] && [ ! -L "$1" ]; }
tk_last() { echo "$1/../last.out"; }

# tk_rec_key HOME KEY NAME -> the value under KEY (command_hashes or command_hashes_before) for NAME, or nothing.
tk_rec_key() {
    python3 -I - "$(tk_manifest "$1")" "$2" "$3" <<'PY'
import json, sys
try:
    print(json.load(open(sys.argv[1])).get(sys.argv[2], {}).get(sys.argv[3], ""))
except (OSError, ValueError, AttributeError):
    print("")
PY
}

# tk_marked HOME: success when the record mark is in the manifest's commands list.
tk_marked() {
    python3 -I - "$(tk_manifest "$1")" <<'PY'
import json, sys
try:
    sys.exit(0 if ".tollgate-fingerprints" in json.load(open(sys.argv[1])).get("commands", []) else 1)
except (OSError, ValueError, TypeError):
    sys.exit(1)
PY
}

# tk_entry_ok HOME NAME: success when the file's checksum is one of the fingerprints recorded for NAME.
tk_entry_ok() {
    local sum; sum="$(tk_sha "$1/.claude/commands/$2")"
    [ -n "$sum" ] && { [ "$(tk_rec_key "$1" command_hashes "$2")" = "$sum" ] || [ "$(tk_rec_key "$1" command_hashes_before "$2")" = "$sum" ]; }
}

# tk_all_have HOME MARK [SKIP1 [SKIP2]]: success when every skill but the skipped ones holds MARK.
tk_all_have() {
    local h="$1" mark="$2" skip1="${3:-}" skip2="${4:-}" n
    for n in "${TK_NAMES[@]}"; do
        [ "$n" = "$skip1" ] || [ "$n" = "$skip2" ] || grep -qF -- "$mark" "$h/.claude/commands/$n" || return 1
    done
}

# tk_none_have HOME MARK [SKIP]: success when no skill but the skipped one holds MARK.
tk_none_have() {
    local h="$1" mark="$2" skip="${3:-}" n
    for n in "${TK_NAMES[@]}"; do
        [ "$n" = "$skip" ] || ! grep -qF -- "$mark" "$h/.claude/commands/$n" || return 1
    done
}

# tk_bak_has HOME NAME TEXT: success when some backup of the skill NAME holds TEXT.
tk_bak_has() {
    local f
    for f in "$(bak_prefix "$1" "$1/.claude/commands/$2")".bak.*; do
        [ -f "$f" ] && grep -qF -- "$3" "$f" && return 0
    done
    return 1
}

# tk_bak_sha HOME NAME SHA: success when some backup of the skill NAME has the checksum SHA.
tk_bak_sha() {
    local f
    for f in "$(bak_prefix "$1" "$1/.claude/commands/$2")".bak.*; do
        [ -f "$f" ] && [ "$(tk_sha "$f")" = "$3" ] && return 0
    done
    return 1
}

# tk_change REPO MARK: add one line to every shipped skill of a private repo copy.
tk_change() {
    local f
    for f in "$1/commands/"tg-*.md; do echo "$2" >> "$f"; done
}

# tk_run_with HOME REPO VAR=VALUE [args...]: one install with a single TG6_* variable set. The subshell
# keeps the variable out of every later run.
tk_run_with() {
    local h="$1" repo="$2" kv="$3"; shift 3
    ( export "$kv"; tk_install "$h" "$repo" "$@" )
}

# tk_old_repo NAME -> a repo copy that models the older installer on the record: its manifest.py is the saved
# older one (no mark, keeps unknown keys), and two skills carry an extra line so a run of it rewrites them.
tk_old_repo() {
    local r fx="$TOLLGATE_DIR/tests/installer/fixtures/manifest_0622110.py"
    [ -f "$fx" ] || { echo "TG6 setup failed: fixture missing: $fx" >&2; return 1; }
    r="$(clone_repo "$1")" || return 1
    cp "$fx" "$r/installer/manifest.py" || return 1
    echo "$TK_OLD_LINE" >> "$r/commands/${TK_NAMES[0]}" || return 1
    echo "$TK_OLD_LINE" >> "$r/commands/${TK_NAMES[1]}" || return 1
    echo "$r"
}

# tk_kill_repo NAME -> a repo copy whose install.sh stops itself (kill -9) at a place chosen by a TG6_* variable:
# TG6_KILL_BEFORE=NAME before the skill NAME is written, TG6_KILL_AT=NAME after it, TG6_KILL_SYNC=1 before
# sync-commands, TG6_KILL_SET=1 after it (before set-hashes), TG6_KILL_BACKUP=NAME right after the backup move
# inside install_rendered. Each hook prints "TG6 KILLED ..." first. A patch anchor that is not found exactly once
# fails the helper with a message, so a test can never pass because a hook silently did not apply.
tk_kill_repo() {
    local r; r="$(clone_repo "$1")" || return 1
    python3 -I - "$r/install.sh" <<'PY' || return 1
import sys
path = sys.argv[1]
src = open(path, encoding="utf-8").read()
edits = [
    ('\n  install_rendered "$_tmp" "$dest"\n',
     '\n  if [ "${TG6_KILL_BEFORE:-}" = "$dest_name" ]; then echo "TG6 KILLED before the write of $dest_name"; kill -9 $$; fi\n'
     '  install_rendered "$_tmp" "$dest"\n'
     '  if [ "${TG6_KILL_AT:-}" = "$dest_name" ]; then echo "TG6 KILLED after the write of $dest_name"; kill -9 $$; fi\n'),
    ('\npython3 "$REPO_DIR/installer/manifest.py" sync-commands --manifest "$MANIFEST"',
     '\nif [ -n "${TG6_KILL_SYNC:-}" ]; then echo "TG6 KILLED before sync-commands"; kill -9 $$; fi'
     '\npython3 "$REPO_DIR/installer/manifest.py" sync-commands --manifest "$MANIFEST"'),
    ('\nif [ ${#_NEW_CMD_HASHES[@]} -gt 0 ]; then\n',
     '\nif [ -n "${TG6_KILL_SET:-}" ]; then echo "TG6 KILLED before set-hashes"; kill -9 $$; fi'
     '\nif [ ${#_NEW_CMD_HASHES[@]} -gt 0 ]; then\n'),
    ('\n    mv "$path" "$target" || return 1\n',
     '\n    mv "$path" "$target" || return 1\n'
     '    if [ "${TG6_KILL_BACKUP:-}" = "$(basename "$path")" ]; then echo "TG6 KILLED after the backup move of $(basename "$path")"; kill -9 $$; fi\n'),
]
for old, new in edits:
    n = src.count(old)
    if n != 1:
        print("TG6 patch anchor found %d times, expected exactly 1: %r" % (n, old.strip()), file=sys.stderr)
        sys.exit(1)
    src = src.replace(old, new)
open(path, "w", encoding="utf-8").write(src)
PY
    echo "$r"
}

# tk_fail_repo NAME stage|set -> a repo copy whose manifest.py stage_hashes (or set_hashes) always fails (return 1).
tk_fail_repo() {
    local r; r="$(clone_repo "$1")" || return 1
    python3 -I - "$r/installer/manifest.py" "$2" <<'PY' || return 1
import re, sys
path, which = sys.argv[1], sys.argv[2]
if which not in ("stage", "set"):
    print("TG6 tk_fail_repo: unknown function %r" % which, file=sys.stderr)
    sys.exit(1)
src = open(path, encoding="utf-8").read()
pat = re.compile(r"^def %s_hashes\([^\n]*\)[^\n]*:\n" % which, re.M)
found = pat.findall(src)
if len(found) != 1:
    print("TG6 patch anchor found %d times, expected exactly 1: def %s_hashes(" % (len(found), which), file=sys.stderr)
    sys.exit(1)
src = pat.sub(lambda m: m.group(0) + "    return 1\n", src, count=1)
compile(src, path, "exec")
open(path, "w", encoding="utf-8").write(src)
PY
    echo "$r"
}

# tk_old_flow ID EDIT_BEFORE_UPGRADE (0 or 1) -> true or false. Install, a run of the older-installer model,
# then the current installer. With EDIT 0 an edit made after the upgrade is also checked on the next run.
tk_old_flow() {
    local id="$1" edit="$2" h r o c sums0 s3="${TK_NAMES[2]}" s1="${TK_NAMES[0]}" s2="${TK_NAMES[1]}" rc
    h="$(new_world "$id")"; r="$(clone_repo "$id-r")"; c="$h/.claude/commands"
    tk_install "$h" "$r"; rc=$?
    tk_need "$h" "first install exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    sums0="$(tk_sums "$c")"
    o="$(tk_old_repo "$id-old")" || { echo false; return 0; }
    tk_install "$h" "$o"; rc=$?
    tk_need "$h" "older run exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "older run rewrote $s1" tk_has "$c/$s1" "$TK_OLD_LINE" || { echo false; return 0; }
    tk_need "$h" "older run rewrote $s2" tk_has "$c/$s2" "$TK_OLD_LINE" || { echo false; return 0; }
    tk_need "$h" "older run erased the mark" tk_unmarked "$h" || { echo false; return 0; }
    tk_need "$h" "older run kept command_hashes" [ -n "$(tk_rec_key "$h" command_hashes "$s1")" ] || { echo false; return 0; }
    if [ "$edit" = 1 ]; then echo "$TK_EDIT" >> "$c/$s3"; fi
    tk_install "$h" "$r"; rc=$?
    tk_need "$h" "upgrade exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "every skill equals the shipped text again" [ "$(tk_sums "$c")" = "$sums0" ] || { echo false; return 0; }
    tk_need "$h" "backup of $s1 holds the older text" tk_bak_has "$h" "$s1" "$TK_OLD_LINE" || { echo false; return 0; }
    tk_need "$h" "backup of $s2 holds the older text" tk_bak_has "$h" "$s2" "$TK_OLD_LINE" || { echo false; return 0; }
    if [ "$edit" = 1 ]; then
        tk_need "$h" "backup of $s3 holds the edit" tk_bak_has "$h" "$s3" "$TK_EDIT" || { echo false; return 0; }
    fi
    tk_need "$h" "every skill recorded after the upgrade" [ "$(tk_all_recorded "$h")" = true ] || { echo false; return 0; }
    tk_need "$h" "mark present after the upgrade" tk_marked "$h" || { echo false; return 0; }
    if [ "$edit" = 0 ]; then
        local before
        echo "$TK_EDIT" >> "$c/$s1"; before="$(tk_sha "$c/$s1")"
        tk_change "$r" "$TK_M1"
        tk_install "$h" "$r"; rc=$?
        tk_need "$h" "run after the edit, exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
        tk_need "$h" "edit made after the upgrade is kept" [ "$(tk_sha "$c/$s1")" = "$before" ] || { echo false; return 0; }
        tk_need "$h" "kept skill is named" tk_has "$(tk_last "$h")" "Kept $s1: you changed it" || { echo false; return 0; }
        tk_need "$h" "unedited skills took the new text" tk_all_have "$h" "$TK_M1" "$s1" || { echo false; return 0; }
    fi
    echo true
}

# tk_kill_flow ID MODE EDIT -> true or false. MODE: at, sync, set, before or backup (see tk_kill_repo).
# Install, kill an install of changed text at MODE, check the disk against the stop-point table, rerun with the
# same text, then upgrade with changed text. EDIT 1 edits one skill already written and one not yet written
# (for the later modes, both are written) between the kill and the rerun: both must stay kept to the end.
tk_kill_flow() {
    local id="$1" mode="$2" edit="$3" h k c1 c2 kv rc old2 e1="" e3="" n
    local c s1="${TK_NAMES[0]}" s2="${TK_NAMES[1]}" s3="${TK_NAMES[2]}" s4="${TK_NAMES[3]}"
    h="$(new_world "$id")"; c="$h/.claude/commands"
    tk_install "$h" "$(clone_repo "$id-r0")"; rc=$?
    tk_need "$h" "first install exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    old2="$(tk_sha "$c/$s2")"
    k="$(tk_kill_repo "$id-k")" || { echo false; return 0; }
    tk_change "$k" "$TK_M1"
    case "$mode" in
        at)     kv="TG6_KILL_AT=$s2" ;;
        before) kv="TG6_KILL_BEFORE=$s2" ;;
        backup) kv="TG6_KILL_BACKUP=$s2" ;;
        sync)   kv="TG6_KILL_SYNC=1" ;;
        set)    kv="TG6_KILL_SET=1" ;;
    esac
    tk_run_with "$h" "$k" "$kv"; rc=$?
    tk_need "$h" "the run was killed (exit code not zero)" [ "$rc" -ne 0 ] || { echo false; return 0; }
    tk_need "$h" "the kill hook fired" tk_has "$(tk_last "$h")" "TG6 KILLED" || { echo false; return 0; }
    tk_need "$h" "the record is still marked" tk_marked "$h" || { echo false; return 0; }
    case "$mode" in
        at)
            tk_need "$h" "$s1 and $s2 hold the new text" bash -c 'grep -qF -- "$1" "$2" && grep -qF -- "$1" "$3"' _ "$TK_M1" "$c/$s1" "$c/$s2" || { echo false; return 0; }
            tk_need "$h" "$s3 and $s4 hold the old text" bash -c '! grep -qF -- "$1" "$2" && ! grep -qF -- "$1" "$3"' _ "$TK_M1" "$c/$s3" "$c/$s4" || { echo false; return 0; }
            for n in "$s1" "$s2" "$s3" "$s4"; do
                tk_need "$h" "the file $n matches an entry of the record" tk_entry_ok "$h" "$n" || { echo false; return 0; }
            done
            tk_need "$h" "$s2 record holds the old fingerprint as before" [ "$(tk_rec_key "$h" command_hashes_before "$s2")" = "$old2" ] || { echo false; return 0; }
            ;;
        before)
            tk_need "$h" "$s1 holds the new text" tk_has "$c/$s1" "$TK_M1" || { echo false; return 0; }
            tk_need "$h" "$s2 still holds the old text" tk_lacks "$c/$s2" "$TK_M1" || { echo false; return 0; }
            tk_need "$h" "$s2 file equals the before fingerprint" [ "$(tk_rec_key "$h" command_hashes_before "$s2")" = "$old2" ] || { echo false; return 0; }
            tk_need "$h" "$s2 record already holds the new fingerprint" bash -c '[ -n "$1" ] && [ "$1" != "$2" ]' _ "$(tk_rec_key "$h" command_hashes "$s2")" "$old2" || { echo false; return 0; }
            tk_need "$h" "$s3 was not reached" tk_lacks "$c/$s3" "$TK_M1" || { echo false; return 0; }
            ;;
        backup)
            tk_need "$h" "$s2 is missing after the backup move" tk_is_gone "$c/$s2" || { echo false; return 0; }
            tk_need "$h" "the backup holds the old text of $s2" tk_bak_sha "$h" "$s2" "$old2" || { echo false; return 0; }
            tk_need "$h" "$s2 record holds the old fingerprint as before" [ "$(tk_rec_key "$h" command_hashes_before "$s2")" = "$old2" ] || { echo false; return 0; }
            tk_need "$h" "$s1 holds the new text" tk_has "$c/$s1" "$TK_M1" || { echo false; return 0; }
            ;;
        sync|set)
            tk_need "$h" "every skill holds the new text" tk_all_have "$h" "$TK_M1" || { echo false; return 0; }
            tk_need "$h" "set-hashes has not run: $s1 still has a before entry" [ -n "$(tk_rec_key "$h" command_hashes_before "$s1")" ] || { echo false; return 0; }
            for n in "$s1" "$s2" "$s3" "$s4"; do
                tk_need "$h" "the file $n matches an entry of the record" tk_entry_ok "$h" "$n" || { echo false; return 0; }
            done
            ;;
    esac
    if [ "$edit" = 1 ]; then
        echo "$TK_EDIT" >> "$c/$s1"; echo "$TK_EDIT" >> "$c/$s3"
        e1="$(tk_sha "$c/$s1")"; e3="$(tk_sha "$c/$s3")"
    fi
    c1="$(clone_repo "$id-c1")"; tk_change "$c1" "$TK_M1"
    tk_install "$h" "$c1"; rc=$?
    tk_need "$h" "rerun with the same text, exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    if [ "$edit" = 1 ]; then
        tk_need "$h" "rerun: $s1 unchanged" [ "$(tk_sha "$c/$s1")" = "$e1" ] || { echo false; return 0; }
        tk_need "$h" "rerun: $s3 unchanged" [ "$(tk_sha "$c/$s3")" = "$e3" ] || { echo false; return 0; }
        tk_need "$h" "rerun names $s1" tk_has "$(tk_last "$h")" "Kept $s1:" || { echo false; return 0; }
        tk_need "$h" "rerun names $s3" tk_has "$(tk_last "$h")" "Kept $s3:" || { echo false; return 0; }
        tk_need "$h" "rerun: every other skill holds the new text" tk_all_have "$h" "$TK_M1" "$s1" "$s3" || { echo false; return 0; }
    else
        tk_need "$h" "rerun: every skill holds the new text" tk_all_have "$h" "$TK_M1" || { echo false; return 0; }
        tk_need "$h" "rerun keeps nothing" tk_lacks "$(tk_last "$h")" "Kept " || { echo false; return 0; }
    fi
    c2="$(clone_repo "$id-c2")"; tk_change "$c2" "$TK_M1"; tk_change "$c2" "$TK_M2"
    tk_install "$h" "$c2"; rc=$?
    tk_need "$h" "upgrade with changed text, exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    if [ "$edit" = 1 ]; then
        tk_need "$h" "upgrade: $s1 unchanged" [ "$(tk_sha "$c/$s1")" = "$e1" ] || { echo false; return 0; }
        tk_need "$h" "upgrade: $s3 unchanged" [ "$(tk_sha "$c/$s3")" = "$e3" ] || { echo false; return 0; }
        tk_need "$h" "upgrade names $s1" tk_has "$(tk_last "$h")" "Kept $s1:" || { echo false; return 0; }
        tk_need "$h" "upgrade names $s3" tk_has "$(tk_last "$h")" "Kept $s3:" || { echo false; return 0; }
        tk_need "$h" "upgrade: every other skill holds the changed text" tk_all_have "$h" "$TK_M2" "$s1" "$s3" || { echo false; return 0; }
    else
        tk_need "$h" "upgrade: every skill holds the changed text" tk_all_have "$h" "$TK_M2" || { echo false; return 0; }
        tk_need "$h" "upgrade keeps nothing" tk_lacks "$(tk_last "$h")" "Kept " || { echo false; return 0; }
        tk_need "$h" "every skill recorded after the upgrade" [ "$(tk_all_recorded "$h")" = true ] || { echo false; return 0; }
    fi
    echo true
}

# ── TG6-01 an untouched skill takes the new shipped text, and the record follows ─
H=$(new_world tg601); R=$(clone_repo tg601-repo); D="$H/.claude/commands/$TK_SKILL"
tk_install "$H" "$R"
echo "$TK_SHIPPED_CHANGE" >> "$R/commands/$TK_SKILL"
tk_install "$H" "$R"; rc=$?
check "TG6-01 untouched skill is updated to the new shipped text and its record equals the new file" \
    "$([ $rc -eq 0 ] && grep -qF "$TK_SHIPPED_CHANGE" "$D" && [ "$(tk_record "$H" "$TK_SKILL")" = "$(tk_sha "$D")" ] \
       && echo true || tk_fail "$H")"

# ── TG6-02 an edited skill is kept and named, with the flag offered ──────────────
H=$(new_world tg602); R=$(clone_repo tg602-repo); D="$H/.claude/commands/$TK_SKILL"
tk_install "$H" "$R"
echo "$TK_EDIT" >> "$D"; before=$(tk_sha "$D")
echo "$TK_SHIPPED_CHANGE" >> "$R/commands/$TK_SKILL"
tk_install "$H" "$R"; rc=$?
check "TG6-02 edited skill keeps its checksum; the output names it and --replace-commands" \
    "$([ $rc -eq 0 ] && [ "$(tk_sha "$D")" = "$before" ] && grep -q "Kept $TK_SKILL: you changed it" "$H/../last.out" \
       && grep -q -- '--replace-commands' "$H/../last.out" && echo true || tk_fail "$H")"

# ── TG6-03 --replace-commands puts the shipped text back after a backup ──────────
H=$(new_world tg603); D="$H/.claude/commands/$TK_SKILL"
make_repo_copy
tk_install "$H" "$WORK/repo"; shipped=$(tk_sha "$D")
echo "$TK_EDIT" >> "$D"
tk_install "$H" "$WORK/repo" --replace-commands; rc=$?
bak=$(ls "$(bak_prefix "$H" "$D")".bak.* 2>/dev/null | head -1)
check "TG6-03 with --replace-commands the shipped text is back and the edit is in backups/files" \
    "$([ $rc -eq 0 ] && [ "$(tk_sha "$D")" = "$shipped" ] && [ -n "$bak" ] && grep -qF "$TK_EDIT" "$bak" \
       && echo true || tk_fail "$H")"

# ── TG6-04 a link is never written through, with or without the flag ────────────
H=$(new_world tg604); D="$H/.claude/commands/$TK_SKILL"; MINE="$H/my-skills/$TK_SKILL"
DANGLING="$H/.claude/commands/tg-save.md"; GONE="$H/my-skills/missing.md"
make_repo_copy
tk_install "$H" "$WORK/repo"
mkdir -p "$H/my-skills"; echo "my own skill" > "$MINE"; mine_sum=$(tk_sha "$MINE")
rm -f "$D" "$DANGLING"; ln -s "$MINE" "$D"; ln -s "$GONE" "$DANGLING"
tk_install "$H" "$WORK/repo"; rc1=$?
tk_install "$H" "$WORK/repo" --replace-commands; rc2=$?
check "TG6-04 links stay the same links, their targets are untouched, with and without the flag" \
    "$([ $rc1 -eq 0 ] && [ $rc2 -eq 0 ] && [ -L "$D" ] && [ "$(readlink "$D")" = "$MINE" ] && [ "$(tk_sha "$MINE")" = "$mine_sum" ] \
       && [ -L "$DANGLING" ] && [ "$(readlink "$DANGLING")" = "$GONE" ] && [ ! -e "$GONE" ] \
       && grep -q "Kept $TK_SKILL: it is a link" "$H/../last.out" && echo true || tk_fail "$H")"

# ── TG6-05 no record (an install from before TG-6): replaced with a backup, then recorded ─
H=$(new_world tg605); D="$H/.claude/commands/$TK_SKILL"
make_repo_copy
tk_install "$H" "$WORK/repo"; shipped=$(tk_sha "$D")
python3 -I - "$(tk_manifest "$H")" <<'PY'
import json, sys
data = json.load(open(sys.argv[1])); data.pop("command_hashes", None)
json.dump(data, open(sys.argv[1], "w"), indent=2, sort_keys=True)
PY
echo "$TK_EDIT" >> "$D"
tk_install "$H" "$WORK/repo"; rc=$?
bak=$(ls "$(bak_prefix "$H" "$D")".bak.* 2>/dev/null | head -1)
check "TG6-05 with no record the edited skill is replaced, the backup holds the edit, every skill is recorded after" \
    "$([ $rc -eq 0 ] && [ "$(tk_sha "$D")" = "$shipped" ] && [ -n "$bak" ] && grep -qF "$TK_EDIT" "$bak" \
       && [ "$(tk_all_recorded "$H")" = true ] && echo true || tk_fail "$H")"

# ── TG6-06 fresh install records every skill; reruns change nothing; uninstall removes them ─
H=$(new_world tg606); C="$H/.claude/commands"
make_repo_copy
tk_install "$H" "$WORK/repo"; rc1=$?
shipped_count=$(ls "$WORK/repo/commands/"tg-*.md | wc -l | tr -d ' ')
installed_count=$(ls "$C/"tg-*.md 2>/dev/null | wc -l | tr -d ' ')
all_rec=$(tk_all_recorded "$H"); s1=$(tk_sums "$C")
tk_install "$H" "$WORK/repo"; tk_install "$H" "$WORK/repo"; rc3=$?
s3=$(tk_sums "$C")
run_install "$H" --uninstall; rc4=$?
check "TG6-06 one record per installed skill, a second rerun changes no skill, --uninstall leaves no tg-*.md" \
    "$([ $rc1 -eq 0 ] && [ $rc3 -eq 0 ] && [ $rc4 -eq 0 ] && [ "$installed_count" = "$shipped_count" ] && [ "$all_rec" = true ] \
       && [ "$s1" = "$s3" ] && [ -z "$(ls "$C/"tg-*.md 2>/dev/null)" ] && echo true || tk_fail "$H")"

# ── TG6-07 an older installer ran in between: the next upgrade replaces with a backup, records, marks ─
check "TG6-07 after an older installer ran, the upgrade restores every skill with backups and a marked record; a later edit is kept" \
    "$(tk_old_flow tg607 0)"

# ── TG6-08 same, with an edit between the older run and the upgrade (U1: replaced, the backup holds it) ─
check "TG6-08 an edit made between the older run and the upgrade is replaced and the backup holds it" \
    "$(tk_old_flow tg608 1)"

# ── TG6-09 killed after a skill write, mid-loop ─────────────────────────────────
check "TG6-09 killed mid-loop after a write: rerun and upgrade update every unedited skill, both edits stay kept" \
    "$(tk_kill_flow tg609 at 1)"

# ── TG6-10 killed before sync-commands ──────────────────────────────────────────
check "TG6-10 killed before sync-commands: rerun and upgrade update every unedited skill, both edits stay kept" \
    "$(tk_kill_flow tg610 sync 1)"

# ── TG6-11 killed after sync-commands, before set-hashes ────────────────────────
check "TG6-11 killed after sync-commands before set-hashes: rerun and upgrade update every unedited skill, both edits stay kept" \
    "$(tk_kill_flow tg611 set 1)"

# ── TG6-12 a failed record write ────────────────────────────────────────────────
tk_fail_flow() {
    local h r f c1 c2 s1="${TK_NAMES[0]}" s2="${TK_NAMES[1]}" rc before
    # (a) set-hashes fails over a trusted record, then the shipped text changes
    h="$(new_world tg612a)"; r="$(clone_repo tg612a-r0)"
    tk_install "$h" "$r"; rc=$?
    tk_need "$h" "(a) first install exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    f="$(tk_fail_repo tg612a-f set)" || { echo false; return 0; }
    tk_change "$f" "$TK_M1"
    tk_install "$h" "$f"; rc=$?
    tk_need "$h" "(a) run with a failing set-hashes, exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "(a) the output names the failed record" tk_has "$(tk_last "$h")" "Could not record skill fingerprints" || { echo false; return 0; }
    tk_need "$h" "(a) every skill was written" tk_all_have "$h" "$TK_M1" || { echo false; return 0; }
    c2="$(clone_repo tg612a-c2)"; tk_change "$c2" "$TK_M1"; tk_change "$c2" "$TK_M2"
    tk_install "$h" "$c2"; rc=$?
    tk_need "$h" "(a) next upgrade exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "(a) every unedited skill updated" tk_all_have "$h" "$TK_M2" || { echo false; return 0; }
    tk_need "$h" "(a) nothing kept" tk_lacks "$(tk_last "$h")" "Kept " || { echo false; return 0; }
    # (b) stage-hashes fails: no skill is written, the failure is named, a normal run then updates all
    h="$(new_world tg612b)"; r="$(clone_repo tg612b-r0)"
    tk_install "$h" "$r"; rc=$?
    tk_need "$h" "(b) first install exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    before="$(tk_sums "$h/.claude/commands")"
    f="$(tk_fail_repo tg612b-f stage)" || { echo false; return 0; }
    tk_change "$f" "$TK_M1"
    tk_install "$h" "$f"; rc=$?
    tk_need "$h" "(b) run with a failing stage-hashes, exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "(b) no skill file changed" [ "$(tk_sums "$h/.claude/commands")" = "$before" ] || { echo false; return 0; }
    tk_need "$h" "(b) the output names the failure" tk_has "$(tk_last "$h")" "Could not save the record for $s1" || { echo false; return 0; }
    c1="$(clone_repo tg612b-c1)"; tk_change "$c1" "$TK_M1"
    tk_install "$h" "$c1"; rc=$?
    tk_need "$h" "(b) normal run exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "(b) every skill updated" tk_all_have "$h" "$TK_M1" || { echo false; return 0; }
    tk_need "$h" "(b) every skill recorded" [ "$(tk_all_recorded "$h")" = true ] || { echo false; return 0; }
    echo true
}
check "TG6-12 a failed set-hashes or stage-hashes loses no edit protection and never leaves a skill frozen" \
    "$(tk_fail_flow)"

# ── TG6-13 a move between two versions that both keep fingerprints ──────────────
tk_two_versions_flow() {
    local h a b c s1="${TK_NAMES[0]}" e rc
    h="$(new_world tg613)"; c="$h/.claude/commands"
    a="$(clone_repo tg613-a)"; tk_change "$a" "TG6 text of copy A"
    b="$(clone_repo tg613-b)"; tk_change "$b" "TG6 text of copy B"
    tk_install "$h" "$a"; rc=$?
    tk_need "$h" "install A exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    echo "$TK_EDIT" >> "$c/$s1"; e="$(tk_sha "$c/$s1")"
    tk_install "$h" "$b"; rc=$?
    tk_need "$h" "install B exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "B: the edit is unchanged" [ "$(tk_sha "$c/$s1")" = "$e" ] || { echo false; return 0; }
    tk_need "$h" "B: the edit is named" tk_has "$(tk_last "$h")" "Kept $s1:" || { echo false; return 0; }
    tk_need "$h" "B: other skills follow B" tk_all_have "$h" "TG6 text of copy B" "$s1" || { echo false; return 0; }
    tk_need "$h" "B: no other skill still holds A" tk_none_have "$h" "TG6 text of copy A" "$s1" || { echo false; return 0; }
    tk_install "$h" "$a"; rc=$?
    tk_need "$h" "install A again exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "A again: the edit is unchanged" [ "$(tk_sha "$c/$s1")" = "$e" ] || { echo false; return 0; }
    tk_need "$h" "A again: the edit is named" tk_has "$(tk_last "$h")" "Kept $s1:" || { echo false; return 0; }
    tk_need "$h" "A again: other skills follow A" tk_all_have "$h" "TG6 text of copy A" "$s1" || { echo false; return 0; }
    echo true
}
check "TG6-13 moving between two copies that keep fingerprints leaves an edit unchanged and named each time" \
    "$(tk_two_versions_flow)"

# ── TG6-14 uninstall and an upstream drop never move a link ────────────────────
tk_links_flow() {
    local h h2 r1 r2 c d1 d2 mine gone mine2 s1="${TK_NAMES[0]}" s2="${TK_NAMES[1]}" rc msum files
    h="$(new_world tg614)"; c="$h/.claude/commands"; d1="$c/$s1"; d2="$c/$s2"
    mine="$h/my-skills/$s1"; gone="$h/my-skills/missing.md"
    make_repo_copy
    tk_install "$h" "$WORK/repo"; rc=$?
    tk_need "$h" "install exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    mkdir -p "$h/my-skills"; echo "my own skill" > "$mine"; msum="$(tk_sha "$mine")"
    rm -f "$d1" "$d2"; ln -s "$mine" "$d1"; ln -s "$gone" "$d2"
    run_install "$h" --uninstall; rc=$?
    tk_need "$h" "uninstall exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "$s1 is still a link" tk_is_link "$d1" || { echo false; return 0; }
    tk_need "$h" "$s1 link target is the same" [ "$(readlink "$d1")" = "$mine" ] || { echo false; return 0; }
    tk_need "$h" "the target file is unchanged" [ "$(tk_sha "$mine")" = "$msum" ] || { echo false; return 0; }
    tk_need "$h" "$s2 is still a dangling link" tk_is_link "$d2" || { echo false; return 0; }
    tk_need "$h" "$s2 link target is the same" [ "$(readlink "$d2")" = "$gone" ] || { echo false; return 0; }
    tk_need "$h" "the link target was not created" [ ! -e "$gone" ] || { echo false; return 0; }
    tk_need "$h" "the output does not list $s1 as removed" tk_lacks "$(tk_last "$h")" "Removed command: $s1" || { echo false; return 0; }
    tk_need "$h" "the output does not list $s2 as removed" tk_lacks "$(tk_last "$h")" "Removed command: $s2" || { echo false; return 0; }
    tk_need "$h" "the output says $s1 was left in place" tk_has "$(tk_last "$h")" "Left in place, it is a link to your own file: $s1" || { echo false; return 0; }
    files="$(find "$c" -name 'tg-*.md' -type f 2>/dev/null | wc -l | tr -d ' ')"
    tk_need "$h" "no real tg-*.md file is left (found $files)" [ "$files" = 0 ] || { echo false; return 0; }
    # second world: a link and an upstream drop of that name
    h2="$(new_world tg614b)"; r1="$(clone_repo tg614b-r1)"; mine2="$h2/my-skills/$s2"
    tk_install "$h2" "$r1"; rc=$?
    tk_need "$h2" "second world: install exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    mkdir -p "$h2/my-skills"; echo "my own skill" > "$mine2"; msum="$(tk_sha "$mine2")"
    rm -f "$h2/.claude/commands/$s2"; ln -s "$mine2" "$h2/.claude/commands/$s2"
    r2="$(clone_repo tg614b-r2)"; rm -f "$r2/commands/$s2"
    tk_install "$h2" "$r2"; rc=$?
    tk_need "$h2" "second world: rerun exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h2" "second world: the link remains" tk_is_link "$h2/.claude/commands/$s2" || { echo false; return 0; }
    tk_need "$h2" "second world: same target" [ "$(readlink "$h2/.claude/commands/$s2")" = "$mine2" ] || { echo false; return 0; }
    tk_need "$h2" "second world: target unchanged" [ "$(tk_sha "$mine2")" = "$msum" ] || { echo false; return 0; }
    tk_need "$h2" "second world: the drop reached the link and left it" tk_has "$(tk_last "$h2")" "Left in place, it is a link to your own file: $s2" || { echo false; return 0; }
    tk_need "$h2" "second world: not reported as removed" tk_lacks "$(tk_last "$h2")" "Removed command dropped upstream: $s2" || { echo false; return 0; }
    echo true
}
check "TG6-14 --uninstall and an upstream drop leave a link in place with the same target, and remove every real skill" \
    "$(tk_links_flow)"

# ── TG6-15 killed after the record is saved and before the write ───────────────
check "TG6-15 killed after the save and before the write: the record holds both texts, rerun and upgrade update every skill" \
    "$(tk_kill_flow tg615 before 0)"

# ── TG6-16 killed inside install_rendered after the backup move ────────────────
check "TG6-16 killed after the backup move: the file is missing, the backup holds the old text, the rerun writes it" \
    "$(tk_kill_flow tg616 backup 0)"

# ── TG6-17 link, then the person's own file in its place ───────────────────────
tk_link_then_file_flow() {
    local h c d mine own rc osum bak s1="$TK_SKILL"
    h="$(new_world tg617)"; c="$h/.claude/commands"; d="$c/$s1"; mine="$h/my-skills/$s1"
    make_repo_copy
    tk_install "$h" "$WORK/repo"; rc=$?
    tk_need "$h" "install exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    mkdir -p "$h/my-skills"; echo "my own skill" > "$mine"
    rm -f "$d"; ln -s "$mine" "$d"
    tk_install "$h" "$WORK/repo"; rc=$?
    tk_need "$h" "run with the link, exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "the link remains" tk_is_link "$d" || { echo false; return 0; }
    tk_need "$h" "the link is named" tk_has "$(tk_last "$h")" "Kept $s1: it is a link" || { echo false; return 0; }
    tk_need "$h" "the old fingerprint is kept while a link stands there" [ -n "$(tk_rec_key "$h" command_hashes "$s1")" ] || { echo false; return 0; }
    rm -f "$d"; echo "the person's own file, written in place of the link" > "$d"; osum="$(tk_sha "$d")"
    tk_install "$h" "$WORK/repo"; rc=$?
    tk_need "$h" "run with the own file, exit code" [ "$rc" -eq 0 ] || { echo false; return 0; }
    tk_need "$h" "the own file is unchanged" [ "$(tk_sha "$d")" = "$osum" ] || { echo false; return 0; }
    tk_need "$h" "the own file is still a regular file" tk_is_file "$d" || { echo false; return 0; }
    tk_need "$h" "the own file is named" tk_has "$(tk_last "$h")" "Kept $s1: you changed it" || { echo false; return 0; }
    echo true
}
check "TG6-17 a link, then the person's own file in its place: the file is unchanged and named" \
    "$(tk_link_then_file_flow)"

if [ "$TK_STANDALONE" = 1 ]; then
    echo "Results: $PASS passed, $FAIL failed"
    [ "$FAIL" -eq 0 ]
fi
