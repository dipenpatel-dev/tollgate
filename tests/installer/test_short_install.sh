#!/usr/bin/env bash
# Installer tests TG4-01 to TG4-10 and TG4-F (fix round 1): the short install and safe reruns. Sourced by run.sh, which
# supplies check(), WORK and TOLLGATE_DIR. Every install runs in a throwaway home (see helpers.sh).
# Author: Dipen Patel (dipenpatel-dev)
# Date:
# Ticket: TG-4
# ChangeLog:
#   Created.
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"
make_repo_copy

echo "── TG4 short install and safe reruns ───────────────────────────"

tg4_inst() { local h="$1"; shift; run_install "$h" --non-interactive --name "Ada Tester" --vault "$h/vault" "$@"; }
# tg4_answers HOME ANSWER... -> writes the stdin file for the next attended run and prints its path.
tg4_answers() { local f="$1/../answers"; shift; printf '%s\n' "$@" > "$f"; echo "$f"; }
yes_if() { if "$@"; then echo true; else echo false; fi; }

# Every file, folder and link under a folder (a home's stub folder left out), with link targets and content hashes.
tree_hash() {
    python3 -I - "$1" <<'PY'
import hashlib, os, sys
root, rows = sys.argv[1], []
for folder, dirs, files in os.walk(root):
    if folder == root and "bin" in dirs:
        dirs.remove("bin")
    for name in dirs + files:
        path = os.path.join(folder, name)
        if name == "security.log":
            continue
        if os.path.islink(path):
            body = "link " + os.readlink(path)
        elif os.path.isdir(path):
            body = "dir"
        else:
            with open(path, "rb") as fh:
                body = hashlib.sha256(fh.read()).hexdigest()
        rows.append("%s %s" % (os.path.relpath(path, root), body))
print(hashlib.sha256("\n".join(sorted(rows)).encode()).hexdigest())
PY
}

