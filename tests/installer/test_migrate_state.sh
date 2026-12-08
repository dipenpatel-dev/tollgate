#!/usr/bin/env bash
# Installer tests MS-01 to MS-07 (TG-5, block B-03): the state of an earlier install is copied into the state folder
# and the installer wires the new layout. Sourced by run.sh, which supplies check(), WORK and TOLLGATE_DIR. Run on its
# own, it sets those up itself. Every install runs in a throwaway home (see helpers.sh).
# Author: Dipen Patel (dipenpatel-dev)
# Date:
# Ticket: TG-5
# ChangeLog:
#   TG-5: created.
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"

MS_STANDALONE=0
if ! declare -F check >/dev/null 2>&1; then
    MS_STANDALONE=1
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

echo "── MS state home and rewiring ──────────────────────────────────"

MS_MINILM="models--sentence-transformers--all-MiniLM-L6-v2"
MS_RERANK="models--cross-encoder--ms-marco-MiniLM-L-6-v2"

ms_slug() { printf '%s' "$1" | sed 's|[^A-Za-z0-9]|-|g'; }
ms_sha() { shasum "$1" | cut -d' ' -f1; }

# ms_put_repo HOME NAME -> prints a private copy of the repo at HOME/Downloads/NAME (no .git).
ms_put_repo() {
    local dest="$1/Downloads/$2"
    mkdir -p "$dest"
    tar -C "$TOLLGATE_DIR" --exclude=.git --exclude=__pycache__ -cf - . | tar -C "$dest" -xf -
    printf '%s' "$dest"
}

# ms_seed HOME CODE -> an old layout: the old code folder CODE with 3 memory files, a memory folder under the
# vault's project name (2 files and its own MEMORY.md), the old manifest (listing nightly-index and a command),
# the old config, old state, index and two model folders, and old settings, shell profile and job file that
# name the old places. Prints nothing; the list of seeded state files goes to HOME/../seeded.txt.
ms_seed() {
    local h="$1" code="$2" vault="$1/vault" vslug
    vslug="$(ms_slug "$vault")"
    mkdir -p "$code/memory" "$h/.claude/tollgate" "$h/.claude/commands" "$h/.claude/projects/$vslug/memory" \
        "$h/.tollgate/state/slack" "$h/.tollgate/index" "$h/.cache/huggingface/hub/$MS_MINILM/snapshots" \
        "$h/.cache/huggingface/hub/$MS_RERANK/snapshots" "$h/Library/LaunchAgents" "$vault"
    printf '%s\n' "- [Code note one](c1.md): from the old code folder" > "$code/memory/MEMORY.md"
    echo "code note one" > "$code/memory/c1.md"
    echo "code note two" > "$code/memory/c2.md"
    printf '%s\n' "- [Vault note one](v1.md): from the vault pool" > "$h/.claude/projects/$vslug/memory/MEMORY.md"
    echo "vault note one" > "$h/.claude/projects/$vslug/memory/v1.md"
    echo "vault note two" > "$h/.claude/projects/$vslug/memory/v2.md"
    cat > "$h/.claude/tollgate/manifest.json" <<'JSON'
{
  "commands": ["tg-start.md"],
  "cron": ["nightly-index"],
  "env": ["TOLLGATE_HOME"],
  "version": "0.0.1"
}
JSON
    printf 'references: %s/lib\nindex: %s/.tollgate/index\n' "$h" "$h" > "$h/.claude/tollgate/paths.yaml"
    : > "$h/.claude/tollgate/connectors.yaml"
    cat > "$h/.claude/tollgate-config" <<CONFIG
SAVED_NAME="Ada Tester"
TOLLGATE_KNOWLEDGE="$vault"
TOLLGATE_HOME="$code"
TOLLGATE_PATHS="$h/.claude/tollgate/paths.yaml"
TOLLGATE_CONNECTORS="$h/.claude/tollgate/connectors.yaml"
CONFIG
    echo '{"cursor": 1}' > "$h/.tollgate/state/slack/cursor.json"
    echo "index data" > "$h/.tollgate/index/x"
    echo "weights one" > "$h/.cache/huggingface/hub/$MS_MINILM/snapshots/f1"
    echo "weights two" > "$h/.cache/huggingface/hub/$MS_RERANK/snapshots/f2"
    cat > "$h/.claude/settings.json" <<JSON
{
  "env": {"MY_OWN_VAR": "keep-me", "TOLLGATE_HOME": "$code", "TOLLGATE_PATHS": "$h/.claude/tollgate/paths.yaml"},
  "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "\"$code/hooks/pre-submit-vault-inject.sh\""}]}]}
}
JSON
    printf '%s\n' "old command text from $code" > "$h/.claude/commands/tg-start.md"
    printf '\n# Tollgate (managed block)\nexport TOLLGATE_HOME="%s"\nexport TOLLGATE_INDEX="%s/.tollgate/index"\n[ -f "%s/.claude/credentials.sh" ] && source "%s/.claude/credentials.sh"\n' \
        "$code" "$h" "$h" "$h" > "$h/.zshrc"
    printf '<plist><string>%s/scripts/cron/nightly_index.sh</string><string>%s/.tollgate/logs</string></plist>\n' \
        "$code" "$h" > "$h/Library/LaunchAgents/tg-job-nightly-index.plist"
    {
        echo "$code/memory/MEMORY.md"; echo "$code/memory/c1.md"; echo "$code/memory/c2.md"
        echo "$h/.claude/tollgate/manifest.json"; echo "$h/.claude/tollgate/paths.yaml"
        echo "$h/.claude/tollgate-config"
        echo "$h/.tollgate/state/slack/cursor.json"; echo "$h/.tollgate/index/x"
        echo "$h/.cache/huggingface/hub/$MS_MINILM/snapshots/f1"; echo "$h/.cache/huggingface/hub/$MS_RERANK/snapshots/f2"
    } > "$h/../seeded.txt"
}

