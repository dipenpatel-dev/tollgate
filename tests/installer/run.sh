#!/usr/bin/env bash
# Tollgate installer safety tests
# Usage: bash tests/installer/run.sh
# Every case runs in a temp HOME. The real ~/.claude and keychain are never used.

set -uo pipefail

# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"
clean_inherited_env

TOLLGATE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
INSTALL="$TOLLGATE_DIR/install.sh"
WORK="$(mktemp -d)"
trap 'chmod -R u+rwx "$WORK" 2>/dev/null; rm -rf "$WORK"' EXIT

# Anything that does not set its own HOME gets a throwaway one, never the real one.
mkdir -p "$WORK/suite-home"
export HOME="$WORK/suite-home" PYTHONDONTWRITEBYTECODE=1
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1

PASS=0
FAIL=0

check() {
    local desc="$1" cond="$2"
    if [ "$cond" = "true" ]; then
        echo "PASS : $desc"; PASS=$((PASS + 1))
    else
        echo "FAIL : $desc"; FAIL=$((FAIL + 1))
    fi
}

new_home() {
    local h="$WORK/$1"
    mkdir -p "$h/.claude/commands" "$h/bin"
    echo "rule one" > "$h/.claude/CLAUDE.md"
    echo "skill" > "$h/.claude/commands/x-ticket.md"
    make_stubs "$h"
    echo "$h"
}

# Load only the two backup functions from install.sh (the rest is interactive).
load_functions() {
    eval "$(awk '/^_count_all_files\(\)/{print} /^(backup_claude_dir|clean_claude_dir)\(\) \{/{p=1} p{print} p&&/^}/{p=0}' "$INSTALL")"
}

echo "── installer safety ────────────────────────────────────────────"