seed_signed_in() {
    mkdir -p "$1/.claude/projects/p1" "$1/.claude/sessions"
    echo '{"theme": "dark"}' > "$1/.claude/settings.json"
    echo "keep" > "$1/.claude/projects/p1/marker.txt"
    echo "keep" > "$1/.claude/sessions/marker.txt"
}
seed_own_claude_md() { seed_signed_in "$1"; echo "my own rules" > "$1/.claude/CLAUDE.md"; }
kept_copy() { ls -d "$1"/.claude/CLAUDE.md.pre-tollgate.* 2>/dev/null | head -1; }
prompt_reads() { grep -cE '^\++ builtin read -[a-z]*p' "$1" || true; }
_sha() { python3 -I -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$1"; }

# ── TG4-01 question count, zsh and bash ──────────────────────────────────────
for _sh in /bin/zsh /bin/bash; do
    for _kind in empty signed-in own-claude-md; do
        _n="tg4-01-$(basename "$_sh")-$_kind"; H=$(new_world "$_n"); _max=2
        case "$_kind" in
            empty)         _in=$(tg4_answers "$H" "Ada Tester" "$H/vault") ;;
            signed-in)     seed_signed_in "$H"; _in=$(tg4_answers "$H" "Ada Tester" "$H/vault") ;;
            own-claude-md) seed_own_claude_md "$H"; _max=3; _in=$(tg4_answers "$H" "y" "Ada Tester" "$H/vault") ;;
        esac
        RUN_SHELL="$_sh" INSTALL_TRACE=1 INSTALL_STDIN="$_in" run_install "$H"; rc=$?
        _reads=$(prompt_reads "$H/../last.out")
        check "TG4-01 $(basename "$_sh") $_kind home: exit 0 with $_reads questions (limit $_max)" \
            "$([ $rc -eq 0 ] && [ "$_reads" = "$_max" ] && [ -d "$H/vault/02-tickets" ] && echo true || { grep -v '^+' "$H/../last.out" | tail -8 >&2; echo false; })"
        if [ "$_kind" = signed-in ]; then
            check "TG4-01 $(basename "$_sh") signed-in home: nothing wiped, a verified full backup was made" \
                "$([ -f "$H/.claude/projects/p1/marker.txt" ] && [ -f "$H/.claude/sessions/marker.txt" ] && [ -n "$(ls -d "$(state_home "$H")"/backups/claude/* 2>/dev/null)" ] && echo true || echo false)"
        fi
    done
done

# ── TG4-02 decline, Enter and unattended change nothing ──────────────────────
for _mode in no Enter unattended advanced-clean-no; do
    H=$(new_world "tg4-02-$_mode"); seed_own_claude_md "$H"; _before=$(tree_hash "$H/.claude")
    case "$_mode" in
        no)         INSTALL_STDIN="$(tg4_answers "$H" "n")" run_install "$H"; rc=$? ;;
        Enter)      INSTALL_STDIN="$(tg4_answers "$H" "")" run_install "$H"; rc=$? ;;
        unattended) tg4_inst "$H"; rc=$? ;;
        advanced-clean-no) INSTALL_STDIN="$(tg4_answers "$H" "c" "n")" run_install "$H" --advanced; rc=$? ;;
    esac
    check "TG4-02 own CLAUDE.md, $_mode: exit 1, names the file and the flag, ~/.claude unchanged, no notes folder, no settings merge" \
        "$([ $rc -eq 1 ] && grep -q "$H/.claude/CLAUDE.md" "$H/../last.out" && grep -q -- '--replace-claude-md' "$H/../last.out" && [ "$(tree_hash "$H/.claude")" = "$_before" ] && [ ! -e "$H/vault" ] && [ ! -e "$(state_home "$H")/config/manifest.json" ] && echo true || echo false)"
done
H=$(new_world tg4-02-dry); seed_own_claude_md "$H"; _before=$(tree_hash "$H")
INSTALL_STDIN="$(tg4_answers "$H" "")" run_install "$H" --dry-run; rc=$?
check "TG4-02 attended dry run says it would ask, exit 0, changes nothing" \
    "$([ $rc -eq 0 ] && grep -q 'would ask before replacing' "$H/../last.out" && [ "$(tree_hash "$H")" = "$_before" ] && echo true || echo false)"

# ── TG4-03 a linked and a dangling CLAUDE.md on a home with a manifest ───────
for _kind in linked dangling; do
    H=$(new_world "tg4-03-$_kind"); tg4_inst "$H"
    _target="$H/elsewhere/real.md"; mkdir -p "$H/elsewhere"
    rm "$H/.claude/CLAUDE.md"; ln -s "$_target" "$H/.claude/CLAUDE.md"
    if [ "$_kind" = linked ]; then cp "$(state_home "$H")/config/tollgate-config" "$_target"; cp "$_target" "$H/../target.orig"; fi
    _rec=$(cat "$(state_home "$H")/config/claude-md.sha256"); tg4_inst "$H"; rc=$?
    if [ "$_kind" = linked ]; then _same=$(yes_if cmp -s "$_target" "$H/../target.orig")
    else _same=$([ ! -e "$_target" ] && echo true || echo false); fi
    check "TG4-03 $_kind CLAUDE.md with a record, unattended without the flag: kept as the same link, record unchanged, run continues" \
        "$([ $rc -eq 0 ] && [ -L "$H/.claude/CLAUDE.md" ] && [ "$(readlink "$H/.claude/CLAUDE.md")" = "$_target" ] && [ "$_same" = true ] \
           && [ "$(cat "$(state_home "$H")/config/claude-md.sha256")" = "$_rec" ] && [ -z "$(kept_copy "$H")" ] \
           && grep -q 'Kept your CLAUDE.md' "$H/../last.out" && grep -q -- '--replace-claude-md' "$H/../last.out" && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"
    tg4_inst "$H" --replace-claude-md; rc=$?
    _kept=$(kept_copy "$H")
    if [ "$_kind" = linked ]; then _intact=$(yes_if cmp -s "$_target" "$H/../target.orig")
    else _intact=$([ ! -e "$_target" ] && echo true || echo false); fi
    check "TG4-03 $_kind CLAUDE.md with the flag: exit 0 and the link target is untouched" \
        "$([ $rc -eq 0 ] && [ "$_intact" = true ] && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"
    check "TG4-03 $_kind: the link is kept under the pre-tollgate name, the profile is a regular file, old target printed" \
        "$([ -L "$_kept" ] && [ "$(readlink "$_kept")" = "$_target" ] && [ -f "$H/.claude/CLAUDE.md" ] && [ ! -L "$H/.claude/CLAUDE.md" ] && grep -qF "It was a link to: $_target" "$H/../last.out" && echo true || echo false)"
done
H=$(new_world tg4-03-nodir); mkdir -p "$H/.claude"; ln -s "$H/nowhere.md" "$H/.claude/CLAUDE.md"
tg4_inst "$H"; rc=$?
check "TG4-03 a dangling link as the only entry, no manifest: unattended stops, link kept" \
    "$([ $rc -eq 1 ] && [ -L "$H/.claude/CLAUDE.md" ] && [ ! -e "$H/nowhere.md" ] && echo true || echo false)"

# ── TG4-04 the kept copy, the hash record, edits and --uninstall ─────────────
H=$(new_world tg4-04); seed_own_claude_md "$H"
INSTALL_STDIN="$(tg4_answers "$H" "YES" "Ada Tester" "$H/vault")" run_install "$H"; rc=$?
_kept=$(kept_copy "$H")
check "TG4-04 answer YES: the earlier file is kept and the hash record matches the new one" \
    "$([ $rc -eq 0 ] && [ "$(cat "$_kept")" = "my own rules" ] && [ "$(cat "$(state_home "$H")/config/claude-md.sha256")" = "$(python3 -I -c 'import hashlib,sys;print(hashlib.sha256(open(sys.argv[1],"rb").read()).hexdigest())' "$H/.claude/CLAUDE.md")" ] && echo true || echo false)"
_rcs=0
for _i in 1 2 3 4; do tg4_inst "$H" --replace-claude-md || _rcs=1; done
check "TG4-04 the pre-tollgate copy survives four reruns, and no second one is made" \
    "$([ $_rcs = 0 ] && [ "$(cat "$_kept")" = "my own rules" ] && [ "$(ls -d "$H"/.claude/CLAUDE.md.pre-tollgate.* | wc -l | tr -d ' ')" = 1 ] && echo true || echo false)"
run_install "$H" --uninstall; rc=$?
check "TG4-04 --uninstall keeps the hash record and says so" \
    "$([ $rc -eq 0 ] && [ -f "$(state_home "$H")/config/claude-md.sha256" ] && grep -q 'claude-md.sha256' "$H/../last.out" && echo true || echo false)"
tg4_inst "$H"; rc=$?
check "TG4-04 an unchanged file reinstalls after --uninstall with no question and no flag" "$([ $rc -eq 0 ] && echo true || echo false)"
echo "my edit" >> "$H/.claude/CLAUDE.md"; cp "$H/.claude/CLAUDE.md" "$H/../edited.md"
_rec=$(cat "$(state_home "$H")/config/claude-md.sha256"); tg4_inst "$H"; rc=$?
check "TG4-04 an edited file Tollgate recorded: unattended keeps it and its record unchanged, names the flag, continues" \
    "$([ $rc -eq 0 ] && cmp -s "$H/.claude/CLAUDE.md" "$H/../edited.md" && [ "$(cat "$(state_home "$H")/config/claude-md.sha256")" = "$_rec" ] \
       && grep -q 'Kept your CLAUDE.md' "$H/../last.out" && grep -q -- '--replace-claude-md' "$H/../last.out" && echo true || echo false)"
tg4_inst "$H" --replace-claude-md; rc=$?
_newest=$(ls -d "$H"/.claude/CLAUDE.md.pre-tollgate.* 2>/dev/null | sort | tail -1)
check "TG4-04 an edited recorded file with --replace-claude-md: replaced after a pre-tollgate copy that holds the edit" \
    "$([ $rc -eq 0 ] && [ -n "$_newest" ] && cmp -s "$_newest" "$H/../edited.md" && ! cmp -s "$H/.claude/CLAUDE.md" "$H/../edited.md" \
       && [ "$(cat "$(state_home "$H")/config/claude-md.sha256")" = "$(_sha "$H/.claude/CLAUDE.md")" ] && echo true || echo false)"

# ── TG4-05 custom, blank and missing code folders survive every rerun ────────
# set_code HOME VALUE: the saved answer, as an earlier advanced install leaves it.
set_code() {
    python3 -I - "$(state_home "$1")/config/tollgate-config" "$2" <<'PY'
import sys
path, value = sys.argv[1], sys.argv[2]
lines = [l for l in open(path).read().splitlines() if not l.startswith("CODE_DIR=")]
open(path, "w").write("\n".join(lines + ['CODE_DIR="%s"' % value]) + "\n")
PY
}
# code_is HOME VALUE -> "true" when the saved answer and the settings env both hold VALUE.
code_is() {
    local saved
    saved=$(bash -c 'unset CODE_DIR; source "$1" >/dev/null 2>&1; printf %s "${CODE_DIR-UNSET}"' _ "$(state_home "$1")/config/tollgate-config")
    [ "$saved" = "$2" ] && python3 -I - "$1/.claude/settings.json" "$2" <<'PY' && echo true || { echo "  code folder: saved=$saved want=$2" >&2; echo false; }
import json, sys
raise SystemExit(0 if json.load(open(sys.argv[1]))["env"].get("TOLLGATE_CODE_DIR", "") == sys.argv[2] else 1)
PY
}
# Attended advanced rerun: keep, accept the plan, Enter everywhere, CODE as the code folder answer. The base folder
# is already known on a rerun, so it is not asked.
adv_rerun() {
    local h="$1" code="$2" r1="${3:-}" r2="${4:-}"
    INSTALL_STDIN="$(tg4_answers "$h" "m" "" "" "" "" "" "" "" "" "" "" "$r1" "$r2" "$code" "s" "s" "s" "")" \
        run_install "$h" --advanced --skip-venv --vault "$h/vault"
}
for _kind in custom blank missing; do
    H=$(new_world "tg4-05-$_kind"); tg4_inst "$H"
    case "$_kind" in
        custom)  _val="$H/own-code"; mkdir -p "$_val" ;;
        blank)   _val="" ;;
        missing) _val="$H/gone-code" ;;
    esac
    set_code "$H" "$_val"
    if [ "$_kind" = missing ]; then
        adv_rerun "$H" ""; rc=$?
        check "TG4-05 missing, advanced rerun (Enter): kept, warned, not created" \
            "$([ $rc -eq 0 ] && [ "$(code_is "$H" "$_val")" = true ] && grep -q 'saved directory does not exist' "$H/../last.out" && [ ! -e "$_val" ] && echo true || { tail -12 "$H/../last.out" >&2; echo false; })"
        tg4_inst "$H" --advanced --skip-venv; rc=$?
        check "TG4-05 missing, unattended advanced rerun: kept" "$([ $rc -eq 0 ] && code_is "$H" "$_val" || echo false)"
        tg4_inst "$H"; rc=$?
        check "TG4-05 missing, short rerun: kept" "$([ $rc -eq 0 ] && code_is "$H" "$_val" || echo false)"
    else
        tg4_inst "$H"; rc=$?
        check "TG4-05 $_kind, short rerun: unchanged" "$([ $rc -eq 0 ] && code_is "$H" "$_val" || echo false)"
        adv_rerun "$H" ""; rc=$?
        check "TG4-05 $_kind, advanced rerun (Enter): unchanged" \
            "$([ $rc -eq 0 ] && code_is "$H" "$_val" || { tail -12 "$H/../last.out" >&2; echo false; })"
        tg4_inst "$H" --advanced --skip-venv; rc=$?
        check "TG4-05 $_kind, unattended advanced rerun: unchanged" "$([ $rc -eq 0 ] && code_is "$H" "$_val" || echo false)"
    fi
done
H=$(new_world tg4-05-typed); tg4_inst "$H"; mkdir -p "$H/one" "$H/two"; set_code "$H" "$H/one"
adv_rerun "$H" "$H/not-there"
check "TG4-05 a missing typed folder keeps the saved value with a warning" \
    "$(grep -q 'Keeping the saved value' "$H/../last.out" && code_is "$H" "$H/one" || echo false)"
adv_rerun "$H" "$H/two"; check "TG4-05 an existing typed folder replaces the saved value" "$(code_is "$H" "$H/two")"
adv_rerun "$H" "none"; check "TG4-05 'none' clears the saved value" "$(code_is "$H" "")"
H=$(new_world tg4-05-env); tg4_inst "$H"; sed -i.orig '/^CODE_DIR=/d' "$(state_home "$H")/config/tollgate-config"
check "TG4-05 with no saved line and no env value, a short rerun derives the code folder" \
    "$(tg4_inst "$H" && grep -q '^CODE_DIR=".*/tollgate-code"$' "$(state_home "$H")/config/tollgate-config" && echo true || echo false)"

for _kind in blank custom; do
    H=$(new_world "tg4-05-env-$_kind"); tg4_inst "$H"; sed -i.orig '/^CODE_DIR=/d' "$(state_home "$H")/config/tollgate-config"
    _val=""; [ "$_kind" = blank ] || { _val="$H/env-code"; mkdir -p "$_val"; }
    RUN_CODE_DIR="$_val" tg4_inst "$H"; rc=$?
    check "TG4-05 no saved line, $_kind TOLLGATE_CODE_DIR in the environment counts as the prior value" \
        "$([ $rc -eq 0 ] && code_is "$H" "$_val" || echo false)"
done

# ── TG4-06 a short rerun that reaches the notes question keeps the saved code folder and the base ─────
# A saved notes folder is no longer asked again, so the question is reached by removing that saved line. Closed
# input takes the suggested folder instead of stopping, and the base the first run settled stays the base.
H=$(new_world tg4-06); tg4_inst "$H"
mkdir -p "$H/own-code"
set_code "$H" "$H/own-code"
_base=$(sed -n 's/^SAVED_BASE="\(.*\)"$/\1/p' "$(state_home "$H")/config/tollgate-config" | tail -1)
sed -i.orig '/^TOLLGATE_KNOWLEDGE=/d' "$(state_home "$H")/config/tollgate-config"
INSTALL_TRACE=1 run_install "$H"; rc_ask=$?
_reads=$(prompt_reads "$H/../last.out")
_kept_both=$(grep -qxF "SAVED_BASE=\"$_base\"" "$(state_home "$H")/config/tollgate-config" && grep -qxF "CODE_DIR=\"$H/own-code\"" "$(state_home "$H")/config/tollgate-config" && echo true || echo false)
tg4_inst "$H"; rc=$?
check "TG4-06 notes question with closed input: asked once, suggested folder used, saved code folder and base stay, a rerun keeps them" \
    "$([ $rc_ask -eq 0 ] && [ "$_reads" = 1 ] && [ -d "$_base/tollgate-knowledge/02-tickets" ] && [ "$_kept_both" = true ] && [ $rc -eq 0 ] && grep -qxF "SAVED_BASE=\"$_base\"" "$(state_home "$H")/config/tollgate-config" && code_is "$H" "$H/own-code" || echo false)"