# ms_connector_stub HOME: a claude stub that reports an old-loader registration for atlassian only.
ms_connector_stub() {
    local h="$1"
    cat > "$h/bin/claude" <<STUB
#!/bin/sh
echo "\$@" >> "$h/bin/claude.log"
[ "\$1" = "--version" ] && echo "99.0.0 (Claude Code)"
if [ "\$1" = "mcp" ] && [ "\$2" = "get" ] && [ "\$3" = "atlassian" ]; then
    echo "Command: /bin/bash -c source \\"$h/.claude/credentials.sh\\" 2>/dev/null; exec npx -y mcp-remote"
fi
exit 0
STUB
    chmod +x "$h/bin/claude"
}

# ── MS-01 to MS-04 and MS-07: the first run over a seeded old layout ─────────
H=$(new_world ms-01); BASE="$H/Developer/$FAKE_USER"; DOT="$BASE/tollgate-dotfiles"; ST="$BASE/tollgate-state"
C=$(ms_put_repo "$H" tollgate-main)
ms_seed "$H" "$C"
ms_connector_stub "$H"
VSLUG="$(ms_slug "$H/vault")"
_before=$(while IFS= read -r f; do printf '%s %s\n' "$f" "$(ms_sha "$f")"; done < "$H/../seeded.txt")
INSTALL_REPO="$C" run_install "$H" --non-interactive --name "Ada Tester" --vault "$H/vault" --skip-venv; rc=$?
_after=$(while IFS= read -r f; do printf '%s %s\n' "$f" "$(ms_sha "$f")"; done < "$H/../seeded.txt")

_missing=""
for _rel in memory/MEMORY.md memory/c1.md memory/c2.md memory/v1.md memory/v2.md config/manifest.json config/paths.yaml \
    config/tollgate-config slack/cursor.json index/x "cache/models/$MS_MINILM/snapshots/f1" "cache/models/$MS_RERANK/snapshots/f2"; do
    [ -f "$ST/$_rel" ] || _missing="$_missing $_rel"