# 1. Failing backup in clean mode: nothing deleted, non-zero exit
H=$(new_home t1)
out=$( HOME="$H" CLAUDE_DIR="$H/.claude" BACKUP_ROOT="$H/state/backups" DRY_RUN=0 INSTALL="$INSTALL" bash -c '
    eval "$(awk "/^_count_all_files\\(\\)/{print} /^(backup_claude_dir|clean_claude_dir)\\(\\) \\{/{p=1} p{print} p&&/^}/{p=0}" "$INSTALL")"
    cp() { return 1; }
    note() { echo "$@"; }
    backup_claude_dir && echo BACKUP_OK
    clean_claude_dir
' 2>&1 ); rc=$?
check "t1 failed backup: clean returns non-zero" "$([ $rc -ne 0 ] && echo true || echo false)"
check "t1 failed backup: fake ~/.claude untouched" "$([ -f "$H/.claude/CLAUDE.md" ] && [ -f "$H/.claude/commands/x-ticket.md" ] && echo true || echo false)"

# 2. Successful backup then clean proceeds
H=$(new_home t2)
HOME="$H" CLAUDE_DIR="$H/.claude" BACKUP_ROOT="$H/state/backups" DRY_RUN=0 INSTALL="$INSTALL" bash -c '
    eval "$(awk "/^_count_all_files\\(\\)/{print} /^(backup_claude_dir|clean_claude_dir)\\(\\) \\{/{p=1} p{print} p&&/^}/{p=0}" "$INSTALL")"
    backup_claude_dir && clean_claude_dir
' >/dev/null 2>&1; rc=$?
bk=$(ls -d "$H"/state/backups/claude/* 2>/dev/null | head -1)
check "t2 backup then clean: exit 0" "$([ $rc -eq 0 ] && echo true || echo false)"
check "t2 backup holds the original files" "$([ -n "$bk" ] && [ -f "$bk/CLAUDE.md" ] && [ -f "$bk/commands/x-ticket.md" ] && echo true || echo false)"
check "t2 ~/.claude was emptied" "$([ -d "$H/.claude" ] && [ -z "$(ls -A "$H/.claude")" ] && echo true || echo false)"

# 2b. Whole script: clean choice with unwritable source aborts, not deletes
# (covered by t1 at function level; this checks the script wiring)
check "t2b install.sh aborts when clean has no backup" \
    "$(grep -q 'Clean mode needs a backup' "$INSTALL" && echo true || echo false)"

# 3. Dry run changes nothing (whole script, --advanced, answer: clean)
H=$(new_home t3)
before=$(find "$H" -type f -not -path "$H/bin/*" | sort | xargs cksum | cksum)
printf '\nc\n' | HOME="$H" PYTHONDONTWRITEBYTECODE=1 PATH="$H/bin:$PATH" bash "$INSTALL" --advanced --dry-run >"$WORK/t3.out" 2>&1; rc=$?
after=$(find "$H" -type f -not -path "$H/bin/*" | sort | xargs cksum | cksum)
check "t3 dry-run: exit 0" "$([ $rc -eq 0 ] && echo true || echo false)"
check "t3 dry-run: no file added, removed or changed" "$([ "$before" = "$after" ] && echo true || echo false)"
check "t3 dry-run: no backup folder created" "$([ ! -e "$H/Developer" ] && [ -z "$(ls -d "$H"/.claude.backup.* 2>/dev/null)" ] && echo true || echo false)"
check "t3 dry-run: keychain stub never called" "$([ ! -e "$H/security.log" ] && echo true || echo false)"
check "t3 dry-run: prints planned actions" "$(grep -q '\[dry-run\] would delete' "$WORK/t3.out" && grep -q '\[dry-run\] would copy' "$WORK/t3.out" && echo true || echo false)"

# 4. Secret never on the command line
check "t4 install.sh has no 'security ... -w \"\$value\"'" \
    "$(grep -E 'security add-generic-password' "$INSTALL" | grep -qE '\-w +"?\$' && echo false || echo true)"
check "t4 security is called with -w as the last option" \
    "$(grep -qE 'security add-generic-password .* -w$' "$INSTALL" && echo true || echo false)"
H=$(new_home t4)
HOME="$H" PATH="$H/bin:$PATH" USER=tester DRY_RUN=0 KC_PREFIX=kc OS=Darwin INSTALL="$INSTALL" bash -c '
    eval "$(awk "/^cred_store\\(\\)/{p=1} p{print} p&&/^}/{p=0}" "$INSTALL")"
    note() { :; }; ok() { :; }
    cred_store svc SECRET_VALUE_123
' </dev/null >/dev/null 2>&1
check "t4 stubbed security never received the secret as an argument" \
    "$(grep -q SECRET_VALUE_123 "$H/security.log" 2>/dev/null && echo false || echo true)"

# INS-00 to INS-11: answers, flags, files, repeat install, config, settings backup, layout, Python minimum, path safety
# shellcheck source=/dev/null
source "$TOLLGATE_DIR/tests/installer/test_ins.sh"

# LIF: update path, manifest, backups, uninstall, version check, venv, cron
# shellcheck source=/dev/null
source "$TOLLGATE_DIR/tests/installer/test_lifecycle.sh"

# TG4: short install, whose CLAUDE.md, saved folders and Cursor rules on reruns
# shellcheck source=/dev/null
source "$TOLLGATE_DIR/tests/installer/test_short_install.sh"
# shellcheck source=/dev/null
source "$TOLLGATE_DIR/tests/installer/test_add_jira.sh"

# VGT: vault git setting (flag, env, default, saved value, git init)
# shellcheck source=/dev/null
source "$TOLLGATE_DIR/tests/installer/test_vault_git.sh"

# CH: fixed code home, kept previous copy, --rollback
# shellcheck source=/dev/null
source "$TOLLGATE_DIR/tests/installer/test_code_home.sh"

# MS: state of an earlier install copied into the state folder, links, settings, job, connectors
# shellcheck source=/dev/null
source "$TOLLGATE_DIR/tests/installer/test_migrate_state.sh"

# TG6: keep skills the person changed or linked; --replace-commands; fingerprints in the manifest
# shellcheck source=/dev/null
source "$TOLLGATE_DIR/tests/installer/test_command_keep.sh"

# Docs agree with install.sh and commands/
echo ""
echo "── docs agree with the installer ───────────────────────────────"
if bash "$TOLLGATE_DIR/tests/installer/test_docs.sh" >"$WORK/docs.out" 2>&1; then
    check "DOC docs checks (test_docs.sh)" "true"
else
    cat "$WORK/docs.out"; check "DOC docs checks (test_docs.sh)" "false"
fi

# Settings merge unit tests (standard library unittest)
echo ""
echo "── settings merge (unit) ───────────────────────────────────────"
if python3 -I -m unittest discover -s "$TOLLGATE_DIR/tests/installer" -p 'test_*.py' >/dev/null 2>"$WORK/unit.err"; then
    check "MRG settings merge unit tests" "true"
else
    cat "$WORK/unit.err"; check "MRG settings merge unit tests" "false"
fi

# Across every run above: node, npm, npx and code are failing stubs and none was called.
check "TG4 no installer run called node, npm, npx or code" \
    "$([ -z "$(find "$WORK" -name forbidden.log 2>/dev/null)" ] && echo true || echo false)"

echo ""
echo "───────────────────────────────────────────────────────────────"
echo "Results: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ] && exit 0 || exit 1