# ── TG4-07 Cursor rules that are off stay off ────────────────────────────────
H=$(new_world tg4-07); tg4_inst "$H"
_on="$H/vault/.cursor/rules"; _off="$H/vault/.cursor/rules-disabled"
mv "$_on/00-policy.mdc" "$_off/00-policy.mdc"
rule_off() { [ ! -e "$_on/00-policy.mdc" ] && [ -f "$_off/00-policy.mdc" ] && [ -f "$_on/01-context.mdc" ]; }
tg4_inst "$H"; check "TG4-07 short rerun: a disabled rule stays disabled" "$(yes_if rule_off)"
adv_rerun "$H" "" "" ""; check "TG4-07 advanced rerun (Enter): a disabled rule stays disabled" "$(yes_if rule_off)"
tg4_inst "$H" --advanced --skip-venv; check "TG4-07 unattended advanced rerun: a disabled rule stays disabled" "$(yes_if rule_off)"
echo "older disabled copy" > "$_off/01-context.mdc"
adv_rerun "$H" "" "" "n"
check "TG4-07 answering N for an active rule moves it to rules-disabled and keeps the differing copy as .bak" \
    "$([ ! -e "$_on/01-context.mdc" ] && [ -f "$_off/01-context.mdc" ] && grep -qx 'older disabled copy' "$_off"/01-context.mdc.bak.* 2>/dev/null && echo true || echo false)"
