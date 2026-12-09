#!/usr/bin/env bash
# Installer tests TG6-01 to TG6-06 (TG-6, block B-01): a rerun keeps a skill the person changed or linked,
# --replace-commands replaces it after a backup, and the manifest records a fingerprint per skill written.
# Sourced by run.sh, which supplies check(), WORK and TOLLGATE_DIR. Run on its own, it sets those up itself.
# Every install runs in a throwaway home (see helpers.sh). Shipped text is changed only in a private repo copy.
# Author: Dipen Patel (dipenpatel-dev)
# Date:
# Ticket: TG-6
# ChangeLog:
#   TG-6: created.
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

if [ "$TK_STANDALONE" = 1 ]; then
    echo "Results: $PASS passed, $FAIL failed"
    [ "$FAIL" -eq 0 ]
fi