done
_vault_bak=$(ls -d "$ST"/backups/files/.claude__projects__"$VSLUG"__memory.bak.* 2>/dev/null | head -1)
_whole=false
if [ -n "$_vault_bak" ] && [ -f "$_vault_bak/v1.md" ] && [ -f "$_vault_bak/v2.md" ] && [ -f "$_vault_bak/MEMORY.md" ] \
   && [ "$(ms_sha "$_vault_bak/v1.md")" = "$(printf 'vault note one\n' | shasum | cut -d' ' -f1)" ]; then _whole=true; fi
check "MS-01 each seeded file has a copy under the state folder, old paths unchanged by checksum, vault-slug memory folder kept whole under backups/files" \
    "$([ $rc -eq 0 ] && [ -z "$_missing" ] && [ "$_before" = "$_after" ] && [ -f "$ST/config/layout-version" ] && [ "$_whole" = true ] \
       && echo true || { echo "  rc=$rc missing:[$_missing] unchanged:$([ "$_before" = "$_after" ] && echo yes || echo no) whole:$_whole" >&2; tail -8 "$H/../last.out" >&2; echo false; })"

_link_code="$H/.claude/projects/$(ms_slug "$DOT")/memory"; _link_vault="$H/.claude/projects/$VSLUG/memory"
_index_ok=true
for _line in "- [Code note one](c1.md): from the old code folder" "- [Vault note one](v1.md): from the vault pool"; do
    grep -qxF -- "$_line" "$ST/memory/MEMORY.md" || _index_ok=false
done
check "MS-02 both memory links point at the state memory folder and its MEMORY.md holds the lines of both indexes" \
    "$([ "$(readlink "$_link_code")" = "$ST/memory" ] && [ "$(readlink "$_link_vault")" = "$ST/memory" ] && [ "$_index_ok" = true ] \
       && echo true || { echo "  links: $(readlink "$_link_code") | $(readlink "$_link_vault")" >&2; echo false; })"

# The job file is a launchd plist only on macOS; on Linux the installer schedules the job another way.
_job_dir=""; [ "$(uname -s)" != Darwin ] || _job_dir="$H/Library/LaunchAgents"
_hits=$( { grep -rlF "$C" "$H/.claude/settings.json" "$H/.claude/commands" "$H/.zshrc" ${_job_dir:+"$_job_dir"} 2>/dev/null
           grep -rlF '/.tollgate' "$H/.claude/settings.json" "$H/.claude/commands" "$H/.zshrc" ${_job_dir:+"$_job_dir"} 2>/dev/null; } || true )
check "MS-03 no old code path and no /.tollgate left in settings.json, commands/, the shell profile or the job file" \
    "$([ -z "$_hits" ] && echo true || { echo "  still named in: $_hits" >&2; echo false; })"

_state_env=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get("env", {}).get("TOLLGATE_STATE_DIR", ""))' "$H/.claude/settings.json")
_own_env=$(python3 -I -c 'import json,sys; print(json.load(open(sys.argv[1])).get("env", {}).get("MY_OWN_VAR", ""))' "$H/.claude/settings.json")
check "MS-04 settings.json env TOLLGATE_STATE_DIR equals the state folder, a user env value is kept" \
    "$([ "$_state_env" = "$ST" ] && [ "$_own_env" = "keep-me" ] && echo true || { echo "  env=$_state_env own=$_own_env" >&2; echo false; })"

if [ "$(uname -s)" = Darwin ]; then
    check "MS-07a the nightly job was set up again: its file names the new code folder and the new state folder" \
        "$([ -f "$H/Library/LaunchAgents/tg-job-nightly-index.plist" ] && grep -qF "$DOT" "$H/Library/LaunchAgents/tg-job-nightly-index.plist" \
           && grep -qF "$ST" "$H/Library/LaunchAgents/tg-job-nightly-index.plist" && echo true || echo false)"
fi
check "MS-07b a connector registered with the old loader is registered again with the new one, and one that was not is left alone" \
    "$(grep -qF "mcp add --scope user atlassian" "$H/bin/claude.log" && grep -F "mcp add --scope user atlassian" "$H/bin/claude.log" | grep -qF "$ST/config/credentials.sh" \
       && ! grep -qE "mcp add --scope user (notion|slack)" "$H/bin/claude.log" && echo true || { tail -5 "$H/bin/claude.log" >&2; echo false; })"