echo "stale" > "$_off/00-policy.mdc"; cp "$TOLLGATE_DIR/cursor-rules/00-policy.mdc" "$_on/00-policy.mdc"; tg4_inst "$H"
check "TG4-07 short rerun with a rule in both folders: the active one is rendered, the disabled copy is left alone" \
    "$([ -f "$_on/00-policy.mdc" ] && [ "$(cat "$_off/00-policy.mdc")" = stale ] && echo true || echo false)"

# ── TG4-08 short rerun output and the commands the ending prints ─────────────
H=$(new_world tg4-08); tg4_inst "$H"
tg4_inst "$H"; rc=$?
_out="$H/../last.out"
_repo="$(code_home "$H")"
check "TG4-08 short rerun prints the services line and no per-service section or summary" \
    "$([ $rc -eq 0 ] && grep -qF "Services: not changed. Add Jira: $_repo/install.sh --add jira. Other services: $_repo/install.sh --advanced" "$_out" \
       && ! grep -qE '── (Jira and Confluence|Notion|Slack) ──|Jira / Confluence:|Connect Your Services|Service connections saved' "$_out" && echo true || echo false)"
check "TG4-08 no short setup message says a plain rerun adds a service or search" \
    "$(! grep -iqE 're-?run(ning)? (\./)?install\.sh to (add|connect)|by re-running install\.sh|add .*re-?run' "$_out" && echo true || echo false)"
check "TG4-08 the ending says /tg-start, new terminal, claude, VS Code optional, and never /start" \
    "$(grep -q 'type:  /tg-start' "$_out" && grep -q 'Open a new terminal' "$_out" && grep -q 'Run:  claude' "$_out" && grep -q 'VS Code is optional' "$_out" && ! grep -qE '(^|[[:space:]])/start([[:space:]]|$)' "$_out" && ! grep -qE '^[[:space:]]*code ' "$_out" && echo true || echo false)"
cp "$_out" "$WORK/tg4-08.ending"
run_install "$H" --help; cp "$_out" "$WORK/tg4-08.help"
_bad=""
for _flag in $(grep -oE 'install\.sh --[a-z-]+' "$WORK/tg4-08.ending" | awk '{print $2}' | sort -u); do
    grep -q -- "$_flag" "$WORK/tg4-08.help" || _bad="$_bad $_flag"
done
[ -f "$H/.claude/commands/tg-start.md" ] || _bad="$_bad /tg-start"
[ -f "$H/.zshrc" ] && grep -qF "source $H/.zshrc" "$WORK/tg4-08.ending" || _bad="$_bad source-profile"
[ -x "$_repo/install.sh" ] || _bad="$_bad install.sh"
check "TG4-08 every command the ending prints exists${_bad:+ (missing:$_bad)}" \
    "$([ -z "$_bad" ] && echo true || echo false)"

# ── TG4-09 short setup adds no service, builds no search, schedules nothing ──
check "TG4-09 short setup added no service (only claude mcp get calls), built no search environment and no job" \
    "$(! grep '^mcp' "$H/bin/claude.log" | grep -qv '^mcp get ' && [ ! -e "$(state_home "$H")/venv" ] && [ ! -e "$H/Library/LaunchAgents" ] && echo true || echo false)"