check "MS-07c the end of the run lists the old places that are safe to delete" \
    "$(grep -q 'safe to delete' "$H/../last.out" && grep -qF "$H/.tollgate" "$H/../last.out" && grep -qF "$H/.claude/tollgate-config" "$H/../last.out" \
       && grep -qF "$C" "$H/../last.out" && grep -qF "$MS_MINILM" "$H/../last.out" && echo true || { tail -25 "$H/../last.out" >&2; echo false; })"

# ── MS-05 a second short run with the input closed asks nothing and keeps memory ──
_mem_before=$(find "$ST/memory" -type f | wc -l | tr -d ' ')
INSTALL_REPO="$DOT" INSTALL_TRACE=1 run_install "$H" --skip-venv; rc=$?
_mem_after=$(find "$ST/memory" -type f | wc -l | tr -d ' ')
_asked=$(grep -cE '^\++ builtin read -[a-z]*p' "$H/../last.out" || true)
check "MS-05 second short run with the input closed: exit 0, no question asked, memory file count unchanged" \
    "$([ $rc -eq 0 ] && [ "$_asked" = 0 ] && [ "$_mem_before" = "$_mem_after" ] && [ "$_mem_before" -ge 5 ] \
       && [ "$(readlink "$_link_code")" = "$ST/memory" ] && echo true || { echo "  rc=$rc asked=$_asked memory $_mem_before -> $_mem_after" >&2; tail -8 "$H/../last.out" >&2; echo false; })"

# ── MS-08 a vault chosen after migration: its real memory folder joins the shared memory, then is linked ──
_late_vault="$H/late-vault"; mkdir -p "$_late_vault"
_late_link="$H/.claude/projects/$(ms_slug "$_late_vault")/memory"
mkdir -p "$_late_link"; echo "late note" > "$_late_link/late.md"
INSTALL_REPO="$DOT" run_install "$H" --non-interactive --vault "$_late_vault" --skip-venv; rc=$?
check "MS-08 a real memory folder for a vault chosen after migration is copied into the state memory before it is linked" \
    "$([ $rc -eq 0 ] && [ -f "$ST/memory/late.md" ] && [ "$(readlink "$_late_link")" = "$ST/memory" ] \
       && echo true || { echo "  rc=$rc link=$(readlink "$_late_link")" >&2; tail -8 "$H/../last.out" >&2; echo false; })"

# ── MS-09 the old config deleted as advised: a rerun still finds the same folders and asks nothing ──
mv "$H/.claude/tollgate-config" "$H/../old-config-removed"
INSTALL_REPO="$DOT" INSTALL_TRACE=1 run_install "$H" --skip-venv; rc=$?
_asked=$(grep -cE '^\++ builtin read -[a-z]*p' "$H/../last.out" || true)
_extra=$(find "$BASE" -maxdepth 1 -name '*-dotfiles' | wc -l | tr -d ' ')
check "MS-09 after the old config is removed, a short rerun exits 0, asks nothing and keeps one code folder" \
    "$([ $rc -eq 0 ] && [ "$_asked" = 0 ] && [ "$_extra" = 1 ] && echo true || { echo "  rc=$rc asked=$_asked code folders=$_extra" >&2; tail -8 "$H/../last.out" >&2; echo false; })"