check "TG4-09 short setup checks the three saved connectors with claude mcp get, and only that" \
    "$([ "$(grep '^mcp' "$H/bin/claude.log" | sort -u | tr '\n' '|')" = 'mcp get atlassian|mcp get notion|mcp get slack|' ] && echo true || echo false)"
H=$(new_world tg4-09b)
INSTALL_STDIN="$(tg4_answers "$H" "$H/vault")" run_install "$H" --name "Ada Tester"; rc=$?
check "TG4-09 attended short setup with --name asks only the notes folder, uses the defaults, runs git init" \
    "$([ $rc -eq 0 ] && grep -qx 'SAVED_TITLE="Engineer"' "$(state_home "$H")/config/tollgate-config" && grep -qx 'SAVED_COMPANY="Not set"' "$(state_home "$H")/config/tollgate-config" && grep -qx 'SAVED_DOMAIN="Health AI"' "$(state_home "$H")/config/tollgate-config" && grep -qx 'TOLLGATE_INITIALS="AT"' "$(state_home "$H")/config/tollgate-config" && grep -qx 'TOLLGATE_TICKET_PREFIX="T"' "$(state_home "$H")/config/tollgate-config" && [ -e "$H/vault/.git" ] && ! grep -q '\[YOUR ' "$H/.claude/CLAUDE.md" && echo true || echo false)"

# A Mac account's full name (id -F) is the default name when git has none, so the short setup asks the notes folder only.
if [ "$(uname -s)" = Darwin ]; then
    H=$(new_world tg4-09c)
    printf '#!/bin/sh\n[ "$1" = "-F" ] && { echo "Grace Hopper"; exit 0; }\nexec /usr/bin/id "$@"\n' > "$H/bin/id"
    INSTALL_TRACE=1 INSTALL_STDIN="$(tg4_answers "$H" "$H/vault")" run_install "$H"; rc=$?
    check "TG4-09 attended short setup with a system full name asks one question (the notes folder) and saves that name" \
        "$([ $rc -eq 0 ] && [ "$(prompt_reads "$H/../last.out")" = 1 ] && grep -qx 'SAVED_NAME="Grace Hopper"' "$(state_home "$H")/config/tollgate-config" && echo true || echo false)"
fi

# ── TG4-10 every choice in the checklist is reachable through --advanced ─────
# A fake key, built at run time. The stub keychain stores nothing.
H=$(new_world tg4-10); _k="not-a-real-""value-0000"
_in=$(tg4_answers "$H" "" "Ada Tester" "" "" "" "" "" "$H/vault" "local" "y" "y" "" "" "" "" "" \
    "k" "https://example.invalid" "ada@example.invalid" "$_k" "k" "$_k" "k" "$_k" "T000" "")
INSTALL_TRACE=1 INSTALL_STDIN="$_in" run_install "$H" --advanced --skip-venv; rc=$?
grep -E '^\++ builtin read -[a-z]*p' "$H/../last.out" > "$WORK/tg4-10.prompts"
INSTALL_TRACE=1 INSTALL_STDIN="$(tg4_answers "$H" "m" "")" run_install "$H" --advanced --skip-venv
grep -E '^\++ builtin read -[a-z]*p' "$H/../last.out" >> "$WORK/tg4-10.prompts"
_texts=("Your full name" "Your job title" "Your company" "Your industry" "Your initials" "Ticket prefix" "Base folder path"
    "Notes folder (your vault)" "How should your vault be saved" "Run git init" "Track scripts with git"
    "GitHub repo URL for scripts" "Repo URL (or Enter to finish)" "[Y/n]" "Code reference directory" "Choice [b/k/s]"
    "Choice [k/s]" "Your Atlassian URL" "Your Atlassian login email" "API key (from" "Notion integration key"
    "Slack Bot Token" "Slack Team ID" "Choice [m/c]" "Proceed with this migration plan")
[ "$(uname -s)" != Darwin ] || _texts+=("Schedule it now")
_absent=""
for _text in "${_texts[@]}"; do grep -qF -- "$_text" "$WORK/tg4-10.prompts" || _absent="$_absent [$_text]"; done
check "TG4-10 --advanced asks every choice in the checklist${_absent:+ (not asked:$_absent)}" \
    "$([ $rc -eq 0 ] && [ -z "$_absent" ] && echo true || echo false)"
H=$(new_world tg4-10c); tg4_inst "$H"; echo "old" > "$H/.claude/marker.txt"
INSTALL_STDIN="$(tg4_answers "$H" "c" "" "" "" "" "" "" "" "" "" "" "" "" "" "s" "s" "s" "")" \
    run_install "$H" --advanced --skip-venv --vault "$H/vault"; rc=$?
check "TG4-10 --advanced with Clean wipes only after a verified backup that holds the old files" \
    "$([ $rc -eq 0 ] && [ ! -e "$H/.claude/marker.txt" ] && [ -f "$(ls -d "$(state_home "$H")"/backups/claude/* | tail -1)/marker.txt" ] && echo true || { tail -12 "$H/../last.out" >&2; echo false; })"

# ── TG4-F fix round 1 ────────────────────────────────────────────────────────
# F1: an edited profile that Tollgate recorded is kept on every rerun kind, contents and record unchanged.
H=$(new_world tg4-f1); tg4_inst "$H"; echo "my edit" >> "$H/.claude/CLAUDE.md"
cp "$H/.claude/CLAUDE.md" "$H/../edited.md"; _rec=$(cat "$(state_home "$H")/config/claude-md.sha256")
cat > "$H/bin/stubpy" <<'STUB'
#!/bin/sh
# Stand-in base python: only `-m venv DIR` is handled; pip and python3 in it only log.
if [ "$1" = "-m" ] && [ "$2" = "venv" ]; then
  mkdir -p "$3/bin"
  printf '#!/bin/sh\necho "pip $*" >> "%s/calls.log"\n' "$3" > "$3/bin/pip"
  printf '#!/bin/sh\necho "py $*" >> "%s/calls.log"\n' "$3" > "$3/bin/python3"
  chmod +x "$3/bin/pip" "$3/bin/python3"
  exit 0
fi
exec python3 "$@"
STUB
chmod +x "$H/bin/stubpy"
for _kind in short unattended with-venv dry-run; do
    case "$_kind" in
        short)      INSTALL_STDIN="$(tg4_answers "$H" "Ada Tester" "" "")" run_install "$H" --vault "$H/vault"; rc=$? ;;
        unattended) tg4_inst "$H"; rc=$? ;;
        with-venv)  TOLLGATE_BASE_PYTHON="$H/bin/stubpy" tg4_inst "$H" --with-venv; rc=$? ;;
        dry-run)    tg4_inst "$H" --dry-run; rc=$? ;;
    esac
    check "TG4-F1 edited recorded profile, $_kind rerun: exit 0, kept unchanged with its record, says so and names the flag" \
        "$([ $rc -eq 0 ] && cmp -s "$H/.claude/CLAUDE.md" "$H/../edited.md" && [ "$(cat "$(state_home "$H")/config/claude-md.sha256")" = "$_rec" ] \
           && [ -z "$(kept_copy "$H")" ] && grep -q 'Kept your CLAUDE.md' "$H/../last.out" && grep -q -- '--replace-claude-md' "$H/../last.out" \
           && echo true || { grep -v '^+' "$H/../last.out" | tail -8 >&2; echo false; })"
done

# S2: a broken link inside ~/.claude does not fail the required full copy.
H=$(new_world tg4-f-s2a); seed_signed_in "$H"; ln -s "$H/nowhere.md" "$H/.claude/broken-link"
tg4_inst "$H"; rc=$?; _bk=$(ls -d "$(state_home "$H")"/backups/claude/* 2>/dev/null | tail -1)
check "TG4-F S2 a broken link in ~/.claude: full copy made with the link kept as a link, run continues" \
    "$([ $rc -eq 0 ] && [ -n "$_bk" ] && [ -L "$_bk/broken-link" ] && [ -f "$_bk/projects/p1/marker.txt" ] && grep -q 'Backed up existing setup' "$H/../last.out" && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"
# A copy that fails (an unreadable folder): exit 1, only this run's partial copy is removed, nothing else changes.
H=$(new_world tg4-f-s2b); seed_signed_in "$H"; _old="$(state_home "$H")/backups/claude/19990101000000"; mkdir -p "$H/.claude/locked" "$_old"
echo "x" > "$H/.claude/locked/f.txt"; echo "older" > "$_old/marker.txt"; chmod 000 "$H/.claude/locked"
_before=$(tree_hash "$H/.claude"); tg4_inst "$H"; rc=$?; _after=$(tree_hash "$H/.claude"); chmod 755 "$H/.claude/locked"
check "TG4-F S2 a failed full copy: exit 1, partial copy removed, older copy and ~/.claude unchanged, never says backed up" \
    "$([ $rc -eq 1 ] && [ "$_after" = "$_before" ] && [ "$(ls -d "$(state_home "$H")"/backups/claude/* | wc -l | tr -d ' ')" = 1 ] \
       && [ "$(cat "$_old/marker.txt")" = older ] && grep -q 'Could not make a full copy' "$H/../last.out" \
       && ! grep -qi 'backed up' "$H/../last.out" && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"

# S3: clean mode with approval keeps CLAUDE.md.pre-tollgate.<time>, for a file and for a link.
for _kind in file link; do
    H=$(new_world "tg4-f-s3-$_kind"); tg4_inst "$H"; _target="$H/elsewhere/real.md"
    if [ "$_kind" = file ]; then echo "my clean rules" > "$H/.claude/CLAUDE.md"
    else mkdir -p "$H/elsewhere"; echo "my linked rules" > "$_target"; rm "$H/.claude/CLAUDE.md"; ln -s "$_target" "$H/.claude/CLAUDE.md"; fi
    INSTALL_STDIN="$(tg4_answers "$H" "c" "y" "" "" "" "" "" "" "" "" "" "" "" "" "" "s" "s" "s" "")" \
        run_install "$H" --advanced --skip-venv --vault "$H/vault"; rc=$?
    _kept=$(kept_copy "$H")
    if [ "$_kind" = file ]; then _ok=$([ -f "$_kept" ] && [ ! -L "$_kept" ] && [ "$(cat "$_kept")" = "my clean rules" ] && echo true || echo false)
    else _ok=$([ -L "$_kept" ] && [ "$(readlink "$_kept")" = "$_target" ] && [ "$(cat "$_target")" = "my linked rules" ] && grep -qF "It was a link to: $_target" "$H/../last.out" && echo true || echo false); fi
    check "TG4-F S3 clean mode, approved $_kind: a pre-tollgate copy is left, the new profile is a regular file" \
        "$([ $rc -eq 0 ] && [ "$_ok" = true ] && [ -f "$H/.claude/CLAUDE.md" ] && [ ! -L "$H/.claude/CLAUDE.md" ] && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"
done

# S4: when moving the old file aside fails, the write returns non-zero and the file is not overwritten.
H=$(new_world tg4-f-s4); mkdir -p "$H/p"; echo "old" > "$H/p/dest.md"; echo "new" > "$H/p/tmp.md"
P="$H/p" HOME="$H" BACKUP_ROOT="$H/state/backups" INSTALL="$WORK/repo/install.sh" KEEP_BACKUPS=3 bash -c '
    eval "$(awk "/^(_bak_prefix|backup|prune_bak|install_rendered)\\(\\) \\{/{p=1} p{print} p&&/^}/{p=0}" "$INSTALL")"
    note() { :; }
    mv() { [ "$1" = "$P/dest.md" ] && return 1; command mv "$@"; }
    install_rendered "$P/tmp.md" "$P/dest.md"
' >/dev/null 2>&1; rc=$?
check "TG4-F S4 a failed move aside: non-zero, destination not overwritten" \
    "$([ $rc -ne 0 ] && [ "$(cat "$H/p/dest.md")" = old ] && echo true || echo false)"

# S1: a custom vault is kept by an attended short rerun, which no longer asks the notes question, and by an unattended rerun.
H=$(new_world tg4-f-s1); run_install "$H" --non-interactive --name "Ada Tester" --vault "$H/custom-vault"
INSTALL_TRACE=1 INSTALL_STDIN="$(tg4_answers "$H" "Ada Tester")" run_install "$H"; rc_ask=$?
_reads=$(prompt_reads "$H/../last.out")
run_install "$H" --non-interactive --name "Ada Tester"; rc=$?
check "TG4-F S1 custom vault: kept by an attended short rerun (no question asked) and an unattended rerun, no default vault made" \
    "$([ $rc_ask -eq 0 ] && [ "$_reads" = 0 ] && [ $rc -eq 0 ] && grep -qF "TOLLGATE_KNOWLEDGE=\"$H/custom-vault\"" "$(state_home "$H")/config/tollgate-config" \
       && [ -z "$(find "$H" -maxdepth 4 -type d -name '*-knowledge' 2>/dev/null)" ] && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"

# F2: the stop message repeats the original arguments and adds --replace-claude-md.
H=$(new_world tg4-f2); seed_own_claude_md "$H"
run_install "$H" --non-interactive --name "Ada Tester" --vault "$H/vault" --skip-venv; rc=$?
check "TG4-F F2 stop message repeats the original arguments plus --replace-claude-md" \
    "$([ $rc -eq 1 ] && grep -qF "install.sh --non-interactive --name Ada\\ Tester --vault $H/vault --skip-venv --replace-claude-md" "$H/../last.out" && echo true || { tail -4 "$H/../last.out" >&2; echo false; })"

# F5: a short dry run lists only steps the short setup takes.
H=$(new_world tg4-f5); tg4_inst "$H" --dry-run; rc=$?
check "TG4-F F5 short dry run lists no repo clone, service, keychain, search or schedule step" \
    "$([ $rc -eq 0 ] && grep -q '\[dry-run\] would write' "$H/../last.out" \
       && ! grep -qE 'clone or update repos|service credentials|register MCP servers|optionally build|build the Python venv|nightly job' "$H/../last.out" && echo true || echo false)"