# ── MS-10 an old plain install already at the fixed path, updated from a new download ──
# The update sets the old folder aside before the copy runs, so its notes must be read from the backup.
H=$(new_world ms-10); BASE="$H/Developer/$FAKE_USER"; DOT="$BASE/tollgate-dotfiles"; ST="$BASE/tollgate-state"
mkdir -p "$DOT"
ms_seed "$H" "$DOT"
echo "plain install note" > "$DOT/memory/note.md"
C=$(ms_put_repo "$H" tollgate-x)
INSTALL_REPO="$C" run_install "$H" --non-interactive --name "Ada Tester" --vault "$H/vault" --skip-venv; rc=$?
_link_code="$H/.claude/projects/$(ms_slug "$DOT")/memory"
check "MS-10 old plain install at the fixed path, updated from a download: its notes are in the state memory and the memory link resolves there" \
    "$([ $rc -eq 0 ] && [ -f "$ST/memory/note.md" ] && [ -f "$ST/memory/c1.md" ] && [ "$(readlink "$_link_code")" = "$ST/memory" ] \
       && [ -f "$_link_code/note.md" ] && [ -f "$ST/config/layout-version" ] \
       && [ "$(cat "$ST"/backups/legacy-code-*/memory/note.md)" = "plain install note" ] && ls -d "$ST"/backups/legacy-code-* >/dev/null 2>&1 \
       && echo true || { echo "  rc=$rc link=$(readlink "$_link_code")" >&2; tail -8 "$H/../last.out" >&2; echo false; })"

# ── MS-11 the folder the run started from holds memory but is not the saved code folder ──
H=$(new_world ms-11); BASE="$H/Developer/$FAKE_USER"; ST="$BASE/tollgate-state"
C=$(ms_put_repo "$H" tollgate-moved)
mkdir -p "$C/memory"; echo "moved folder note" > "$C/memory/moved.md"
INSTALL_REPO="$C" run_install "$H" --non-interactive --name "Ada Tester" --vault "$H/vault" --skip-venv; rc=$?
check "MS-11 a starting folder with memory that is not the saved code folder: its note is copied into the state memory" \
    "$([ $rc -eq 0 ] && [ -f "$ST/memory/moved.md" ] && [ -f "$ST/config/layout-version" ] && echo true || { echo "  rc=$rc" >&2; tail -8 "$H/../last.out" >&2; echo false; })"

# ── MS-12 a starting folder that is a git clone is never listed as safe to delete ──
H=$(new_world ms-12); BASE="$H/Developer/$FAKE_USER"; ST="$BASE/tollgate-state"
C=$(ms_put_repo "$H" tollgate-clone)
mkdir -p "$C/.git" "$C/memory"; echo "clone note" > "$C/memory/clone.md"
INSTALL_REPO="$C" run_install "$H" --non-interactive --name "Ada Tester" --vault "$H/vault" --skip-venv; rc=$?
check "MS-12 a starting folder that holds .git is copied but not listed under the safe-to-delete places" \
    "$([ $rc -eq 0 ] && [ -f "$ST/memory/clone.md" ] && ! grep -qxF "    $C" "$H/../last.out" && echo true || { echo "  rc=$rc" >&2; tail -12 "$H/../last.out" >&2; echo false; })"

# ── MS-06 --uninstall on a seeded old layout (no marker) removes what the old manifest lists ──
H=$(new_world ms-06); BASE="$H/Developer/$FAKE_USER"; ST="$BASE/tollgate-state"
C=$(ms_put_repo "$H" tollgate-main)
ms_seed "$H" "$C"
INSTALL_REPO="$C" run_install "$H" --uninstall; rc=$?
_env_gone=$(python3 -I -c 'import json,sys; e=json.load(open(sys.argv[1])).get("env", {}); print("true" if "TOLLGATE_HOME" not in e and e.get("MY_OWN_VAR") == "keep-me" else "false")' "$H/.claude/settings.json")
check "MS-06 --uninstall on an old layout (no marker): exit 0, the listed command and env entry are removed, the user's env stays, the old manifest is gone, no state folder made" \
    "$([ $rc -eq 0 ] && [ ! -e "$H/.claude/commands/tg-start.md" ] && [ "$_env_gone" = true ] && [ ! -e "$H/.claude/tollgate/manifest.json" ] \
       && [ ! -e "$ST/config/layout-version" ] && [ ! -e "$H/Library/LaunchAgents/tg-job-nightly-index.plist" ] && echo true || { tail -8 "$H/../last.out" >&2; echo false; })"

if [ "$MS_STANDALONE" = 1 ]; then
    echo ""
    echo "Results: $PASS passed, $FAIL failed"
    [ "$FAIL" -eq 0 ] && exit 0 || exit 1
fi
