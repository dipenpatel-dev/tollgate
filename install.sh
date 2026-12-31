#!/usr/bin/env bash
# install.sh — One-button setup for Tollgate
# Run once after cloning. Safe to re-run: backs up files, skips already-done steps.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CLAUDE_DIR="$HOME/.claude"
MIN_CLAUDE_VERSION="2.1.295"   # first Claude Code with the hook field onFailure: "block"
KEEP_BACKUPS=3
KC_PREFIX="tollgate"
OS="$(uname -s)"   # Darwin | Linux | MINGW* | CYGWIN*

# ── Non-interactive mode (automated tests, CI) ────────────────────────────────
# ./install.sh --non-interactive   or   TOLLGATE_NONINTERACTIVE=1 ./install.sh
# Every prompt takes its default. Service connections are skipped. An existing
# setup is always migrated, never cleaned, so ~/.claude is never wiped unattended.
# ./install.sh --dry-run   prints every action that would change disk, runs none.
# Answers can be given as flags, so no question is asked for them:
#   --vault PATH   --initials AB   --ticket-prefix T   --name "Full Name"
#   --vault-git none|local|remote   (or env TOLLGATE_VAULT_GIT)  how the vault is saved
# ./install.sh --restore-settings   puts the newest settings.json backup back.
# ./install.sh --uninstall   removes only what Tollgate installed (see the manifest below).
# ./install.sh --rollback   puts the previous copy of the Tollgate code back, then runs the installer from it.
# ./install.sh --with-venv / --skip-venv   build (or never build) the Python venv and search index.
# ./install.sh --with-cron   schedule the nightly search-index job (macOS launchd).
# ./install.sh --strict   stop, instead of warning, when Claude Code is older than the minimum.
# ./install.sh --advanced   asks every setup question. Without it only your name and notes folder are asked.
# ./install.sh --replace-claude-md   replaces a CLAUDE.md that Tollgate did not write, after a backup.
# ./install.sh --replace-commands   replaces tg-*.md skills you changed since Tollgate wrote them, after a backup.
# ./install.sh --help   prints every flag.
# ./install.sh --add jira   registers Jira (browser sign-in) if it is not added yet, then stops.
DRY_RUN=0
RESTORE_SETTINGS=0
UNINSTALL=0
ROLLBACK=0
WITH_CRON=0
WITH_VENV=0
SKIP_VENV=0
STRICT=0
SIMPLE_MODE=true
REPLACE_CLAUDE_MD=0
REPLACE_COMMANDS=0
ADD_REQUESTED=0; ADD_SERVICE=""
ATLASSIAN_MCP_URL="https://mcp.atlassian.com/v1/mcp"   # used by --add jira and by the MCP server step
FLAG_VAULT_GIT=""; FLAG_VAULT=""; FLAG_INITIALS=""; FLAG_TICKET_PREFIX=""; FLAG_NAME=""

REPO_DIR_EARLY="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TOLLGATE_VERSION="$(tr -d ' \r\n' < "$REPO_DIR_EARLY/VERSION" 2>/dev/null || true)"
[ -n "$TOLLGATE_VERSION" ] || TOLLGATE_VERSION="unknown"

usage() {
  cat <<USAGE
Tollgate installer ${TOLLGATE_VERSION}
Usage: ./install.sh [flags]

Without flags this is the short setup: it asks your name and notes folder.

  --advanced            Ask every setup question, including services and a clean start.
  --replace-claude-md   Replace a ~/.claude/CLAUDE.md that Tollgate did not write, without asking.
                        It is moved to CLAUDE.md.pre-tollgate.<time> first.
  --replace-commands    Replace tg-*.md skills you changed since Tollgate wrote them. Each is backed up first.
  --non-interactive     Take every default; ask nothing. Never cleans ~/.claude.
  --dry-run             Print what would change; change nothing.
  --vault PATH          Notes folder (vault).
  --vault-git MODE      How the vault is saved: none, local or remote. Env TOLLGATE_VAULT_GIT works too.
  --initials AB         Your initials (letters only).
  --ticket-prefix T     Ticket prefix (letters only).
  --name "Full Name"    Your name.
  --add jira            Register Jira (browser sign-in) with Claude Code if it is not added, then stop.
                        An existing registration is never removed. With --dry-run, print the command.
  --restore-settings    Put the newest settings.json backup back, then stop.
  --uninstall           Remove only what Tollgate installed: the command files and the settings.json
                        hooks, permissions and env names listed in <state folder>/config/manifest.json,
                        plus the scheduled job it made. Your own files and settings are kept. Settings
                        are backed up first; removed command files are moved to a backup folder.
  --rollback            Put the previous copy of the Tollgate code back (kept from the last update), then run
                        the installer from it. Running --rollback again goes forward again. Your notes and
                        saved state are not touched.
  --with-venv           Build the Python venv and the search index without asking.
  --skip-venv           Never build the venv or the search index.
  --with-cron           Schedule the nightly search-index job without asking (macOS only).
  --strict              Stop (exit 1) when Claude Code is older than ${MIN_CLAUDE_VERSION:-2.1.295} or not found.
                        Without it, that is only a warning.
  --help                Show this text.

Each run writes <state folder>/config/manifest.json (what Tollgate owns) and
<state folder>/config/installed-version. The state folder is <base>/tollgate-state. An update removes
owned entries that upstream dropped.
USAGE
}

ORIG_ARGS=("$@")   # kept so a stop message can repeat the same run

while [ $# -gt 0 ]; do
  case "$1" in
    --non-interactive)   TOLLGATE_NONINTERACTIVE=1 ;;
    --dry-run)           DRY_RUN=1 ;;
    --restore-settings)  RESTORE_SETTINGS=1 ;;
    --uninstall)         UNINSTALL=1 ;;
    --rollback)          ROLLBACK=1 ;;
    --with-cron)         WITH_CRON=1 ;;
    --with-venv)         WITH_VENV=1 ;;
    --skip-venv)         SKIP_VENV=1 ;;
    --strict)            STRICT=1 ;;
    --advanced)          SIMPLE_MODE=false ;;
    --replace-claude-md) REPLACE_CLAUDE_MD=1 ;;
    --replace-commands)  REPLACE_COMMANDS=1 ;;
    --help|-h)           usage; exit 0 ;;
    --add=*)             ADD_REQUESTED=1; ADD_SERVICE="${1#*=}" ;;
    --add)
      if [ $# -lt 2 ]; then echo "  $1 needs a value." >&2; exit 2; fi
      ADD_REQUESTED=1; ADD_SERVICE="$2"
      shift ;;
    --vault=*)           FLAG_VAULT="${1#*=}" ;;
    --vault-git=*)       FLAG_VAULT_GIT="${1#*=}" ;;
    --initials=*)        FLAG_INITIALS="${1#*=}" ;;
    --ticket-prefix=*)   FLAG_TICKET_PREFIX="${1#*=}" ;;
    --name=*)            FLAG_NAME="${1#*=}" ;;
    --vault|--vault-git|--initials|--ticket-prefix|--name)
      if [ $# -lt 2 ]; then echo "  $1 needs a value." >&2; exit 2; fi
      case "$1" in
        --vault)         FLAG_VAULT="$2" ;;
        --vault-git)     FLAG_VAULT_GIT="$2" ;;
        --initials)      FLAG_INITIALS="$2" ;;
        --ticket-prefix) FLAG_TICKET_PREFIX="$2" ;;
        --name)          FLAG_NAME="$2" ;;
      esac
      shift ;;
    *) echo "  Unknown flag: $1 (try --help)" >&2; exit 2 ;;
  esac
  shift
done
TOLLGATE_NONINTERACTIVE="${TOLLGATE_NONINTERACTIVE:-0}"

# Checked here so a bad value stops the run and never falls through to a full install.
if [ "$ADD_REQUESTED" = 1 ] && [ "$ADD_SERVICE" != "jira" ]; then
  echo "  --add accepts only jira. Got: ${ADD_SERVICE:-nothing}" >&2
  exit 2
fi

# Initials and ticket prefix are letters only. Checked here so a bad flag stops
# the run before anything is written.
for _flag in "initials:$FLAG_INITIALS" "ticket-prefix:$FLAG_TICKET_PREFIX"; do
  if [ -n "${_flag#*:}" ] && [[ ! "${_flag#*:}" =~ ^[A-Za-z]+$ ]]; then
    echo "  --${_flag%%:*} must be letters only (A to Z). Got: ${_flag#*:}" >&2
    exit 2
  fi
done

# The vault git mode is none, local or remote. A bad flag or env value stops the run before
# anything is written. A flag wins over the env variable.
VAULT_GIT_EXPLICIT="${FLAG_VAULT_GIT:-${TOLLGATE_VAULT_GIT:-}}"
VAULT_GIT_EXPLICIT="$(printf '%s' "$VAULT_GIT_EXPLICIT" | tr 'A-Z' 'a-z')"
case "$VAULT_GIT_EXPLICIT" in
  ""|none|local|remote) ;;
  *) echo "  --vault-git must be none, local or remote. Got: $VAULT_GIT_EXPLICIT" >&2; exit 2 ;;
esac

# Prompt reads (read -p / -rp / -rsp) are answered with "" (the default) in
# non-interactive mode. Reads without -p (while read loops) use the builtin.
# A prompt read that finds the input closed (end of file) is also answered with "" and sets
# STDIN_CLOSED=1, so a question takes its default and a loop can stop asking.
STDIN_CLOSED=0
read() {
  local _a _is_prompt=false _var="REPLY"
  for _a in "$@"; do
    [[ "$_a" =~ ^-[a-z]*p[a-z]*$ ]] && _is_prompt=true
  done
  if [ "$TOLLGATE_NONINTERACTIVE" != "1" ] || [ "$_is_prompt" = false ]; then
    if builtin read "$@"; then return 0; fi
    [ "$_is_prompt" = true ] || return 1
    STDIN_CLOSED=1   # the builtin has already set the variable (empty at the end of input)
    echo "" >&2
    return 0
  fi
  _a="${!#}"
  [[ "$_a" =~ ^[A-Za-z_][A-Za-z0-9_]*$ ]] && _var="$_a"
  case "$_var" in
    _choice) printf -v "$_var" '%s' "m" ;;   # migrate, never clean
    *)       printf -v "$_var" '%s' "" ;;
  esac
  echo "" >&2   # stderr: ask() returns its answer on stdout via $(...)
}

# ── Python check ──────────────────────────────────────────────────────────────
# Hooks and the settings merge need python3 >= 3.12. Checked by running it, not by
# `command -v`: on macOS without Command Line Tools /usr/bin/python3 is a stub
# that exists but opens an install dialog and fails.
MIN_PYTHON="3.12"
if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1; then
  _py_found="$(python3 -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)" || _py_found=""
  echo "  Tollgate needs Python ${MIN_PYTHON} or newer, found ${_py_found:-no working python3}"
  echo "  The command python3 --version must print ${MIN_PYTHON} or newer."
  echo "  Put the Python ${MIN_PYTHON} folder first on your PATH, then re-run ./install.sh"
  echo "  macOS: brew install python@3.12 (then use the python3 in brew's bin folder)"
  echo "  Linux: install python3.12 (deadsnakes on Ubuntu, pyenv or uv elsewhere); see docs/prerequisites.md"
  exit 1
fi

# ── --add jira: register one service, then stop ──────────────────────────────
# Never removes a registration. An `unknown` state still tries the add, which the CLI can refuse.
add_jira() {
  local cmd="claude mcp add --scope user --transport http atlassian $ATLASSIAN_MCP_URL"
  local signin="To sign in, run /mcp in Claude Code."
  if [ "$DRY_RUN" = 1 ]; then
    echo "  [dry-run] would run: $cmd"
    return 0
  fi
  if ! command -v claude >/dev/null 2>&1; then
    echo "  Jira was not added: the claude command was not found."
    echo "  Install Claude Code, open a new terminal, then run: $REPO_DIR/install.sh --add jira"
    return 1
  fi
  if [ "$(python3 "$REPO_DIR/scripts/setup/status.py" --only jira 2>/dev/null || true)" = "added" ]; then
    echo "  Jira is already added. Nothing was changed. $signin"
    return 0
  fi
  if ! claude mcp add --scope user --transport http atlassian "$ATLASSIAN_MCP_URL" >/dev/null 2>&1; then
    echo "  Jira was not added: the claude command failed. Jira may already be added."
    echo "  To see why, run: $cmd"
    return 1
  fi
  echo "  Jira added. $signin"
}
if [ "$ADD_REQUESTED" = 1 ]; then
  add_jira || exit 1
  exit 0
fi

# Rewritten command calls hold the repo path unquoted (a quoted path would no longer match the
# permission rule), so a path with whitespace is refused here, before anything is written.
case "$REPO_DIR" in
  *[[:space:]]*)
    echo "  The Tollgate folder path contains a space: $REPO_DIR"
    echo "  Move the repo to a path without spaces, then re-run ./install.sh"
    exit 1 ;;
esac

# An existing search environment (venv) on an older Python would run the hooks and the
# index job at run time, so it must be 3.12 or newer too. One helper, two call sites:
# before any backup or wipe of an existing ~/.claude, and again once the vault path is
# final. The venv folder comes from the paths file, else the default state folder.
# It only reads and prints; it deletes nothing. Argument: the vault path, if known.
check_existing_search_python() {
  local _state _venv_py _found
  _state="$(TOLLGATE_PATHS="${TOLLGATE_PATHS:-$TG_STATE_DIR/paths.yaml}" TOLLGATE_KNOWLEDGE="${1:-}" \
    TOLLGATE_STATE_DIR="$STATE_ROOT" "$REPO_DIR/scripts/core/tg_path" state 2>/dev/null)" || _state="$STATE_ROOT"
  _venv_py="$_state/venv/bin/python3"
  [ -x "$_venv_py" ] || return 0
  "$_venv_py" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' >/dev/null 2>&1 && return 0
  _found="$("$_venv_py" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)" || _found=""
  echo "  Tollgate needs Python ${MIN_PYTHON} or newer, existing search environment uses ${_found:-an unknown version}: delete ${_state}/venv and re-run"
  exit 1
}

# Standard skills list (used in migration analysis and custom-skill detection)
STANDARD_SKILLS="tg-arch tg-close tg-dev tg-devops tg-doc-gen tg-draft tg-explain tg-explore tg-handoff tg-influence tg-learn tg-pr-review tg-pull-notes tg-qa tg-reference-import tg-retrieve tg-save tg-setup tg-spec tg-sre tg-start tg-status tg-support tg-sweep tg-sync tg-terraform tg-think-calibrate tg-ticket tg-tracker tg-weekly tg-whiteboard"

# ── Formatting ────────────────────────────────────────────────────────────────
BOLD='\033[1m'; RESET='\033[0m'; GREEN='\033[0;32m'
YELLOW='\033[0;33m'; DIM='\033[2m'; CYAN='\033[0;36m'

header() { echo -e "\n${BOLD}── $1 ──${RESET}"; }
ok()     { echo -e "  ${GREEN}✓${RESET}  $1"; }
note()   { echo -e "  ${YELLOW}→${RESET}  $1"; }
dim()    { echo -e "  ${DIM}$1${RESET}"; }
info()   { echo -e "  ${CYAN}$1${RESET}"; }

# ── Plain-text prompt ─────────────────────────────────────────────────────────
ask() {
  local prompt="$1" default="${2:-}" result
  if [ -n "$default" ]; then
    read -rp "  $prompt [$default]: " result
    echo "${result:-$default}"
  else
    read -rp "  $prompt: " result
    echo "$result"
  fi
}

# ── Where Tollgate lives ──────────────────────────────────────────────────────
# The base folder holds <stem>-dotfiles (the code) and <stem>-state (config, memory, index, backups).
# Order: TOLLGATE_STATE_DIR from the environment (taken as given, the base is its parent), then the
# same name in settings.json env, then the base saved by an earlier run, then ~/Developer/<login>.
# The saved config is read with sed and never sourced.
_saved_value() {   # _saved_value NAME -> the last NAME="value" line of the saved config, unescaped
  # The config in the state folder wins once the state folder is known (SAVED_CONFIG_NEW); the old
  # ~/.claude/tollgate-config is read only when the new one lacks the line, since it may be deleted.
  local _file _value
  for _file in "${SAVED_CONFIG_NEW:-}" "$CLAUDE_DIR/tollgate-config"; do
    [ -n "$_file" ] && [ -f "$_file" ] || continue
    _value="$(sed -n "s/^$1=\"\(.*\)\"[[:space:]]*\$/\1/p" "$_file" | tail -n 1 | sed 's/\\\(.\)/\1/g')"
    [ -z "$_value" ] || { printf '%s\n' "$_value"; return 0; }
  done
  return 0
}

_settings_state_dir() {   # prints env.TOLLGATE_STATE_DIR from settings.json, or nothing
  python3 -I -c 'import json, sys
try:
    value = json.load(open(sys.argv[1])).get("env", {}).get("TOLLGATE_STATE_DIR", "")
except (OSError, ValueError, AttributeError):
    value = ""
print(value if isinstance(value, str) else "")' "$CLAUDE_DIR/settings.json" 2>/dev/null || true
}

_login_name="${USER:-$(id -un)}"
_default_base="$HOME/Developer/$_login_name"
STATE_ROOT=""
BASE_DIR=""
STATE_FROM_ENV=0
SAVED_CONFIG_NEW=""
if [ -n "${TOLLGATE_STATE_DIR:-}" ]; then
  STATE_ROOT="$TOLLGATE_STATE_DIR"
  BASE_DIR="$(dirname "$STATE_ROOT")"
  STATE_FROM_ENV=1
  SAVED_CONFIG_NEW="$STATE_ROOT/config/tollgate-config"
else
  _settings_state="$(_settings_state_dir)"
  if [ -n "$_settings_state" ]; then
    BASE_DIR="$(dirname "$_settings_state")"
    SAVED_CONFIG_NEW="$_settings_state/config/tollgate-config"
  else
    BASE_DIR="$(_saved_value SAVED_BASE)"
  fi
fi
FOLDER_STEM="$(_saved_value SAVED_FOLDER_STEM)"
[ -n "$FOLDER_STEM" ] || FOLDER_STEM="$(_saved_value SAVED_PREFIX)"
[ -n "$FOLDER_STEM" ] || FOLDER_STEM="tollgate"
if [ -z "$BASE_DIR" ]; then
  BASE_DIR="$_default_base"
  if [ "$SIMPLE_MODE" = false ]; then
    BASE_DIR="$(ask "Base folder path (press Enter for default)" "$_default_base")"
    BASE_DIR="${BASE_DIR/#\~/$HOME}"
    case "$BASE_DIR" in /*) ;; *) BASE_DIR="$PWD/$BASE_DIR" ;; esac
  fi
fi
[ "$STATE_FROM_ENV" = 1 ] || STATE_ROOT="$BASE_DIR/${FOLDER_STEM}-state"
DOTFILES_DIR="$BASE_DIR/${FOLDER_STEM}-dotfiles"

# ── Where state lives ────────────────────────────────────────────────────────
# Everything Tollgate keeps (config, memory, index, backups) sits under STATE_ROOT. TOLLGATE_STATE_DIR is
# exported so every script this run starts finds the same folder. LAYOUT_FILE exists once the state of an
# earlier install has been copied here (or when there was none).
export TOLLGATE_STATE_DIR="$STATE_ROOT"
TG_STATE_DIR="$STATE_ROOT/config"
MANIFEST="$TG_STATE_DIR/manifest.json"
INSTALLED_VERSION_FILE="$TG_STATE_DIR/installed-version"
LAYOUT_FILE="$TG_STATE_DIR/layout-version"
TOLLGATE_CONFIG="${TOLLGATE_CONFIG:-$TG_STATE_DIR/tollgate-config}"
CREDS_SCRIPT="$TG_STATE_DIR/credentials.sh"
BACKUP_ROOT="$STATE_ROOT/backups"
EMBED_MODEL="${TOLLGATE_EMBED_MODEL:-all-MiniLM-L6-v2}"                      # same defaults as scripts/search/config.py
RERANK_MODEL="${TOLLGATE_RERANK_MODEL:-cross-encoder/ms-marco-MiniLM-L-6-v2}"

# ── Restore the settings backup and stop ─────────────────────────────────────
# With the new layout the newest backup in the backup folder is used, then one beside the file.
if [ "$RESTORE_SETTINGS" = 1 ]; then
  if [ -f "$LAYOUT_FILE" ]; then
    python3 "$REPO_DIR/installer/merge_settings.py" --restore "$CLAUDE_DIR/settings.json" --backup-dir "$BACKUP_ROOT/files"
  else
    python3 "$REPO_DIR/installer/merge_settings.py" --restore "$CLAUDE_DIR/settings.json"
  fi
  exit $?
fi

# ── Uninstall: remove only what the manifest lists ───────────────────────────
# Runs before any copy. Until the new layout marker exists, the old manifest and backups are read.
if [ "$UNINSTALL" = 1 ]; then
  if [ -f "$STATE_ROOT/config/layout-version" ]; then _un_dir="$STATE_ROOT/config"; else _un_dir="$CLAUDE_DIR/tollgate"; fi
  _un_manifest="$_un_dir/manifest.json"
  header "Uninstall Tollgate"
  _ts="$(date +%Y%m%d%H%M%S)"
  _cron_launcher="${TOLLGATE_CRON_LAUNCHER:-launchctl}"
  if [ ! -f "$_un_manifest" ]; then
    note "No manifest at $_un_manifest. Nothing Tollgate installed is known, so nothing was removed."
    exit 0
  fi
  if [ "$DRY_RUN" = 1 ]; then
    note "[dry-run] would remove the settings.json entries listed in $_un_manifest (settings backed up first)"
    note "[dry-run] would move the command files listed there out of $CLAUDE_DIR/commands into $_un_dir/removed/ (a link is left in place)"
    note "[dry-run] would remove the scheduled job Tollgate made, then the manifest and installed-version files"
    exit 0
  fi
  _un_backup=()
  [ ! -f "$LAYOUT_FILE" ] || _un_backup=(--backup-dir "$BACKUP_ROOT/files")
  python3 "$REPO_DIR/installer/merge_settings.py" --uninstall --backup ${_un_backup[@]+"${_un_backup[@]}"} \
    --manifest "$_un_manifest" "$CLAUDE_DIR/settings.json"
  python3 "$REPO_DIR/installer/manifest.py" uninstall-commands --manifest "$_un_manifest" \
    --commands-dir "$CLAUDE_DIR/commands" --backup-dir "$_un_dir/removed/removed.$_ts"
  while IFS= read -r _job; do
    [ -n "$_job" ] || continue
    python3 "$REPO_DIR/scripts/cron/setup_cron.py" --home "$HOME" --job "$_job" --remove \
      --yes-install-job --launcher "$_cron_launcher" || note "Could not remove scheduled job: $_job"
  done < <(python3 "$REPO_DIR/installer/manifest.py" get-list --manifest "$_un_manifest" --key cron)
  rm -f "$_un_manifest" "$_un_dir/installed-version"
  ok "Tollgate entries removed. Your own commands, settings, notes and memory were not touched."
  dim "Left in place on purpose: CLAUDE.md, tollgate-config, credentials.sh, the shell profile block, the memory link."
  dim "Also kept: $_un_dir/claude-md.sha256 (it records which CLAUDE.md Tollgate wrote)."
  if [ -f "$LAYOUT_FILE" ]; then
    dim "Removed command files are in $_un_dir/removed/. Settings backup: $BACKUP_ROOT/files/settings.json.bak.*"
  else
    dim "Removed command files are in $_un_dir/removed/. Settings backup: settings.json.bak.*"
  fi
  exit 0
fi

# ── Roll back the code, then run the installer from the restored copy ────────
if [ "$ROLLBACK" = 1 ]; then
  if [ "$DRY_RUN" = 1 ]; then
    echo "  [dry-run] would roll back the Tollgate code in $DOTFILES_DIR"
    exit 0
  fi
  python3 "$REPO_DIR/installer/code_home.py" rollback --dest "$DOTFILES_DIR" --backups "$STATE_ROOT/backups" || exit 1
  _args=()
  for _arg in ${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"}; do
    [ "$_arg" = "--rollback" ] || _args+=("$_arg")
  done
  exec bash "$DOTFILES_DIR/install.sh" ${_args[@]+"${_args[@]}"}
fi

# ── Copy Tollgate to its fixed home and continue from there ──────────────────
# Skipped when this run already is the fixed copy. A git clone or a link there is never overwritten.
_repo_real="$(cd "$REPO_DIR" && pwd -P)"
_home_real="$(cd "$DOTFILES_DIR" 2>/dev/null && pwd -P)" || _home_real=""
if [ "$_repo_real" != "$_home_real" ]; then
  if [ -e "$DOTFILES_DIR/.git" ]; then
    echo "  Your Tollgate folder is a git clone. Update it with: git -C \"$DOTFILES_DIR\" pull, then run \"$DOTFILES_DIR/install.sh\"." >&2
    exit 1
  fi
  if [ -L "$DOTFILES_DIR" ]; then
    echo "  Your Tollgate folder is a link: $DOTFILES_DIR. Replace the link with a real folder or remove it, then run \"$DOTFILES_DIR/install.sh\"." >&2
    exit 1
  fi
  if [ "$DRY_RUN" = 1 ]; then
    echo "  [dry-run] would copy Tollgate to $DOTFILES_DIR"
  else
    echo "  Copying Tollgate to $DOTFILES_DIR. The previous copy is kept in $STATE_ROOT/backups/code."
    python3 "$REPO_DIR/installer/code_home.py" stage --src "$REPO_DIR" --dest "$DOTFILES_DIR" || exit 1
    python3 "$REPO_DIR/installer/code_home.py" swap --dest "$DOTFILES_DIR" --backups "$STATE_ROOT/backups" || exit 1
    exec env TOLLGATE_STATE_DIR="$STATE_ROOT" TOLLGATE_HANDOFF_FROM="$REPO_DIR" \
      bash "$DOTFILES_DIR/install.sh" ${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"}
  fi
fi

# ── Copy the state of an earlier install ─────────────────────────────────────
# Runs once, before anything is wired, when the layout marker is missing. Old folders are copied, never
# moved or changed, so an older Tollgate keeps working. The notes folder is the one an earlier run saved, else the
# --vault flag or the default; it only names which Claude memory folder to pick up. A failed copy stops the run here.
if [ ! -f "$LAYOUT_FILE" ]; then
  if [ "$DRY_RUN" = 1 ]; then
    echo "  [dry-run] would copy the state of an earlier install into $STATE_ROOT"
  else
    _mig_vault="${FLAG_VAULT:-$(_saved_value TOLLGATE_KNOWLEDGE)}"
    [ -n "$_mig_vault" ] || _mig_vault="${TOLLGATE_KNOWLEDGE:-}"
    [ -n "$_mig_vault" ] || _mig_vault="$BASE_DIR/${FOLDER_STEM}-knowledge"
    _mig_vault="${_mig_vault/#\~/$HOME}"
    mkdir -p "$STATE_ROOT" || { echo "  Could not create $STATE_ROOT." >&2; exit 1; }
    # Notes that sit in a set-aside old code folder, or in the folder this run started from, are copied too.
    _mig_extra=(); _mig_handoff_mem=""
    for _mig_dir in "$STATE_ROOT"/backups/legacy-code-*/memory "${TOLLGATE_HANDOFF_FROM:+$TOLLGATE_HANDOFF_FROM/memory}"; do
      [ -n "$_mig_dir" ] && [ -d "$_mig_dir" ] && [ ! -L "$_mig_dir" ] && _mig_extra+=(--extra-memory "$_mig_dir")
    done
    [ -z "${TOLLGATE_HANDOFF_FROM:-}" ] || [ ! -d "$TOLLGATE_HANDOFF_FROM/memory" ] || [ -L "$TOLLGATE_HANDOFF_FROM/memory" ] \
      || _mig_handoff_mem="$TOLLGATE_HANDOFF_FROM"
    if ! _mig_report="$(python3 "$REPO_DIR/installer/migrate_state.py" migrate --state-root "$STATE_ROOT" \
          --home "$HOME" --vault "$_mig_vault" --dotfiles "$DOTFILES_DIR" --model "$EMBED_MODEL" --rerank "$RERANK_MODEL" ${_mig_extra[@]+"${_mig_extra[@]}"})"; then
      echo "  Copying the state of your earlier install failed, so nothing was wired. Your old folders were not changed." >&2
      echo "  Report: $_mig_report" >&2
      echo "  Fix what the report names, then run: $REPO_DIR/install.sh" >&2
      exit 1
    fi
    _handoff_mem_copied="$_mig_handoff_mem"   # set only when this run copied and verified that folder's memory
    [ -f "$LAYOUT_FILE" ] || { echo "  The state copy did not finish (no layout marker). Run $REPO_DIR/install.sh again." >&2; exit 1; }
  fi
fi

# ── Cross-platform credential read ────────────────────────────────────────────
cred_read() {
  local service="${KC_PREFIX}-$1"
  case "$OS" in
    Darwin)
      security find-generic-password -a "$USER" -s "$service" -w 2>/dev/null || echo ""
      ;;
    Linux)
      if command -v secret-tool &>/dev/null; then
        secret-tool lookup service "$service" account "$USER" 2>/dev/null || echo ""
      else
        # No plain secret file is ever read. Without secret-tool nothing is stored.
        echo ""
      fi
      ;;
    MINGW*|CYGWIN*|MSYS*)
      cmdkey /list | grep -q "tollgate-$1" \
        && powershell -Command "(Get-StoredCredential -Target '${service}').GetNetworkCredential().Password" 2>/dev/null \
        || echo ""
      ;;
    *) echo "";;
  esac
}

# ── Cross-platform credential write ──────────────────────────────────────────
cred_store() {
  local service="$1" value="$2"
  if [ -z "$value" ]; then
    note "Skipped (empty): ${service}"
    return
  fi
  local key="${KC_PREFIX}-${service}"
  if [ "$DRY_RUN" = 1 ]; then
    note "[dry-run] would store credential: ${service}"
    return
  fi
  case "$OS" in
    Darwin)
      # -w with no value (last option) makes security prompt on the terminal.
      # A value after -w would sit in the process list, readable by every user.
      note "macOS Keychain will ask for the ${service} value (type it twice)."
      security add-generic-password -a "$USER" -s "$key" -U -w
      ok "Saved to Keychain: ${service}"
      ;;
    Linux)
      if command -v secret-tool &>/dev/null; then
        printf '%s' "$value" | secret-tool store --label="$key" service "$key" account "$USER" 2>/dev/null
        ok "Saved to Secret Service: ${service}"
      else
        # Refuse: a plain secrets file is not allowed. Skip storing, keep installing.
        note "Not saved: ${service}. secret-tool is missing, so the installer will not store a secret in a plain file."
        note "Fix: sudo apt install libsecret-tools   (then run install.sh --advanced again)"
      fi
      ;;
    MINGW*|CYGWIN*|MSYS*)
      cmdkey /generic:"$key" /user:"$USER" /pass:"$value" &>/dev/null
      ok "Saved to Credential Manager: ${service}"
      ;;
    *)
      note "Unknown OS — could not save ${service}. You may need to re-enter it next time."
      ;;
  esac
}

# ── Hidden token prompt (credential-store-aware) ──────────────────────────────
ask_secret() {
  local prompt="$1" service="$2" result existing masked
  existing=$(cred_read "$service")
  if [ -n "$existing" ]; then
    masked="****${existing: -4}"
    read -rsp "  $prompt [saved: ${masked} — press Enter to keep]: " result
    echo "" >&2
    if [ -z "$result" ]; then echo "$existing"; else echo "$result"; fi
  else
    read -rsp "  $prompt [press Enter to skip]: " result
    echo "" >&2
    echo "$result"
  fi
}

# ── Connection chooser ────────────────────────────────────────────────────────
# Sets global CONNECTION_CHOICE to "mcp", "api", or "skip"
CONNECTION_CHOICE=""
choose_connection() {
  local service="$1" has_mcp="$2" result
  if [ "$TOLLGATE_NONINTERACTIVE" = "1" ]; then
    CONNECTION_CHOICE="skip"
    return
  fi
  echo ""
  if [ "$has_mcp" = "yes" ]; then
    echo "    b) Sign in with your browser   Easiest — a login page opens automatically, no key needed."
    echo "    k) Paste an API key            If you already have one ready."
  else
    echo "    k) Paste an API key            Required for this service."
  fi
  echo "    s) Skip for now                Add this later with install.sh --advanced."
  echo ""
  while true; do
    if [ "$has_mcp" = "yes" ]; then
      read -rp "  Choice [b/k/s]: " result
      if [ "$STDIN_CLOSED" = 1 ] && [ -z "$result" ]; then CONNECTION_CHOICE="skip"; return; fi   # input closed: skip
      result=$(echo "$result" | tr '[:upper:]' '[:lower:]')
      case "$result" in
        b) CONNECTION_CHOICE="mcp";  return;;
        k) CONNECTION_CHOICE="api";  return;;
        s) CONNECTION_CHOICE="skip"; return;;
        *) echo "  Please type b, k, or s.";;
      esac
    else
      read -rp "  Choice [k/s]: " result
      if [ "$STDIN_CLOSED" = 1 ] && [ -z "$result" ]; then CONNECTION_CHOICE="skip"; return; fi   # input closed: skip
      result=$(echo "$result" | tr '[:upper:]' '[:lower:]')
      case "$result" in
        k) CONNECTION_CHOICE="api";  return;;
        s) CONNECTION_CHOICE="skip"; return;;
        *) echo "  Please type k or s.";;
      esac
    fi
  done
}

# ── Escape user input for sed replacement strings ────────────────────────────
# Escapes \, &, and the | delimiter so user-supplied strings (names, company)
# cannot corrupt sed expressions or produce garbled output files.
_sed_escape() {
  printf '%s' "$1" | sed 's/\\/\\\\/g; s/&/\\&/g; s/|/\\|/g'
}

# ── Backup + symlink ──────────────────────────────────────────────────────────
# Every file backup lives under $BACKUP_ROOT/files, named <path below HOME with "/" as "__">.bak.<time>.
# A path outside HOME is named from its full path without the leading "/".
_bak_prefix() {   # _bak_prefix PATH -> the backup name without ".bak.<time>"
  local path="$1" rel
  case "$path" in
    "$HOME"/*) rel="${path#"$HOME"/}" ;;
    *)         rel="${path#/}" ;;
  esac
  printf '%s/files/%s' "$BACKUP_ROOT" "${rel//\//__}"
}

backup() {
  local path="$1" target n=0
  if [ -e "$path" ] && [ ! -L "$path" ]; then
    mkdir -p "$BACKUP_ROOT/files" || return 1
    target="$(_bak_prefix "$path").bak.$(date +%Y%m%d%H%M%S)"
    # A name already in use is never reused, so an earlier backup is never overwritten or entered.
    while [ -e "$target" ] || [ -L "$target" ]; do n=$((n + 1)); target="$(_bak_prefix "$path").bak.$(date +%Y%m%d%H%M%S)-$n"; done
    # A failed move returns non-zero, also inside `if`, so the caller never overwrites the file.
    mv "$path" "$target" || return 1
    note "Backed up: $(basename "$path")"
    prune_bak "$path"
  fi
}

# Keep only the newest $KEEP_BACKUPS "<name>.bak.<14 digit time>" copies of one file. A path ending in
# "memory" is never pruned: it may be the only copy of someone's notes.
prune_bak() {
  local path="$1" keep="${2:-$KEEP_BACKUPS}" f
  case "$path" in *memory) return 0 ;; esac
  { ls -1 "$(_bak_prefix "$path")".bak.* 2>/dev/null | grep -E '\.bak\.[0-9]{14}(-[0-9]+)?$' | sort \
      | awk -v k="$keep" '{a[NR]=$0} END{for(i=1;i<=NR-k;i++)print a[i]}' \
      | while IFS= read -r f; do rm -rf -- "$f"; done; } || true
}

# Keep only the newest $KEEP_BACKUPS full copies of ~/.claude made by this installer.
# Only folders named $BACKUP_ROOT/claude/<14 digit time> are ever deleted.
prune_full_backups() {
  [ "$DRY_RUN" = 1 ] && return 0
  local keep="${1:-$KEEP_BACKUPS}" f
  { ls -1d "$BACKUP_ROOT"/claude/* 2>/dev/null | grep -E '/claude/[0-9]{14}$' | sort \
      | awk -v k="$keep" '{a[NR]=$0} END{for(i=1;i<=NR-k;i++)print a[i]}' \
      | while IFS= read -r f; do rm -rf -- "$f"; done; } || true
}

# ── Backup ~/.claude as a full copy, verified ─────────────────────────────────
# Sets BACKUP_DIR and BACKUP_VERIFIED. Returns non-zero when the copy is not
# complete; the caller decides whether that is fatal (clean mode: always).
_count_all_files() { find -L "$1" -type f 2>/dev/null | wc -l | tr -d ' '; }

backup_claude_dir() {
  BACKUP_VERIFIED=0
  BACKUP_DIR="$BACKUP_ROOT/claude/$(date +%Y%m%d%H%M%S)"
  if [ "$DRY_RUN" = 1 ]; then
    note "[dry-run] would copy $CLAUDE_DIR to $BACKUP_DIR and verify file counts"
    return 0
  fi
  # A name already in use is never reused, so the folder removed on failure is always this run's.
  while [ -e "$BACKUP_DIR" ] || [ -L "$BACKUP_DIR" ]; do
    sleep 1
    BACKUP_DIR="$BACKUP_ROOT/claude/$(date +%Y%m%d%H%M%S)"
  done
  ( umask 077; mkdir -p "$BACKUP_ROOT/claude" && mkdir "$BACKUP_DIR" ) 2>/dev/null || { BACKUP_DIR=""; return 1; }
  local _ok=1 _src _dst
  if ! cp -rL "$CLAUDE_DIR/." "$BACKUP_DIR/" 2>/dev/null; then
    # A broken link makes that copy fail. This one keeps each broken link as a link and copies
    # everything else. It fails when there is no broken link or when anything else cannot be copied.
    python3 -I - "$CLAUDE_DIR" "$BACKUP_DIR" 2>/dev/null <<'PYTHON' || _ok=0
import errno, os, shutil, sys
source, dest = sys.argv[1], sys.argv[2]
broken = []
def skip_broken(folder, names):
    skipped = []
    for name in names:
        path = os.path.join(folder, name)
        if os.path.islink(path):
            try:
                os.stat(path)
            except OSError as exc:
                if exc.errno in (errno.ENOENT, errno.ENOTDIR, errno.ELOOP):
                    broken.append(path)
                    skipped.append(name)
    return skipped
shutil.copytree(source, dest, ignore=skip_broken, dirs_exist_ok=True)
for path in broken:
    link = os.path.join(dest, os.path.relpath(path, source))
    if os.path.lexists(link):
        os.remove(link)
    os.symlink(os.readlink(path), link)
sys.exit(0 if broken else 1)
PYTHON
  fi
  if [ "$_ok" = 1 ]; then
    _src=$(_count_all_files "$CLAUDE_DIR")
    _dst=$(_count_all_files "$BACKUP_DIR")
    if [ "$_src" != "$_dst" ]; then
      note "Backup check failed: $_src files in source, $_dst in copy."
      _ok=0
    fi
  fi
  if [ "$_ok" != 1 ]; then
    chmod -R u+rwx "$BACKUP_DIR" 2>/dev/null || true
    rm -rf -- "$BACKUP_DIR" || note "Could not remove the partial copy: $BACKUP_DIR"
    BACKUP_DIR=""
    return 1
  fi
  BACKUP_VERIFIED=1
}

# ── Wipe ~/.claude. Only runs after a verified backup. ────────────────────────
clean_claude_dir() {
  if [ "$DRY_RUN" = 1 ]; then
    note "[dry-run] would delete $CLAUDE_DIR and recreate it empty"
    return 0
  fi
  if [ "$BACKUP_VERIFIED" != 1 ] || [ -z "$BACKUP_DIR" ] || [ ! -d "$BACKUP_DIR" ]; then
    echo "  Clean aborted: no verified backup. $CLAUDE_DIR was not touched." >&2
    return 1
  fi
  rm -rf "$CLAUDE_DIR"
  mkdir -p "$CLAUDE_DIR"
}

# Move a freshly rendered file into place. An identical file is left alone, so a
# second run changes nothing and leaves no backup. A different file is backed up.
install_rendered() {
  local tmp="$1" dest="$2"
  if [ -f "$dest" ] && cmp -s "$tmp" "$dest"; then rm -f "$tmp"; return 0; fi
  if [ -L "$dest" ]; then cat "$tmp" > "$dest" || return 1; rm -f "$tmp"; return 0; fi
  backup "$dest" || return 1
  mv "$tmp" "$dest" || return 1
}

# ── Whose CLAUDE.md ──────────────────────────────────────────────────────────
# After writing CLAUDE.md the installer records its SHA-256. The record is not in the manifest,
# so --uninstall leaves it in place.
CLAUDE_MD="$CLAUDE_DIR/CLAUDE.md"
CLAUDE_MD_RECORD="$TG_STATE_DIR/claude-md.sha256"
CLAUDE_MD_APPROVED=0
CLAUDE_MD_KEEP=0   # 1: Tollgate wrote it before and it was changed since, so this run leaves it

# stderr is dropped: some Python builds print hash module warnings on import. A real failure
# still returns non-zero, and an unreadable hash means "not ours".
_sha256() {
  python3 -I -c 'import hashlib, sys; print(hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest())' "$1" 2>/dev/null
}

# Ours only when it is a regular file (never a link) whose hash equals the record.
claude_md_is_ours() {
  local hash
  [ ! -L "$CLAUDE_MD" ] && [ -f "$CLAUDE_MD" ] && [ -f "$CLAUDE_MD_RECORD" ] || return 1
  hash="$(_sha256 "$CLAUDE_MD" 2>/dev/null)" || return 1
  [ "$hash" = "$(cat "$CLAUDE_MD_RECORD" 2>/dev/null)" ]
}

_stop_keeping_claude_md() {
  echo "  $CLAUDE_MD was not written by Tollgate, or was changed since. Nothing was changed." >&2
  local command
  command="$(printf '%q ' "$REPO_DIR/install.sh" ${ORIG_ARGS[@]+"${ORIG_ARGS[@]}"} --replace-claude-md)"
  echo "  To replace it (a backup is made first), run: ${command% }" >&2
  exit 1
}

# Runs before any backup, wipe or write. Sets CLAUDE_MD_APPROVED=1 or CLAUDE_MD_KEEP=1, or stops
# the run. An edited or linked profile with a hash record is kept, except in clean mode.
confirm_claude_md_replace() {
  local answer=""
  [ -e "$CLAUDE_MD" ] || [ -L "$CLAUDE_MD" ] || return 0
  claude_md_is_ours && return 0
  if [ "$REPLACE_CLAUDE_MD" = 1 ]; then CLAUDE_MD_APPROVED=1; return 0; fi
  if [ -f "$CLAUDE_MD_RECORD" ] && [ "${INSTALL_MODE:-}" != "clean" ]; then
    CLAUDE_MD_KEEP=1
    note "Kept your CLAUDE.md: it was changed since Tollgate wrote it. It gets no profile updates."
    note "To replace it (a backup is made first), add --replace-claude-md."
    return 0
  fi
  [ "$TOLLGATE_NONINTERACTIVE" != "1" ] || _stop_keeping_claude_md
  if [ "$DRY_RUN" = 1 ]; then
    note "[dry-run] would ask before replacing $CLAUDE_MD (a backup is made first)"
    return 0
  fi
  read -rp "  Replace your CLAUDE.md? A backup is made first. [y/N] " answer || answer=""
  case "$answer" in
    [yY]|[yY][eE][sS]) CLAUDE_MD_APPROVED=1 ;;
    *) _stop_keeping_claude_md ;;
  esac
}

# Moves the approved path itself (file or link) aside, so a link target is never written.
# Sets CLAUDE_MD_KEPT to the new name. The name does not match prune_bak, so it is never pruned.
CLAUDE_MD_KEPT=""
_pre_tollgate_name() {   # prints a name that is not in use
  local name
  name="$CLAUDE_MD.pre-tollgate.$(date +%Y%m%d%H%M%S)"
  while [ -e "$name" ] || [ -L "$name" ]; do
    sleep 1
    name="$CLAUDE_MD.pre-tollgate.$(date +%Y%m%d%H%M%S)"
  done
  printf '%s' "$name"
}

# Clean mode wipes ~/.claude, so the approved profile is put back under the kept name right after
# the wipe: a link as the same link (its target is never written), a file from the verified copy.
clean_keeping_claude_md() {
  local kept target="" is_link=0
  if [ "$CLAUDE_MD_APPROVED" != 1 ] || [ "$DRY_RUN" = 1 ] || { [ ! -e "$CLAUDE_MD" ] && [ ! -L "$CLAUDE_MD" ]; }; then
    clean_claude_dir
    return
  fi
  if [ -L "$CLAUDE_MD" ]; then is_link=1; target="$(readlink "$CLAUDE_MD")"; fi
  clean_claude_dir || return 1
  kept="$(_pre_tollgate_name)"
  if [ "$is_link" = 1 ]; then ln -s "$target" "$kept"; else cp -p "$BACKUP_DIR/CLAUDE.md" "$kept"; fi \
    || { echo "  Could not keep a copy of $CLAUDE_MD. It is in the full copy: $BACKUP_DIR" >&2; return 1; }
  CLAUDE_MD_APPROVED=0
  note "Your earlier CLAUDE.md is kept as: $kept"
  [ -z "$target" ] || note "It was a link to: $target (that file was not changed)"
}

preserve_foreign_claude_md() {
  local kept target=""
  [ "$CLAUDE_MD_APPROVED" = 1 ] || return 0
  [ -e "$CLAUDE_MD" ] || [ -L "$CLAUDE_MD" ] || return 0
  kept="$(_pre_tollgate_name)"
  [ ! -L "$CLAUDE_MD" ] || target="$(readlink "$CLAUDE_MD")"
  mv "$CLAUDE_MD" "$kept"
  if [ ! -e "$kept" ] && [ ! -L "$kept" ]; then
    echo "  Could not keep a copy of $CLAUDE_MD. Stopping." >&2
    exit 1
  fi
  CLAUDE_MD_KEPT="$kept"
  note "Your earlier CLAUDE.md is kept as: $kept"
  [ -z "$target" ] || note "It was a link to: $target (that file was not changed)"
}

record_claude_md_hash() {
  local tmp="$CLAUDE_MD_RECORD.tollgate-tmp"
  mkdir -p "$TG_STATE_DIR"
  _sha256 "$CLAUDE_MD" > "$tmp"
  if cmp -s "$tmp" "$CLAUDE_MD_RECORD"; then rm -f "$tmp"; else mv "$tmp" "$CLAUDE_MD_RECORD"; fi
}

symlink() {
  local src="$1" dest="$2"
  backup "$dest" || return 1
  if [ -L "$dest" ] && [ "$(readlink "$dest")" = "$src" ]; then
    ok "Already linked: $(basename "$dest")"
  else
    ln -sfn "$src" "$dest"
    ok "Linked: $(basename "$dest")"
  fi
}

# ── Claude Code version check ─────────────────────────────────────────────────
# The PHI and secret hooks use the hook field onFailure: "block", which needs
# Claude Code MIN_CLAUDE_VERSION or later. On older builds a hook that cannot
# start fails open. Warns by default; --strict stops the install instead.
_version_number() {   # 2.1.311 -> 2000001000311 (compare as plain integers, bash 3.2 safe)
  printf '%s' "$1" | awk -F. '{printf "%.0f", $1*1000000000000 + $2*1000000 + $3}'
}
check_claude_version() {
  local raw ver
  CLAUDE_VERSION_STATUS="ok"
  if ! command -v claude >/dev/null 2>&1; then
    CLAUDE_VERSION_STATUS="missing"
  else
    raw="$(claude --version 2>/dev/null || true)"
    ver="$(printf '%s' "$raw" | sed -n 's/^[^0-9]*\([0-9][0-9]*\.[0-9][0-9]*\.[0-9][0-9]*\).*/\1/p' | head -1)"
    if [ -z "$ver" ]; then
      CLAUDE_VERSION_STATUS="missing"
    elif [ "$(_version_number "$ver")" -lt "$(_version_number "$MIN_CLAUDE_VERSION")" ]; then
      CLAUDE_VERSION_STATUS="old"
    fi
  fi
  case "$CLAUDE_VERSION_STATUS" in
    ok) ;;
    old)
      note "Claude Code $ver is older than $MIN_CLAUDE_VERSION."
      note "The PHI and secret hooks will NOT fail closed on this version: a hook that cannot start lets the action through."
      note "Upgrade Claude Code to $MIN_CLAUDE_VERSION or later, then re-run ./install.sh."
      ;;
    missing)
      note "Claude Code was not found (or its version could not be read)."
      note "The PHI and secret hooks need Claude Code $MIN_CLAUDE_VERSION or later to fail closed. Install or upgrade it."
      ;;
  esac
  if [ "$CLAUDE_VERSION_STATUS" != "ok" ] && [ "$STRICT" = 1 ]; then
    echo "  --strict given: stopping because Claude Code is $CLAUDE_VERSION_STATUS (need $MIN_CLAUDE_VERSION or later)." >&2
    exit 1
  fi
}

check_claude_version

# ════════════════════════════════════════════════════════════════════════════
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  Tollgate ${TOLLGATE_VERSION}  -  AI assistant setup"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
echo "  Sets up Claude Code to work the way your team works."
echo ""
echo "  What it does:"
echo "    • Creates a personal notes folder for your work"
echo "    • Installs the Tollgate commands, safety hooks and settings"
echo "    • Saves your details so Claude knows who you are"
echo ""
echo "  When it finishes, open a new terminal, run claude and type /tg-start."
echo "  VS Code is optional."
echo ""
echo "  Press Enter at a question to use the suggested answer."
echo "  Questions? hello@dipenpatel.dev"
echo ""
if [ "$SIMPLE_MODE" = true ]; then
  echo "  Short setup. For every choice, run: $REPO_DIR/install.sh --advanced"
  echo ""
fi

# ── Detect existing setup ─────────────────────────────────────────────────────
INSTALL_MODE="fresh"
DETECTED_VAULT=""
DETECTED_NAME=""
DETECTED_TITLE=""
DETECTED_COMPANY=""
DETECTED_DOMAIN=""
DETECTED_BASE=""
CUSTOM_SKILLS=()
BACKUP_DIR=""

# Escape a value so it is safe inside double quotes in the saved config, which
# later runs source. Backslash, quote, dollar and backtick get a backslash;
# line breaks become spaces so a value cannot add a second line.
_dq() { printf '%s' "$1" | tr '\r\n' '  ' | sed 's/[\\"$`]/\\&/g'; }

# Load saved config from a previous run so users don't re-enter everything
unset CODE_DIR
if [ -f "$TOLLGATE_CONFIG" ]; then
  # shellcheck source=/dev/null
  source "$TOLLGATE_CONFIG"
fi

# The folders of the earlier run, kept before later steps reuse these names. A blank code
# folder is a saved choice, so "set" and "blank" are tracked apart.
PRIOR_BASE="${SAVED_BASE:-}"
SAVED_VAULT="${TOLLGATE_KNOWLEDGE:-}"   # a notes folder saved earlier: the short setup does not ask again
# The same for these saved values: the first save below writes them back, so a stopped run keeps them.
PRIOR_VARS=()
for _name in TOLLGATE_KNOWLEDGE TOLLGATE_PATHS TOLLGATE_CONNECTORS TOLLGATE_INITIALS TOLLGATE_TICKET_PREFIX; do
  [ -z "${!_name:-}" ] || PRIOR_VARS+=("$_name=\"$(_dq "${!_name}")\"")
done
PRIOR_CODE_SET=0
PRIOR_CODE=""
if [ -n "${CODE_DIR+x}" ]; then
  PRIOR_CODE_SET=1; PRIOR_CODE="$CODE_DIR"
elif [ -n "${TOLLGATE_CODE_DIR+x}" ]; then
  PRIOR_CODE_SET=1; PRIOR_CODE="$TOLLGATE_CODE_DIR"
fi

_count_files() { { ls "$1"/*.md 2>/dev/null || true; } | wc -l | tr -d ' '; }

if [ -d "$CLAUDE_DIR" ] && [ "$(ls -A "$CLAUDE_DIR" 2>/dev/null)" ]; then
  EXISTING_COMMANDS=0
  EXISTING_MEMORIES=0

  [ -d "$CLAUDE_DIR/commands" ] && EXISTING_COMMANDS=$(_count_files "$CLAUDE_DIR/commands")
  EXISTING_MEMORIES=$(find "$CLAUDE_DIR/projects" -name "*.md" 2>/dev/null | wc -l | tr -d ' ' || echo "0")

  # An older install exported <PREFIX>_KNOWLEDGE next to TOLLGATE_KNOWLEDGE; only the latter is read now.
  [ -n "${TOLLGATE_KNOWLEDGE:-}" ] && DETECTED_VAULT="$TOLLGATE_KNOWLEDGE"

  if [ -f "$CLAUDE_DIR/CLAUDE.md" ]; then
    DETECTED_NAME=$(grep -m1 "^\*\*Name:\*\*" "$CLAUDE_DIR/CLAUDE.md" 2>/dev/null \
      | sed 's/\*\*Name:\*\* //' | tr -d '\r' || echo "")
    DETECTED_TITLE=$(grep -m1 "^\*\*Title:\*\*" "$CLAUDE_DIR/CLAUDE.md" 2>/dev/null \
      | sed 's/\*\*Title:\*\* //' | tr -d '\r' || echo "")
    DETECTED_COMPANY=$(grep -m1 "^\*\*Company:\*\*" "$CLAUDE_DIR/CLAUDE.md" 2>/dev/null \
      | sed 's/\*\*Company:\*\* //' | tr -d '\r' || echo "")
  fi

  if [ "$SIMPLE_MODE" = true ]; then
    INSTALL_MODE="migrate"
    if [ -f "$MANIFEST" ]; then
      echo "  Existing setup found. It is kept; nothing is wiped. Files are backed up one at a time (.bak)."
    else
      echo "  Existing setup found. It is kept; nothing is wiped. A full copy is made before any change."
    fi
    [ -n "$DETECTED_NAME" ] && echo "  Name on file: $DETECTED_NAME"
  else
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo "  Existing Claude Code setup found"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    echo ""
    printf "  %-22s %s\n" "Commands found:"   "$EXISTING_COMMANDS files"
    printf "  %-22s %s\n" "Memory files:"     "$EXISTING_MEMORIES files"
    [ -n "$DETECTED_NAME" ]   && printf "  %-22s %s\n" "Detected name:"    "$DETECTED_NAME"
    [ -n "$DETECTED_VAULT" ]  && printf "  %-22s %s\n" "Existing vault:"   "$DETECTED_VAULT"
    echo ""
    echo "  What would you like to do?"
    echo ""
    echo "    m) Migrate   Keep your memory and vault, install new skills alongside them."
    echo "    c) Clean     Wipe ~/.claude/ and start completely fresh."
    echo ""
    if [ -f "$MANIFEST" ]; then
      echo "  Clean makes a full copy of ~/.claude/ first. Migrate backs up files one at a time (.bak)."
    else
      echo "  Either way, a full copy of ~/.claude/ is made first. If it fails, nothing is changed."
    fi
    echo ""
    while true; do
      read -rp "  Choice [m/c]: " _choice
      [ "$STDIN_CLOSED" = 1 ] && [ -z "$_choice" ] && _choice="m"   # input closed: migrate, never clean
      _choice=$(echo "$_choice" | tr '[:upper:]' '[:lower:]')
      case "$_choice" in
        m) INSTALL_MODE="migrate"; break;;
        c) INSTALL_MODE="clean";   break;;
        *) echo "  Enter m or c.";;
      esac
    done
  fi

  echo ""

  # Before anything is backed up, wiped or written: a CLAUDE.md that is not ours needs a yes.
  confirm_claude_md_replace

  # Before anything is backed up or wiped: an old search environment ends the run here.
  check_existing_search_python "$DETECTED_VAULT"

  # Full backup on a first install, a migration and a clean start. An update of a
  # Tollgate install (manifest present) backs up file by file (.bak), not the whole folder.
  BACKUP_VERIFIED=0
  if [ "$INSTALL_MODE" = "migrate" ] && [ -f "$MANIFEST" ]; then
    dim "Update of an existing Tollgate install: files are backed up one at a time (.bak), no full copy."
  elif backup_claude_dir; then
    [ "$DRY_RUN" = 1 ] || ok "Backed up existing setup to: $BACKUP_DIR"
  else
    echo "  Could not make a full copy of $CLAUDE_DIR, so nothing was changed." >&2
    [ "$INSTALL_MODE" != "clean" ] || echo "  Clean mode needs a backup, so nothing was deleted." >&2
    exit 1
  fi
  prune_full_backups
  echo ""

  if [ "$INSTALL_MODE" = "clean" ]; then
    clean_keeping_claude_md || exit 1
    [ "$DRY_RUN" = 1 ] || ok "Cleared existing setup — starting fresh"
    echo ""
  fi

  # Advanced mode only: detailed migration analysis
  if [ "$INSTALL_MODE" = "migrate" ] && [ "$SIMPLE_MODE" = false ]; then
    echo ""
    echo "  ── Migration Analysis ──"
    echo ""
    echo "  Skill files:"
    SKILLS_USE_NEW=()
    SKILLS_MODIFIED=()

    if [ -d "$CLAUDE_DIR/commands" ]; then
      for _skill in $STANDARD_SKILLS; do
        _existing_path="$CLAUDE_DIR/commands/${_skill}.md"
        _repo_path="$REPO_DIR/commands/${_skill}.md"
        [ ! -f "$_existing_path" ] && continue
        [ ! -f "$_repo_path" ]    && continue
        _lines_existing=$(wc -l < "$_existing_path" | tr -d ' ')
        _lines_new=$(wc -l < "$_repo_path" | tr -d ' ')
        _diff=$(( _lines_new - _lines_existing ))
        if [ "$_diff" -gt 20 ]; then
          printf "    %-28s existing %s lines / new %s lines  → new has additions, use new\n" \
            "/$_skill" "$_lines_existing" "$_lines_new"
          SKILLS_USE_NEW+=("$_skill")
        elif [ "$_diff" -lt -20 ]; then
          printf "    %-28s existing %s lines / new %s lines  → existing was modified, review\n" \
            "/$_skill" "$_lines_existing" "$_lines_new"
          SKILLS_MODIFIED+=("$_skill")
        else
          printf "    %-28s existing %s lines / new %s lines  → comparable, use new\n" \
            "/$_skill" "$_lines_existing" "$_lines_new"
          SKILLS_USE_NEW+=("$_skill")
        fi
      done
    fi

    echo ""
    echo "  CLAUDE.md:"
    _ref_dir="${BACKUP_DIR:-$CLAUDE_DIR}"
    if [ "$CLAUDE_MD_KEEP" = 1 ]; then
      echo "    Yours is kept as it is."
    elif [ -f "$_ref_dir/CLAUDE.md" ]; then
      _existing_lines=$(wc -l < "$_ref_dir/CLAUDE.md" | tr -d ' ')
      _template_lines=$(wc -l < "$REPO_DIR/CLAUDE.md" | tr -d ' ')
      if [ "$_existing_lines" -gt $(( _template_lines + 10 )) ]; then
        printf "    Existing has %s lines vs template %s lines.\n" "$_existing_lines" "$_template_lines"
        echo "    Likely has custom rules. New CLAUDE.md will be used (identity pre-filled)."
        echo "    Review $_ref_dir/CLAUDE.md after install to recover any custom rules."
      else
        echo "    No significant customization detected. New CLAUDE.md will be used."
      fi
    fi
    echo ""
    _mem_count=$(find "$_ref_dir/projects" -name "*.md" 2>/dev/null | wc -l | tr -d ' ' || echo "0")
    echo "  Memory files:"
    printf "    %s feedback memory files found — all preserved.\n" "$_mem_count"
    echo ""
    echo "  Migration plan:"
    echo "    - All standard skills: install new versions"
    [ "${#SKILLS_MODIFIED[@]}" -gt 0 ] && \
      echo "    - Modified skills: new installed, old saved to $BACKUP_DIR for manual review"
    [ "${#CUSTOM_SKILLS[@]}" -gt 0 ] && \
      echo "    - Custom skills: left where they are in ~/.claude/commands"
    echo "    - Memory files: copied once into the state folder's memory folder; the originals stay where they are"
    echo ""
    read -rp "  Proceed with this migration plan? [Y/n]: " _confirm
    echo ""
    if [[ "$_confirm" =~ ^[Nn]$ ]]; then
      echo "  Migration cancelled. Your backup is at: ${BACKUP_DIR:-none made (update run)}"
      echo "  Run install.sh --advanced to start over."
      exit 0
    fi
  fi

  # Custom skill detection (both modes)
  if [ "$INSTALL_MODE" = "migrate" ] && [ -d "$CLAUDE_DIR/commands" ]; then
    # A command file is Tollgate's when this repo ships it, or when the manifest lists it (an older
    # install's names, which an update replaces). Anything else is the user's own and is always kept.
    _owned_cmds=" $(python3 "$REPO_DIR/installer/manifest.py" get-list --manifest "$MANIFEST" --key commands 2>/dev/null | tr '\n' ' ') "
    for _f in "$CLAUDE_DIR/commands/"*.md; do
      [ ! -f "$_f" ] && continue
      _base=$(basename "$_f" .md)
      _is_standard=false
      for _s in $STANDARD_SKILLS; do
        [ "$_base" = "$_s" ] && _is_standard=true && break
      done
      [ -f "$REPO_DIR/commands/$_base.md" ] && _is_standard=true
      case "$_owned_cmds" in *" $_base.md "*) _is_standard=true ;; esac
      [ "$_is_standard" = false ] && CUSTOM_SKILLS+=("$_f")
    done

    if [ "${#CUSTOM_SKILLS[@]}" -gt 0 ] && [ "$SIMPLE_MODE" = false ]; then
      echo "  Custom skills (always kept):"
      for _f in "${CUSTOM_SKILLS[@]}"; do
        printf "    %s\n" "$(basename "$_f")"
      done
      echo ""
    fi
  fi
else
  confirm_claude_md_replace   # covers a dangling CLAUDE.md link outside the block above
fi  # end existing-setup detection

# ── Dry run stops here: everything below writes to disk or asks for secrets ──
if [ "$DRY_RUN" = 1 ]; then
  header "Dry run: remaining actions (none executed)"
  note "[dry-run] would write $TOLLGATE_CONFIG (saved answers)"
  note "[dry-run] would create empty paths and connectors files under $TG_STATE_DIR"
  note "[dry-run] would save the vault git setting (none, local or remote) in the paths file"
  note "[dry-run] would create the notes vault, scripts and code folders"
  [ "$SIMPLE_MODE" = true ] || note "[dry-run] would clone or update repos listed during setup"
  if [ "$CLAUDE_MD_KEEP" = 1 ]; then
    note "[dry-run] would install commands into $CLAUDE_DIR/commands and keep your CLAUDE.md"
  else
    note "[dry-run] would install commands into $CLAUDE_DIR/commands and CLAUDE.md"
  fi
  if [ "$SIMPLE_MODE" = false ]; then
    note "[dry-run] would store service credentials in the OS keychain"
    note "[dry-run] would register MCP servers"
  fi
  note "[dry-run] would write $CREDS_SCRIPT"
  note "[dry-run] would append an env block to your shell profile"
  note "[dry-run] would merge hooks into $CLAUDE_DIR/settings.json"
  note "[dry-run] would record what it installed in $MANIFEST and write $INSTALLED_VERSION_FILE ($TOLLGATE_VERSION)"
  if [ "$SIMPLE_MODE" = false ]; then
    note "[dry-run] would optionally build the Python venv, the search index and the nightly job"
  else
    { [ "$WITH_VENV" != 1 ] || [ "$SKIP_VENV" = 1 ]; } || note "[dry-run] would build the Python venv and the search index"
    [ "$WITH_CRON" != 1 ] || note "[dry-run] would schedule the nightly job (macOS only)"
  fi
  echo ""
  exit 0
fi

# ── Step 1: Your Details ──────────────────────────────────────────────────────
if [ "$SIMPLE_MODE" = true ]; then
  header "Your Details"
else
  header "Step 1: Your Identity"
  dim "Written into CLAUDE.md so Claude knows your role and context."
fi
echo ""

GIT_NAME=$(git config user.name 2>/dev/null || echo "")
GIT_EMAIL=$(git config user.email 2>/dev/null || echo "")
# On macOS the account's full name is a good default when git has none.
SYSTEM_NAME=""
[ "$OS" != "Darwin" ] || SYSTEM_NAME="$(id -F 2>/dev/null || true)"
_default_name="${FLAG_NAME:-${SAVED_NAME:-${DETECTED_NAME:-${GIT_NAME:-$SYSTEM_NAME}}}}"
# Nothing to ask in non-interactive mode, so an empty name gets a placeholder
# instead of looping forever.
[ -z "$_default_name" ] && [ "$TOLLGATE_NONINTERACTIVE" = "1" ] && _default_name="Tollgate User"
_default_title="${SAVED_TITLE:-${DETECTED_TITLE:-Engineer}}"
_default_company="${SAVED_COMPANY:-${DETECTED_COMPANY:-Not set}}"
_default_domain="${SAVED_DOMAIN:-Health AI}"

# The short setup asks only when there is no default. A closed input gives an empty answer, so the
# question is repeated at most 3 times, then the run stops with the flag that avoids it.
if [ "$SIMPLE_MODE" = true ] && [ -n "$FLAG_NAME" ]; then
  USER_NAME="$FLAG_NAME"
elif [ "$SIMPLE_MODE" = true ] && [ -n "$_default_name" ]; then
  USER_NAME="$_default_name"
else
  USER_NAME=$(ask  "Your full name"    "$_default_name")
fi
_name_tries=0
while [ -z "$USER_NAME" ]; do
  _name_tries=$((_name_tries + 1))
  if [ "$_name_tries" -gt 3 ]; then
    echo "  Your name is required and none was given. Run again with: $REPO_DIR/install.sh --name \"Full Name\"" >&2
    exit 1
  fi
  echo "  Name is required."
  USER_NAME=$(ask "Your full name" "")
done
if [ "$SIMPLE_MODE" = true ]; then
  USER_TITLE="$_default_title"
  USER_COMPANY="$_default_company"
  USER_DOMAIN="$_default_domain"
else
  USER_TITLE=$(ask "Your job title"    "$_default_title")
  USER_COMPANY=$(ask "Your company"   "$_default_company")
  USER_DOMAIN=$(ask  "Your industry (e.g. Health AI, FinTech, Insurance)" "$_default_domain")
fi

# Initials and ticket prefix: letters only, saved upper case. A flag skips the question.
_to_upper() { printf '%s' "$1" | tr '[:lower:]' '[:upper:]'; }
make_initials() {
  printf '%s' "$1" | awk '{r=""; for(i=1;i<=NF&&i<=3;i++) r=r substr($i,1,1); print r}' \
    | tr -cd 'A-Za-z' | tr '[:lower:]' '[:upper:]'
}
ask_letters() {
  local prompt="$1" default="$2" answer tries=0
  while [ "$tries" -lt 3 ]; do
    answer=$(_to_upper "$(ask "$prompt" "$default")")
    if [[ "$answer" =~ ^[A-Z]+$ ]]; then echo "$answer"; return; fi
    echo "  Letters only, please (A to Z)." >&2
    tries=$((tries + 1))
  done
  echo "  No valid answer given. Using $default." >&2
  echo "$default"
}
_default_initials=$(_to_upper "${TOLLGATE_INITIALS:-}")
[[ "$_default_initials" =~ ^[A-Z]+$ ]] || _default_initials=$(make_initials "$USER_NAME")
[ -z "$_default_initials" ] && _default_initials="TG"
_default_ticket=$(_to_upper "${TOLLGATE_TICKET_PREFIX:-}")
[[ "$_default_ticket" =~ ^[A-Z]+$ ]] || _default_ticket="T"
if [ -n "$FLAG_INITIALS" ]; then
  USER_INITIALS=$(_to_upper "$FLAG_INITIALS")
elif [ "$SIMPLE_MODE" = true ]; then
  USER_INITIALS="$_default_initials"
else
  USER_INITIALS=$(ask_letters "Your initials, used in ticket and file names (letters only)" "$_default_initials")
fi
if [ -n "$FLAG_TICKET_PREFIX" ]; then
  TICKET_PREFIX=$(_to_upper "$FLAG_TICKET_PREFIX")
elif [ "$SIMPLE_MODE" = true ]; then
  TICKET_PREFIX="$_default_ticket"
else
  TICKET_PREFIX=$(ask_letters "Ticket prefix, for example T gives T-001 (letters only)" "$_default_ticket")
fi

# Commands always install as tg-*.md, so there is no per-install command prefix. FOLDER_STEM (settled at
# the top of this script) only names the folders beside the vault (<stem>-scripts, <stem>-code ...). A re-run
# of an older install keeps the stem it saved, so its folders are not renamed; a new install uses "tollgate".

# Save answers so re-runs don't require re-entry. The prior folders go in with this first write,
# so a run that stops at a later question does not lose them.
mkdir -p "$CLAUDE_DIR" "$(dirname "$TOLLGATE_CONFIG")"
{
  echo "SAVED_NAME=\"$(_dq "$USER_NAME")\""
  echo "SAVED_TITLE=\"$(_dq "$USER_TITLE")\""
  echo "SAVED_COMPANY=\"$(_dq "$USER_COMPANY")\""
  echo "SAVED_DOMAIN=\"$(_dq "$USER_DOMAIN")\""
  echo "SAVED_FOLDER_STEM=\"$(_dq "$FOLDER_STEM")\""
  [ -z "$PRIOR_BASE" ] || echo "SAVED_BASE=\"$(_dq "$PRIOR_BASE")\""
  [ "$PRIOR_CODE_SET" = 0 ] || echo "CODE_DIR=\"$(_dq "$PRIOR_CODE")\""
  [ "${#PRIOR_VARS[@]}" = 0 ] || printf '%s\n' "${PRIOR_VARS[@]}"
} > "$TOLLGATE_CONFIG.tollgate-tmp"
mv "$TOLLGATE_CONFIG.tollgate-tmp" "$TOLLGATE_CONFIG"

# ── Step 2: Folder Setup ──────────────────────────────────────────────────────
if [ "$SIMPLE_MODE" = false ]; then
  header "Step 2: Folder Setup"
  dim "Everything lives under one base folder."
fi
echo ""

# BASE_DIR and DOTFILES_DIR were settled at the top of this script and are not changed here.
if [ "$SIMPLE_MODE" = true ]; then
  _default_vault="${DETECTED_VAULT:-${BASE_DIR}/${FOLDER_STEM}-knowledge}"
  if [ -n "$FLAG_VAULT" ]; then
    VAULT_DIR="$FLAG_VAULT"
  elif [ -n "$SAVED_VAULT" ]; then
    VAULT_DIR="$SAVED_VAULT"
  else
    echo "  Your notes will be saved to:"
    echo "    $_default_vault"
    echo ""
    read -rp "  Press Enter to use this, or type a different path: " _vault_input
    VAULT_DIR="${_vault_input:-$_default_vault}"
  fi
  # The other folders derive from the base folder; a saved code folder (blank included) wins.
  SCRIPTS_DIR="${BASE_DIR}/${FOLDER_STEM}-scripts"
  MEETINGS_DIR="${VAULT_DIR}/meetings"
  CODE_DIR="${BASE_DIR}/${FOLDER_STEM}-code"
  [ "$PRIOR_CODE_SET" = 0 ] || CODE_DIR="$PRIOR_CODE"
  DEV_DIR="${BASE_DIR}/${FOLDER_STEM}-dev"
else
  if [ -n "$FLAG_VAULT" ]; then
    VAULT_DIR="$FLAG_VAULT"
  else
    VAULT_DIR=$(ask "Notes folder (your vault)" "${DETECTED_VAULT:-${BASE_DIR}/${FOLDER_STEM}-knowledge}")
  fi
  SCRIPTS_DIR="${BASE_DIR}/${FOLDER_STEM}-scripts"
  MEETINGS_DIR="${VAULT_DIR}/meetings"
  CODE_DIR="${BASE_DIR}/${FOLDER_STEM}-code"
  DEV_DIR="${BASE_DIR}/${FOLDER_STEM}-dev"
  echo ""
  ok "Base:      $BASE_DIR"
  ok "Dotfiles:  $DOTFILES_DIR"
  ok "Knowledge: $VAULT_DIR"
  ok "Scripts:   $SCRIPTS_DIR"
  ok "Meetings:  $MEETINGS_DIR (inside knowledge)"
  ok "Code:      $CODE_DIR  (read-only source)"
  ok "Dev:       $DEV_DIR   (active checkouts)"
  echo ""
  if [ "$REPO_DIR" != "$DOTFILES_DIR" ]; then
    note "This repo is at: $REPO_DIR"
    note "Expected at:     $DOTFILES_DIR"
    note "Consider moving: mv \"$REPO_DIR\" \"$DOTFILES_DIR\""
    echo ""
  fi
fi

# The vault must be an absolute path: hooks run from other folders.
VAULT_DIR="${VAULT_DIR/#\~/$HOME}"
case "$VAULT_DIR" in /*) ;; *) VAULT_DIR="$PWD/$VAULT_DIR" ;; esac
MEETINGS_DIR="$(TOLLGATE_PATHS="${TOLLGATE_PATHS:-$TG_STATE_DIR/paths.yaml}" TOLLGATE_KNOWLEDGE="$VAULT_DIR" \
  "$REPO_DIR/scripts/core/tg_path" meetings 2>/dev/null)" || MEETINGS_DIR="${VAULT_DIR}/meetings"

# Refuse when an existing search environment is on an older Python (see the helper
# above). The vault path is final here, so the venv is located exactly. In a run that
# found an existing ~/.claude the same check already ran before any backup or wipe.
check_existing_search_python "$VAULT_DIR"

mkdir -p "$BASE_DIR" "$SCRIPTS_DIR"

# Persist the resolved base path for future re-runs
echo "SAVED_BASE=\"$(_dq "$BASE_DIR")\"" >> "$TOLLGATE_CONFIG"

# The new Tollgate variables (docs/variables.md). Answers and folder names only,
# never a secret. TOLLGATE_PATHS and TOLLGATE_CONNECTORS are empty files the
# path loader and the connector framework fill in later; they are created once
# and never overwritten.
TOLLGATE_HOME="$REPO_DIR"
TOLLGATE_PATHS="${TOLLGATE_PATHS:-$TG_STATE_DIR/paths.yaml}"
TOLLGATE_CONNECTORS="${TOLLGATE_CONNECTORS:-$TG_STATE_DIR/connectors.yaml}"
{
  echo "TOLLGATE_KNOWLEDGE=\"$(_dq "$VAULT_DIR")\""
  echo "TOLLGATE_INITIALS=\"$USER_INITIALS\""
  echo "TOLLGATE_TICKET_PREFIX=\"$TICKET_PREFIX\""
  echo "TOLLGATE_HOME=\"$(_dq "$TOLLGATE_HOME")\""
  echo "TOLLGATE_PATHS=\"$(_dq "$TOLLGATE_PATHS")\""
  echo "TOLLGATE_CONNECTORS=\"$(_dq "$TOLLGATE_CONNECTORS")\""
} >> "$TOLLGATE_CONFIG"
for _f in "$TOLLGATE_PATHS" "$TOLLGATE_CONNECTORS"; do
  mkdir -p "$(dirname "$_f")"
  [ -e "$_f" ] || : > "$_f"
done

# The library folder sits beside the vault, outside it. It holds epubs and
# documents. Its path goes into the paths file once, and is never rewritten.
LIBRARY_DIR="${BASE_DIR}/${FOLDER_STEM}-library"
mkdir -p "$LIBRARY_DIR"
if ! grep -q '^[[:space:]]*references[[:space:]]*:' "$TOLLGATE_PATHS" 2>/dev/null; then
  echo "references: $LIBRARY_DIR" >> "$TOLLGATE_PATHS"
fi

# ── Vault git setting ─────────────────────────────────────────────────────────
# How the vault is saved: none (plain files), local (a git repo, commands print the commit lines)
# or remote (same, plus a printed push line). Tollgate never runs those lines and never adds a remote.
# Default: a flag or TOLLGATE_VAULT_GIT, else the saved value, else the detected mode of an existing
# vault, else local. Unattended runs with no mode given follow the folder: no .git means none.
# The answer goes in the paths file as `vault_git: MODE`.
_vg_valid() { case "$1" in none|local|remote) return 0 ;; *) return 1 ;; esac; }
_vg_saved=$(sed -n 's/^[[:space:]]*vault_git[[:space:]]*:[[:space:]]*//p' "$TOLLGATE_PATHS" 2>/dev/null | head -n 1 | sed 's/[[:space:]]*#.*$//; s/[[:space:]]*$//' | tr 'A-Z' 'a-z')
_vg_valid "$_vg_saved" || _vg_saved=""
_vg_detected=""
if [ -d "$VAULT_DIR" ]; then
  if [ -e "$VAULT_DIR/.git" ]; then
    if [ -n "$(git -C "$VAULT_DIR" remote 2>/dev/null)" ]; then _vg_detected="remote"; else _vg_detected="local"; fi
  else
    _vg_detected="none"
  fi
fi
_vg_default="${_vg_saved:-${_vg_detected:-local}}"
if [ -n "$VAULT_GIT_EXPLICIT" ]; then
  VAULT_GIT="$VAULT_GIT_EXPLICIT"
elif [ "$SIMPLE_MODE" = true ] && [ "$TOLLGATE_NONINTERACTIVE" != "1" ]; then
  VAULT_GIT="$_vg_default"
else
  while :; do
    _vg_answer=$(ask "How should your vault be saved? none / local / remote" "$_vg_default")
    VAULT_GIT=$(printf '%s' "$_vg_answer" | tr 'A-Z' 'a-z')
    _vg_valid "$VAULT_GIT" && break
    echo "  Please answer none, local or remote." >&2
    [ "$TOLLGATE_NONINTERACTIVE" = "1" ] && { VAULT_GIT="$_vg_default"; break; }
  done
  # Unattended with no mode given: follow the folder. A vault without .git (or no vault yet) is none,
  # so the setting never claims git the folder does not have.
  if [ "$TOLLGATE_NONINTERACTIVE" = "1" ] && [ "$VAULT_GIT" != "none" ] && [ ! -e "$VAULT_DIR/.git" ]; then
    VAULT_GIT="none"
  fi
fi
_vg_tmp="$TOLLGATE_PATHS.tmp.$$"
{ grep -v '^[[:space:]]*vault_git[[:space:]]*:' "$TOLLGATE_PATHS" 2>/dev/null || true; echo "vault_git: $VAULT_GIT"; } > "$_vg_tmp"
mv "$_vg_tmp" "$TOLLGATE_PATHS"
VAULT_GIT_INIT_DONE=0
if [ "$VAULT_GIT" != "none" ] && [ ! -e "$VAULT_DIR/.git" ]; then
  _vg_init="y"
  if [ -z "$VAULT_GIT_EXPLICIT" ] && [ "$TOLLGATE_NONINTERACTIVE" = "1" ]; then _vg_init="n"; fi
  if [ "$_vg_init" = "y" ] && [ -z "$VAULT_GIT_EXPLICIT" ] && [ "$SIMPLE_MODE" = false ]; then
    _vg_init=$(ask "Your vault is not a git repo yet. Run git init on it? (y/n)" "y")
  fi
  case "$_vg_init" in
    y|Y|yes|YES|Yes)
      mkdir -p "$VAULT_DIR"
      if git init -q "$VAULT_DIR" >/dev/null 2>&1; then
        VAULT_GIT_INIT_DONE=1
        ok "Vault is now a git repo: $VAULT_DIR"
      else
        note "Could not run git init on $VAULT_DIR. Run it yourself when git is available."
      fi ;;
    *) note "Vault left without git. Run: git -C \"$VAULT_DIR\" init" ;;
  esac
fi
if [ "$VAULT_GIT" = "remote" ]; then
  note "Add your remote yourself: git -C \"$VAULT_DIR\" remote add origin <your-url>. Tollgate never adds one or pushes."
fi
ok "Vault git setting: $VAULT_GIT"

# ── Step 3: Create Folder Structure ──────────────────────────────────────────
if [ "$SIMPLE_MODE" = false ]; then
  header "Step 3: Creating Folders"
  echo ""
fi

# The folder list comes from scripts/core/paths.py, the one table of vault folder names.
if ! _layout_out=$(TOLLGATE_KNOWLEDGE="$VAULT_DIR" TOLLGATE_PATHS="$TOLLGATE_PATHS" \
      python3 "$REPO_DIR/scripts/core/paths.py" dirs 2>&1) || [ -z "$_layout_out" ]; then
  echo "  Could not read the vault folder list from scripts/core/paths.py (needs python3 3.12+)." >&2
  echo "  ${_layout_out:-no output}" >&2
  exit 1
fi

mkdir -p "$VAULT_DIR"
while IFS= read -r dir; do
  [ -n "$dir" ] || continue
  mkdir -p "$VAULT_DIR/$dir"
  [ "$SIMPLE_MODE" = false ] && ok "$dir"
done <<< "$_layout_out"
[ "$SIMPLE_MODE" = true ] && ok "Notes folder ready: $VAULT_DIR"

mkdir -p "$DEV_DIR"
[ -z "$CODE_DIR" ] || mkdir -p "$CODE_DIR"

# Advanced only: optional scripts git tracking and read-only repo sync
if [ "$SIMPLE_MODE" = false ]; then
  echo ""
  echo "  ${FOLDER_STEM}-scripts/ — your personal reusable scripts folder"
  dim "  Optional: back this up with git so your scripts are version controlled and recoverable."
  SCRIPTS_GIT=""
  read -rp "  Track scripts with git? [y/N]: " SCRIPTS_GIT
  echo ""
  if [[ "$SCRIPTS_GIT" =~ ^[Yy]$ ]]; then
    if ! command -v git &>/dev/null; then
      note "git not found: skipping scripts git tracking. Install git and run install.sh --advanced."
    elif [ ! -d "$SCRIPTS_DIR/.git" ]; then
      git -C "$SCRIPTS_DIR" init
      ok "Git initialized in ${FOLDER_STEM}-scripts"
    else
      ok "Git already initialized in ${FOLDER_STEM}-scripts"
    fi
    cat > "$SCRIPTS_DIR/.gitignore" << 'GITIGNORE'
__pycache__/
*.pyc
*.pyo
.env
*.log
.DS_Store
*.credentials
*.key
GITIGNORE
    ok "Created .gitignore for scripts"
    dim "  Paste the GitHub repo URL where your scripts should be pushed (e.g. https://github.com/you/my-scripts)."
    dim "  This is for YOUR scripts repo — not a company repo you read from."
    SCRIPTS_REMOTE=$(ask "  GitHub repo URL for scripts (Enter to skip)" "")
    if [ -n "$SCRIPTS_REMOTE" ]; then
      if git -C "$SCRIPTS_DIR" remote get-url origin &>/dev/null; then
        git -C "$SCRIPTS_DIR" remote set-url origin "$SCRIPTS_REMOTE"
      else
        git -C "$SCRIPTS_DIR" remote add origin "$SCRIPTS_REMOTE"
      fi
      ok "Remote set: $SCRIPTS_REMOTE"
    fi
  else
    ok "Scripts folder created (no git tracking)"
  fi

  echo ""
  echo "  Code repo directories (read-only source + active dev)"
  echo ""
  info "  ${FOLDER_STEM}-code/  →  read-only mirror. Claude reads your company repos here"
  info "                            for design validation. You never edit files here."
  info "  ${FOLDER_STEM}-dev/   →  your active working checkouts. All feature branch"
  info "                            work happens here."
  echo ""
  echo "  Which company repos do you want mirrored into ${FOLDER_STEM}-code/ (read-only)?"
  dim "  These are repos you need Claude to read for context — e.g. your data platform repo."
  dim "  Enter full GitHub clone URLs, one per line. Press Enter on a blank line when done."
  echo ""
  SYNC_REPOS=()
  while true; do
    read -rp "  Repo URL (or Enter to finish): " _repo_url
    [ -z "$_repo_url" ] && break   # an empty answer, also at the end of input, finishes the list
    SYNC_REPOS+=("$_repo_url")
  done
  if [ "${#SYNC_REPOS[@]}" -gt 0 ]; then
    if ! command -v git &>/dev/null; then
      note "git not found: skipping repo clone. Install git and run install.sh --advanced."
    fi
    echo ""
    note "Cloning repos into ${CODE_DIR}..."
    for _url in "${SYNC_REPOS[@]}"; do
      _repo_name=$(basename "$_url" .git)
      if [ -d "${CODE_DIR}/${_repo_name}/.git" ]; then
        git -C "${CODE_DIR}/${_repo_name}" pull --quiet
        ok "Updated: $_repo_name"
      else
        git clone --quiet "$_url" "${CODE_DIR}/${_repo_name}"
        ok "Cloned: $_repo_name"
      fi
    done
  else
    note "No repos cloned. Add later: git clone <url> ${CODE_DIR}/<repo-name>"
  fi
fi

# ── Step 4: Install Claude Code Config ───────────────────────────────────────
if [ "$SIMPLE_MODE" = false ]; then
  header "Step 4: Installing Claude Code Config"
  echo ""
fi

# Claude Code names a project folder after its path with every character that is not a letter or
# digit turned into "-" (so "/", "." and "_" all become "-").
_project_slug() { printf '%s' "$1" | sed 's|[^A-Za-z0-9]|-|g'; }

mkdir -p "$CLAUDE_DIR"

# Global settings (hooks, permissions, env) are merged near the end of the
# install, once every path including CODE_DIR is known. See "Merge settings".

# Memory lives in $STATE_ROOT/memory. Claude's project folders for the code folder and for the notes
# folder both link to it, so a memory saved from either place lands in the same folder. This runs only
# once the state copy is verified (the layout marker exists). A real folder where a link goes is moved
# whole into the backup folder first, and its backup is never pruned.
MEMORY_DIR="$STATE_ROOT/memory"
if [ -f "$LAYOUT_FILE" ]; then
  mkdir -p "$MEMORY_DIR"
  if [ ! -e "$MEMORY_DIR/MEMORY.md" ] && [ ! -L "$MEMORY_DIR/MEMORY.md" ]; then
    cp "$REPO_DIR/templates/MEMORY.md" "$MEMORY_DIR/MEMORY.md" || note "Could not copy the memory index template into $MEMORY_DIR."
  fi
  for _memory_target in "$CLAUDE_DIR/projects/$(_project_slug "$DOTFILES_DIR")/memory" \
                        "$CLAUDE_DIR/projects/$(_project_slug "$VAULT_DIR")/memory"; do
    mkdir -p "$(dirname "$_memory_target")"
    # A real folder here was not a migration source (for example a vault chosen after migration).
    # Its notes join the shared memory first, and the folder is linked only when that copy verified.
    if [ -d "$_memory_target" ] && [ ! -L "$_memory_target" ] && \
       ! python3 "$REPO_DIR/installer/migrate_state.py" merge-memory --state-root "$STATE_ROOT" \
           --src "$_memory_target" >/dev/null; then
      note "Memory in $_memory_target could not be copied into $MEMORY_DIR. Left in place, not linked."
      continue
    fi
    symlink "$MEMORY_DIR" "$_memory_target"
  done
else
  note "Memory was not linked: the state copy has no layout marker. Run $REPO_DIR/install.sh again."
fi

# Escape user-supplied strings before embedding in sed replacement positions.
# & means "matched text" in sed replacements; | closes our delimiter; \ is the escape char.
USER_NAME_ESC=$(_sed_escape "$USER_NAME")
USER_TITLE_ESC=$(_sed_escape "$USER_TITLE")
USER_COMPANY_ESC=$(_sed_escape "$USER_COMPANY")
USER_DOMAIN_ESC=$(_sed_escape "$USER_DOMAIN")
TOLLGATE_HOME_ESC=$(_sed_escape "$TOLLGATE_HOME")

# Placeholders from before the fixed tg- names (a guard only: shipped files no longer use them).
_LEGACY_SED=(-e "s|{prefix}-|tg-|g" -e "s|{PREFIX_UPPER}_|TOLLGATE_|g" -e "s|{SKILL_PREFIX}|tg|g")

# Install commands as shipped: commands/tg-*.md go to ~/.claude/commands/ under the same name.
# The manifest records the SHA-256 of each file written (command_hashes). The record is trusted only
# while the mark ".tollgate-fingerprints" is in the manifest's commands list: an older installer rewrites
# that list and drops the mark, which voids the record. On a rerun a skill is kept, and named, when it is
# a link or when it changed since Tollgate wrote it; --replace-commands replaces a changed one after a
# backup. A skill with no usable record is replaced as before (backup first). Before a skill is written
# its new fingerprint is saved (with the fingerprint of the file now on disk), so a run that stops at any
# point leaves every skill matching the record. A link is never written and never moved.
mkdir -p "$CLAUDE_DIR/commands" "$TG_STATE_DIR"
INSTALLED_COMMANDS=()
_CMD_HASHES="$(python3 "$REPO_DIR/installer/manifest.py" get-hashes --manifest "$MANIFEST" 2>/dev/null)" || _CMD_HASHES=""
# _cmd_has_entry NAME: 0 when the trusted record holds NAME.
_cmd_has_entry() { printf '%s\n' "$_CMD_HASHES" | awk -F '\t' -v n="$1" '$1 == n { f = 1 } END { exit !f }'; }
# _cmd_hash_ok NAME SHA: 0 when SHA is one of the fingerprints recorded for NAME.
_cmd_hash_ok() { [ -n "$2" ] && printf '%s\n' "$_CMD_HASHES" | awk -F '\t' -v n="$1" -v h="$2" '$1 == n && $2 == h { f = 1 } END { exit !f }'; }
_NEW_CMD_HASHES=()
for src_file in "$REPO_DIR/commands/"*.md; do
  dest_name=$(basename "$src_file")
  dest="$CLAUDE_DIR/commands/$dest_name"
  _tmp="$CLAUDE_DIR/commands/.$dest_name.tollgate-tmp"
  sed \
    "${_LEGACY_SED[@]}" \
    -e "s|{NAME}|${USER_NAME_ESC}|g" \
    -e "s|{COMPANY}|${USER_COMPANY_ESC}|g" \
    -e "s|[\$]TOLLGATE_HOME/|${TOLLGATE_HOME_ESC}/|g" \
    "$src_file" > "$_tmp"
  if [ -L "$dest" ]; then
    rm -f "$_tmp"
    note "Kept $dest_name: it is a link to your own file. Remove the link to take the shipped version."
    INSTALLED_COMMANDS+=("$dest_name")
    continue
  fi
  _new="$(_sha256 "$_tmp")" || _new=""
  if [ -f "$dest" ] && cmp -s "$_tmp" "$dest"; then
    rm -f "$_tmp"
    [ -z "$_new" ] || _NEW_CMD_HASHES+=("$dest_name=$_new")
    INSTALLED_COMMANDS+=("$dest_name")
    [ "$SIMPLE_MODE" = false ] && ok "Installed: $dest_name"
    continue
  fi
  _cur=""
  [ ! -f "$dest" ] || _cur="$(_sha256 "$dest")" || _cur=""
  if _cmd_has_entry "$dest_name"; then
    _pair="$dest_name=$_new"
    if [ ! -f "$dest" ]; then :
    elif _cmd_hash_ok "$dest_name" "$_cur"; then _pair="$dest_name=$_new,$_cur"
    elif [ "$REPLACE_COMMANDS" != 1 ]; then
      rm -f "$_tmp"
      note "Kept $dest_name: you changed it since Tollgate wrote it. Add --replace-commands to replace it (a backup is made first)."
      INSTALLED_COMMANDS+=("$dest_name")
      continue
    fi
    if [ -z "$_new" ] || ! python3 "$REPO_DIR/installer/manifest.py" stage-hashes --manifest "$MANIFEST" "$_pair"; then
      rm -f "$_tmp"
      note "Could not save the record for $dest_name, so it was not updated. Run the installer again."
      INSTALLED_COMMANDS+=("$dest_name")
      continue
    fi
  fi
  install_rendered "$_tmp" "$dest"
  [ -z "$_new" ] || _NEW_CMD_HASHES+=("$dest_name=$_new")
  INSTALLED_COMMANDS+=("$dest_name")
  [ "$SIMPLE_MODE" = false ] && ok "Installed: $dest_name"
done
# Record what was installed. Command files recorded earlier that this version no longer ships
# (dropped, or installed under an older prefixed or unprefixed name) are moved to a backup folder.
# Only names the manifest lists are ever removed; a command file of the user's own is never touched.
python3 "$REPO_DIR/installer/manifest.py" sync-commands --manifest "$MANIFEST" \
  --commands-dir "$CLAUDE_DIR/commands" \
  --backup-dir "$TG_STATE_DIR/removed/removed.$(date +%Y%m%d%H%M%S)" \
  --version "$TOLLGATE_VERSION" ${INSTALLED_COMMANDS[@]+"${INSTALLED_COMMANDS[@]}"}
if [ ${#_NEW_CMD_HASHES[@]} -gt 0 ]; then
  python3 "$REPO_DIR/installer/manifest.py" set-hashes --manifest "$MANIFEST" ${_NEW_CMD_HASHES[@]+"${_NEW_CMD_HASHES[@]}"} \
    || note "Could not record skill fingerprints. A skill with no record is replaced, after a backup, on the next upgrade."
fi
[ "$SIMPLE_MODE" = true ] && ok "Commands installed"

# Cursor rules — each rule is independently toggled
# Disabled rules are stored as .mdc.disabled so users can re-enable without re-running install.sh
if [ -d "$REPO_DIR/cursor-rules" ]; then
  CURSOR_RULES_DEST="$VAULT_DIR/.cursor/rules"
  CURSOR_RULES_DISABLED="$VAULT_DIR/.cursor/rules-disabled"
  mkdir -p "$CURSOR_RULES_DEST" "$CURSOR_RULES_DISABLED"

  _apply_cursor_rule() {
    local src_file="$1" dest="$2"
    # Rendered beside the target, then moved in. An existing different file is backed up first.
    sed \
      "${_LEGACY_SED[@]}" \
      -e "s|\[YOUR NAME\]|${USER_NAME_ESC}|g" \
      -e "s|\[YOUR TITLE\]|${USER_TITLE_ESC}|g" \
      -e "s|\[YOUR COMPANY\]|${USER_COMPANY_ESC}|g" \
      -e "s|Health AI\. PHI/PII rules apply at all times, no exceptions\.|${USER_DOMAIN_ESC}. PHI/PII rules apply at all times, no exceptions.|g" \
      "$src_file" > "$dest.tollgate-tmp"
    install_rendered "$dest.tollgate-tmp" "$dest"
  }

  # A rule is off when it is only in rules-disabled/. A copy in rules/ means it is on.
  _rule_is_off() { [ ! -e "$CURSOR_RULES_DEST/$1" ] && [ -e "$CURSOR_RULES_DISABLED/$1" ]; }

  # Turning off an active rule moves it; a different copy already in rules-disabled/ is kept as .bak.
  _disable_cursor_rule() {
    local on="$CURSOR_RULES_DEST/$1" off="$CURSOR_RULES_DISABLED/$1"
    [ -e "$on" ] || return 0
    if [ -e "$off" ] && ! cmp -s "$on" "$off"; then mv "$off" "$off.bak.$(date +%Y%m%d%H%M%S)"; fi
    mv "$on" "$off"
  }

  if [ "$SIMPLE_MODE" = true ]; then
    # Short setup: no question. A rule that is off stays off; every other rule is on.
    for src_file in "$REPO_DIR/cursor-rules/"*.mdc; do
      [ -f "$src_file" ] || continue
      base=$(basename "$src_file")
      if _rule_is_off "$base"; then
        _apply_cursor_rule "$src_file" "$CURSOR_RULES_DISABLED/$base"
      else
        _apply_cursor_rule "$src_file" "$CURSOR_RULES_DEST/$base"
      fi
    done
    ok "Cursor rules installed (rules you turned off stay off)"
  else
    echo ""
    echo "  Cursor rules — choose which to enable"
    dim "  Rules that are off are saved to rules-disabled/ and can be moved back any time."
    echo ""

    _RULE_CHOICES=()
    for src_file in "$REPO_DIR/cursor-rules/"*.mdc; do
      [ -f "$src_file" ] || continue
      base=$(basename "$src_file" .mdc)
      # Extract description from frontmatter
      _desc=$(grep -m1 "^description:" "$src_file" 2>/dev/null | sed 's/^description: *//' | tr -d '"' || echo "$base")
      printf "  Enable %-22s %s\n" "$base" "$_desc"
      if _rule_is_off "$base.mdc"; then _rule_default="n"; _rule_hint="y/N"
      else _rule_default="y"; _rule_hint="Y/n"; fi
      read -rp "  [$_rule_hint]: " _rule_yn
      _rule_yn="${_rule_yn:-$_rule_default}"
      _RULE_CHOICES+=("$(basename "$src_file"):${_rule_yn}")
    done

    echo ""
    for _entry in "${_RULE_CHOICES[@]}"; do
      _rfile="${_entry%%:*}"
      _yn="${_entry##*:}"
      src_file="$REPO_DIR/cursor-rules/$_rfile"
      if [[ "$_yn" =~ ^[Yy] ]]; then
        _apply_cursor_rule "$src_file" "$CURSOR_RULES_DEST/$_rfile"
        ok "Cursor rule enabled:  $_rfile"
      else
        _disable_cursor_rule "$_rfile"
        _apply_cursor_rule "$src_file" "$CURSOR_RULES_DISABLED/$_rfile"
        note "Cursor rule disabled: $_rfile  (saved to rules-disabled/)"
      fi
    done
    dim "  To toggle later: move .mdc files between .cursor/rules/ and .cursor/rules-disabled/"
  fi
fi

# Custom skills from a migration are already in ~/.claude/commands, which is never wiped in
# migrate mode. They are left exactly where they are: nothing is copied into this repo, and they are
# not in the manifest, so an update or --uninstall never removes them.
if [ "$INSTALL_MODE" = "migrate" ] && [ "${#CUSTOM_SKILLS[@]}" -gt 0 ]; then
  for _cf in "${CUSTOM_SKILLS[@]}"; do
    ok "Kept custom skill: $(basename "$_cf")"
  done
fi

# Your own memory is never copied into this repo. If a memory folder already existed where a link
# now goes, it was moved whole into $BACKUP_ROOT/files by the link step above.

WORKSPACE_FILE="$BASE_DIR/${FOLDER_STEM}.code-workspace"

# ── Step 5: Write CLAUDE.md ───────────────────────────────────────────────────

CLAUDE_DEST="$CLAUDE_MD"

CODE_DIR_ESC=$(_sed_escape "$CODE_DIR")
DEV_DIR_ESC=$(_sed_escape "$DEV_DIR")
VAULT_DIR_ESC=$(_sed_escape "$VAULT_DIR")
SCRIPTS_DIR_ESC=$(_sed_escape "$SCRIPTS_DIR")
MEETINGS_DIR_ESC=$(_sed_escape "$MEETINGS_DIR")
DOTFILES_DIR_ESC=$(_sed_escape "$DOTFILES_DIR")
WORKSPACE_FILE_ESC=$(_sed_escape "$WORKSPACE_FILE")
if [ "$CLAUDE_MD_KEEP" = 1 ]; then
  ok "Profile kept as it is: $CLAUDE_DEST (add --replace-claude-md to replace it)"
else
  sed \
  -e "s|\[YOUR NAME\]|${USER_NAME_ESC}|g" \
  -e "s|\[YOUR TITLE\]|${USER_TITLE_ESC}|g" \
  -e "s|\[YOUR COMPANY\]|${USER_COMPANY_ESC}|g" \
  -e "s|Health AI\. PHI/PII rules apply at all times, no exceptions\.|${USER_DOMAIN_ESC}. PHI/PII rules apply at all times, no exceptions.|g" \
  "${_LEGACY_SED[@]}" \
  -e "s|{CODE_DIR}|${CODE_DIR_ESC}|g" \
  -e "s|{DEV_DIR}|${DEV_DIR_ESC}|g" \
  -e "s|{VAULT_DIR}|${VAULT_DIR_ESC}|g" \
  -e "s|{SCRIPTS_DIR}|${SCRIPTS_DIR_ESC}|g" \
  -e "s|{MEETINGS_DIR}|${MEETINGS_DIR_ESC}|g" \
  -e "s|{DOTFILES_DIR}|${DOTFILES_DIR_ESC}|g" \
  -e "s|{WORKSPACE_FILE}|${WORKSPACE_FILE_ESC}|g" \
  "$REPO_DIR/CLAUDE.md" > "$CLAUDE_DEST.tollgate-tmp"
  preserve_foreign_claude_md
  if ! install_rendered "$CLAUDE_DEST.tollgate-tmp" "$CLAUDE_DEST"; then
    [ -z "$CLAUDE_MD_KEPT" ] || mv "$CLAUDE_MD_KEPT" "$CLAUDE_DEST"
    echo "  Could not write $CLAUDE_DEST. Your earlier file is in place." >&2
    exit 1
  fi
  record_claude_md_hash

  ok "Profile written for $USER_NAME"
fi

# Optional: read-only code reference directory for path guard hook
# In simple mode, CODE_DIR is already set to the auto-derived path from Step 2.
# In advanced mode, the user can override with any path.
# With a saved value: Enter keeps it, "none" clears it, an existing folder replaces it.
choose_saved_code_dir() {
  local answer=""
  echo "  Saved value: ${PRIOR_CODE:-none}"
  read -rp "  Code reference directory [Enter to keep, none to clear]: " answer
  CODE_DIR="$PRIOR_CODE"
  if [ "$answer" = "none" ]; then
    CODE_DIR=""
  elif [ -n "$answer" ] && [ -d "$answer" ]; then
    CODE_DIR="$answer"
  elif [ -n "$answer" ]; then
    note "Directory not found: $answer. Keeping the saved value."
  fi
  if [ -n "$CODE_DIR" ] && [ ! -d "$CODE_DIR" ]; then
    note "The saved directory does not exist: $CODE_DIR. It is kept, so the guard stays."
  fi
}

if [ "$SIMPLE_MODE" = false ]; then
  echo ""
  note "Code reference directory (optional):"
  dim "  A read-only directory Claude should never write to (e.g. a local mirror of your repos at latest main)."
  dim "  The path guard hook blocks any write to this path. Leave blank to skip."
  if [ "$PRIOR_CODE_SET" = 1 ]; then
    choose_saved_code_dir
  else
    CODE_DIR=""
    read -rp "  Code reference directory [blank to skip]: " _code_dir_input
    CODE_DIR="${_code_dir_input:-}"
    if [ -n "$CODE_DIR" ] && [ ! -d "$CODE_DIR" ]; then
      note "Directory not found: skipping code reference guard."
      CODE_DIR=""
    fi
  fi
fi
echo "CODE_DIR=\"$(_dq "${CODE_DIR:-}")\"" >> "$TOLLGATE_CONFIG"
# Keep one line per name (the last one), so a rerun with the same answers writes the same file.
awk -F= '{ key[NR] = $1; line[NR] = $0; last[$1] = NR } END { for (i = 1; i <= NR; i++) if (last[key[i]] == i) print line[i] }' \
  "$TOLLGATE_CONFIG" > "$TOLLGATE_CONFIG.tollgate-tmp"
mv "$TOLLGATE_CONFIG.tollgate-tmp" "$TOLLGATE_CONFIG"

# ── Step 6: Service Connections ───────────────────────────────────────────────
ATLASSIAN_METHOD="skip"
SLACK_METHOD="skip"
NOTION_METHOD="skip"

ATLASSIAN_URL=""
ATLASSIAN_USERNAME=""
ATLASSIAN_API_TOKEN=""
SLACK_BOT_TOKEN=""
SLACK_TEAM_ID=""
NOTION_TOKEN=""

if [ "$SIMPLE_MODE" = false ]; then
  header "Step 6: Service Connections"
  echo ""
  dim "For each service, choose browser sign-in, paste an API key, or skip."

  # ── Jira + Confluence ─────────────────────────────────────────────────────────
  echo ""
  echo "  ── Jira and Confluence ──"
  dim "  Browser sign-in: no key needed."
  dim "  API key: create one at id.atlassian.com/manage-profile/security/api-tokens"

  choose_connection "Jira and Confluence" "yes"
  ATLASSIAN_METHOD="$CONNECTION_CHOICE"

  if [ "$ATLASSIAN_METHOD" = "api" ]; then
    echo ""
    ATLASSIAN_URL=$(ask "  Your Atlassian URL (e.g. https://yourcompany.atlassian.net)" "")
    ATLASSIAN_USERNAME=$(ask "  Your Atlassian login email" "$GIT_EMAIL")
    ATLASSIAN_API_TOKEN=$(ask_secret "  API key (from id.atlassian.com/manage-profile/security/api-tokens)" "atlassian-api-token")
    echo ""
    cred_store "atlassian-url"       "$ATLASSIAN_URL"
    cred_store "atlassian-username"  "$ATLASSIAN_USERNAME"
    cred_store "atlassian-api-token" "$ATLASSIAN_API_TOKEN"
  elif [ "$ATLASSIAN_METHOD" = "mcp" ]; then
    ok "Jira and Confluence: a login page will open the first time Claude needs them."
  else
    note "Jira and Confluence: skipped. Add later with install.sh --advanced."
  fi

  # ── Notion ────────────────────────────────────────────────────────────────────
  echo ""
  echo "  ── Notion ──"
  dim "  Browser sign-in: no key needed."
  dim "  API key: create one at notion.so/my-integrations"

  choose_connection "Notion" "yes"
  NOTION_METHOD="$CONNECTION_CHOICE"

  if [ "$NOTION_METHOD" = "api" ]; then
    echo ""
    NOTION_TOKEN=$(ask_secret "  Notion integration key (from notion.so/my-integrations, starts with secret_)" "notion-token")
    echo ""
    cred_store "notion-token" "$NOTION_TOKEN"
  elif [ "$NOTION_METHOD" = "mcp" ]; then
    ok "Notion: a login page will open the first time Claude needs it."
  else
    note "Notion: skipped. Add later with install.sh --advanced."
  fi

  # ── Slack ─────────────────────────────────────────────────────────────────────
  echo ""
  echo "  ── Slack ──"
  dim "  Requires a bot token (xoxb-...) from your Slack workspace admin."
  dim "  Note: the npm package is unsupported (no longer supported), kept for now. No browser sign-in option."
  dim "  Admin guide: api.slack.com/apps"

  choose_connection "Slack" "no"
  SLACK_METHOD="$CONNECTION_CHOICE"

  if [ "$SLACK_METHOD" = "api" ]; then
    echo ""
    SLACK_BOT_TOKEN=$(ask_secret "  Slack Bot Token (starts with xoxb-)" "slack-bot-token")
    SLACK_TEAM_ID=$(ask          "  Slack Team ID (the T... code from your Slack URL)" "")
    echo ""
    cred_store "slack-bot-token" "$SLACK_BOT_TOKEN"
    cred_store "slack-team-id"   "$SLACK_TEAM_ID"
  else
    note "Slack: skipped. Add later with install.sh --advanced."
  fi
fi

# ── Credentials loader ────────────────────────────────────────────────────────
if [ "$SIMPLE_MODE" = false ]; then
  header "Step 7: Credentials Loader"
  echo ""
fi

cat > "$CREDS_SCRIPT" << 'CREDS'
#!/usr/bin/env bash
# credentials.sh — Cross-platform credential loader.
# Reads tokens from the OS credential store and exports as env vars.
# Sourced by the shell profile and by MCP server launch commands.
# Never edit manually. Run install.sh --advanced to add or rotate tokens.

_OS="$(uname -s)"
_KC="tollgate"

_kv() {
  local key="${_KC}-$1"
  case "$_OS" in
    Darwin)
      security find-generic-password -a "$USER" -s "$key" -w 2>/dev/null || true
      ;;
    Linux)
      if command -v secret-tool &>/dev/null; then
        secret-tool lookup service "$key" account "$USER" 2>/dev/null || true
      fi
      ;;
    MINGW*|CYGWIN*|MSYS*)
      powershell -Command \
        "(Get-StoredCredential -Target '${key}').GetNetworkCredential().Password" \
        2>/dev/null || true
      ;;
  esac
}

_ATL_URL="$(_kv atlassian-url)"
_ATL_USER="$(_kv atlassian-username)"
_ATL_TOKEN="$(_kv atlassian-api-token)"
_SLACK_BOT="$(_kv slack-bot-token)"
_SLACK_TEAM="$(_kv slack-team-id)"
_NOTION="$(_kv notion-token)"

[ -n "$_ATL_URL" ]    && export JIRA_URL="$_ATL_URL" CONFLUENCE_URL="${_ATL_URL}/wiki"
[ -n "$_ATL_USER" ]   && export JIRA_USERNAME="$_ATL_USER" CONFLUENCE_USERNAME="$_ATL_USER" ATLASSIAN_USERNAME="$_ATL_USER"
[ -n "$_ATL_TOKEN" ]  && export JIRA_API_TOKEN="$_ATL_TOKEN" CONFLUENCE_API_TOKEN="$_ATL_TOKEN" ATLASSIAN_API_TOKEN="$_ATL_TOKEN"
[ -n "$_SLACK_BOT" ]  && export SLACK_BOT_TOKEN="$_SLACK_BOT"
[ -n "$_SLACK_TEAM" ] && export SLACK_TEAM_ID="$_SLACK_TEAM"
[ -n "$_NOTION" ]     && export NOTION_API_KEY="$_NOTION" NOTION_API_TOKEN="$_NOTION"

unset _ATL_URL _ATL_USER _ATL_TOKEN _SLACK_BOT _SLACK_TEAM _NOTION _OS _KC
CREDS

chmod +x "$CREDS_SCRIPT"
[ "$SIMPLE_MODE" = true ] || ok "Credentials configured (tokens stored in your system keychain, not in files)"

# ── MCP Server Config ─────────────────────────────────────────────────────────
if [ "$SIMPLE_MODE" = false ]; then
  header "Step 8: MCP Server Config"
  echo ""
fi

# Register servers with the Claude Code CLI at user scope so they apply in
# every workspace. Browser sign-in uses Claude Code's native HTTP transport
# (OAuth on first use, no Node needed). API-key servers run through npx.
NOTION_MCP_URL="https://mcp.notion.com/mcp"
CREDS_SOURCE="source \"$(_dq "$CREDS_SCRIPT")\" 2>/dev/null"
# npx packages are pinned to exact versions on purpose: an unpinned name would run
# whatever was last published, with the stored keys in its environment. To bump one,
# pick a release at least 14 days old (npm view <pkg> time --json), edit the version
# here, and re-run tests/installer/run.sh. -y only skips the install prompt.
MCP_REMOTE_PKG="mcp-remote@0.16.5"
NOTION_MCP_PKG="@notionhq/notion-mcp-server@2.6.1"
SLACK_MCP_PKG="@modelcontextprotocol/server-slack@2025.4.25"

_mcp_register() {
  local name="$1"; shift
  claude mcp remove --scope user "$name" >/dev/null 2>&1 || true
  if claude mcp add --scope user "$name" "$@" >/dev/null 2>&1; then
    ok "Connected $name (all workspaces)"
  else
    note "Could not register $name. Run later: claude mcp add --scope user $name $*"
  fi
}

_mcp_register_npx() {
  local name="$1" package="$2"
  if ! command -v npx >/dev/null 2>&1; then
    note "$name needs Node.js (npx not found). Install Node, then run install.sh --advanced."
    return
  fi
  _mcp_register "$name" -- /bin/bash -c "${CREDS_SOURCE}; exec npx -y ${package}"
}

if [ "$SIMPLE_MODE" = true ]; then
  :   # Short setup: no service is added and existing registrations are not touched.
elif ! command -v claude >/dev/null 2>&1; then
  note "Claude Code CLI not found, so services were not connected."
  note "Install Claude Code, then run install.sh --advanced to connect Jira, Notion, and Slack."
else
  case "$ATLASSIAN_METHOD" in
    mcp) _mcp_register atlassian --transport http "$ATLASSIAN_MCP_URL" ;;
    api) _mcp_register_npx atlassian "${MCP_REMOTE_PKG} ${ATLASSIAN_MCP_URL}" ;;
  esac
  case "$NOTION_METHOD" in
    mcp) _mcp_register notion --transport http "$NOTION_MCP_URL" ;;
    api) _mcp_register_npx notion "$NOTION_MCP_PKG" ;;
  esac
  [ "$SLACK_METHOD" = "api" ] && _mcp_register_npx slack "$SLACK_MCP_PKG"
  ok "Service connections saved"
fi

# A connector an earlier install registered runs the old credentials loader (~/.claude/credentials.sh). It is
# registered again so it runs the new one. Only these three names, and only when their registration names the
# old loader; any other registration is left alone. All modes.
if command -v claude >/dev/null 2>&1; then
  for _conn in atlassian notion slack; do
    case "$(claude mcp get "$_conn" 2>/dev/null || true)" in
      *.claude/credentials.sh*)
        case "$_conn" in
          atlassian) _conn_pkg="${MCP_REMOTE_PKG} ${ATLASSIAN_MCP_URL}" ;;
          notion)    _conn_pkg="$NOTION_MCP_PKG" ;;
          slack)     _conn_pkg="$SLACK_MCP_PKG" ;;
        esac
        _mcp_register_npx "$_conn" "$_conn_pkg" ;;
    esac
  done
fi

# ── Shell Profile ─────────────────────────────────────────────────────────────
if [ "$SIMPLE_MODE" = false ]; then
  header "Step 9: Shell Profile"
  echo ""
fi

# Pick the file the user's login shell actually reads. zsh ignores ~/.profile,
# and macOS Terminal starts bash as a login shell, which reads ~/.bash_profile.
case "$(basename "${SHELL:-}")" in
  zsh)  SHELL_PROFILE="$HOME/.zshrc" ;;
  bash) if [ "$(uname)" = "Darwin" ]; then SHELL_PROFILE="$HOME/.bash_profile"
        else SHELL_PROFILE="$HOME/.bashrc"; fi ;;
  *)    SHELL_PROFILE="$HOME/.profile" ;;
esac

# The block starts with "# Tollgate (" so blocks written by older installs, which read
# "# Tollgate (prefix: xx)", are still found, replaced and removed. The new marker has no prefix.
ENV_BLOCK="# Tollgate (managed block)
export TOLLGATE_MEETINGS=\"$(_dq "${MEETINGS_DIR}")\"
export TOLLGATE_SCRIPTS=\"$(_dq "${SCRIPTS_DIR}")\"
export TOLLGATE_KNOWLEDGE=\"$(_dq "${VAULT_DIR}")\"
export CLAUDE_DOTFILES=\"$(_dq "${REPO_DIR}")\"
export TOLLGATE_CODE_DIR=\"$(_dq "${CODE_DIR:-}")\"
export TOLLGATE_INITIALS=\"${USER_INITIALS}\"
export TOLLGATE_TICKET_PREFIX=\"${TICKET_PREFIX}\"
export TOLLGATE_HOME=\"$(_dq "${TOLLGATE_HOME}")\"
export TOLLGATE_PATHS=\"$(_dq "${TOLLGATE_PATHS}")\"
export TOLLGATE_CONNECTORS=\"$(_dq "${TOLLGATE_CONNECTORS}")\"
export TOLLGATE_STATE_DIR=\"$(_dq "${STATE_ROOT}")\"
[ -f \"$(_dq "$CREDS_SCRIPT")\" ] && source \"$(_dq "$CREDS_SCRIPT")\""

# Replace any earlier Tollgate block (here or in a profile an older install
# chose) so re-runs pick up moved paths instead of keeping stale values.
_strip_tollgate_block() {
  [ -f "$1" ] || return 0
  grep -q "^# Tollgate (" "$1" || return 0
  mkdir -p "$BACKUP_ROOT/files"
  cp "$1" "$(_bak_prefix "$1").bak.$(date +%Y%m%d%H%M%S)"
  prune_bak "$1"
  sed -i.tollgate-tmp '/^# Tollgate (/,/credentials\.sh/d' "$1" && rm -f "$1.tollgate-tmp"
}
_block_in() { sed -n '/^# Tollgate (/,/credentials\.sh/p' "$1" 2>/dev/null; }
_block_elsewhere=0
for _profile in "$HOME/.zshrc" "$HOME/.bash_profile" "$HOME/.bashrc" "$HOME/.profile"; do
  [ "$_profile" != "$SHELL_PROFILE" ] && [ -f "$_profile" ] \
    && grep -q "^# Tollgate (" "$_profile" && _block_elsewhere=1
done
if [ "$_block_elsewhere" = 0 ] && [ -f "$SHELL_PROFILE" ] \
   && [ "$(_block_in "$SHELL_PROFILE")" = "$ENV_BLOCK" ]; then
  ok "Shell profile already up to date: $SHELL_PROFILE"
else
  for _profile in "$HOME/.zshrc" "$HOME/.bash_profile" "$HOME/.bashrc" "$HOME/.profile"; do
    _strip_tollgate_block "$_profile"
  done
  touch "$SHELL_PROFILE"
  printf '\n%s\n' "$ENV_BLOCK" >> "$SHELL_PROFILE"
  ok "Shell profile updated: $SHELL_PROFILE"
fi

# ── Python environment, vault search index and nightly job ────────────────────
# One function holds the search steps so a later change can swap them out in one place.
SEARCH_PYTHON=""   # the venv python, set when a venv exists; passed to settings as TOLLGATE_PYTHON

# The venv lives where scripts/core/setup_venv.sh puts it: <state folder>/venv.
_venv_dir() {
  local state
  state="$(TOLLGATE_PATHS="$TOLLGATE_PATHS" TOLLGATE_KNOWLEDGE="$VAULT_DIR" \
    "$REPO_DIR/scripts/core/tg_path" state 2>/dev/null)" || return 1
  printf '%s/venv' "$state"
}

# Offer the local embedding model (better search than the built-in embedder). Default yes when asked.
# Non-interactive runs skip it unless TOLLGATE_DOWNLOAD_MODEL=1, so automated runs never use the network.
# TOLLGATE_DOWNLOAD_MODEL=0 always skips. A failure prints one line and the install goes on with the
# built-in embedder, which needs no download.
offer_local_model() {
  local venv_py="$1" _want="" _model_input=""
  case "${TOLLGATE_DOWNLOAD_MODEL:-}" in
    0) dim "  Local embedding model: skipped (TOLLGATE_DOWNLOAD_MODEL=0). Using the built-in embedder."; return 0 ;;
    1) _want=yes ;;
  esac
  if [ -z "$_want" ]; then
    if [ "$TOLLGATE_NONINTERACTIVE" = "1" ]; then
      dim "  Local embedding model: skipped (non-interactive). Using the built-in embedder."
      return 0
    fi
    echo ""
    echo "  ── Local search model (optional) ──"
    echo "  Installs sentence-transformers and downloads an embedding model once (needs the network,"
    echo "  several hundred MB). Search is more accurate with it. Without it, a built-in embedder is used."
    read -rp "  Install the local model now? [Y/n]: " _model_input || true
    case "${_model_input:-y}" in [Nn]*) dim "  Using the built-in embedder."; return 0 ;; esac
  fi
  note "Installing sentence-transformers and downloading the model (this may take several minutes)..."
  if "$venv_py" -m pip install --quiet sentence-transformers \
     && "$venv_py" "$REPO_DIR/scripts/search/download_model.py" --yes-download; then
    ok "Local embedding model ready"
  else
    note "Could not install or download the local model. Continuing with the built-in embedder."
    dim "  Retry later: $venv_py $REPO_DIR/scripts/search/download_model.py --yes-download"
  fi
}

build_search_index() {
  local venv_dir venv_py
  if ! command -v python3 &>/dev/null; then
    note "Python 3 not found - skipping vault search setup. Install Python 3.12+ and run install.sh --with-venv."
    return 0
  fi
  note "Creating the Python environment and installing scripts/requirements.txt (this may take a minute)..."
  if ! TOLLGATE_PATHS="$TOLLGATE_PATHS" TOLLGATE_KNOWLEDGE="$VAULT_DIR" \
       bash "$REPO_DIR/scripts/core/setup_venv.sh"; then
    note "Could not set up the Python environment - skipping vault search."
    note "Fix Python and run install.sh --with-venv to add it later."
    return 0
  fi
  venv_dir="$(_venv_dir)" || { note "Could not find the venv folder - skipping vault search."; return 0; }
  venv_py="$venv_dir/bin/python3"
  SEARCH_PYTHON="$venv_py"
  ok "Search dependencies installed"
  if [ "$OLD_VENV_HAS_MODEL_LIB" = 1 ]; then
    note "Installing sentence-transformers (your earlier search environment had it). The model files were copied; none is downloaded."
    "$venv_py" -m pip install --quiet sentence-transformers \
      || note "Could not install sentence-transformers. Retry: $venv_py -m pip install sentence-transformers"
  else
    offer_local_model "$venv_py"
  fi
  echo ""
  note "Building search index..."
  dim "  Index: $(TOLLGATE_PATHS="$TOLLGATE_PATHS" TOLLGATE_KNOWLEDGE="$VAULT_DIR" "$REPO_DIR/scripts/core/tg_path" index 2>/dev/null || echo "the index folder from your paths file")"
  echo ""
  TOLLGATE_PATHS="$TOLLGATE_PATHS" TOLLGATE_KNOWLEDGE="$VAULT_DIR" TOLLGATE_PYTHON="$venv_py" \
    bash "$REPO_DIR/scripts/search/rebuild.sh" \
    && ok "Search index built - Claude will search your notes automatically" \
    || note "Index build failed - fix Python, then run install.sh --with-venv to retry."
}

# An earlier install had a search environment (its own venv, or TOLLGATE_PYTHON in settings.json). When the
# new state folder has none yet, one is built, in every mode. --skip-venv still wins. When the old venv had
# sentence-transformers, the new one installs it too; the model files were copied, so nothing is downloaded.
_old_venv_py="$HOME/.tollgate/state/venv/bin/python3"
OLD_SEARCH_ENV=0
OLD_VENV_HAS_MODEL_LIB=0
if [ ! -x "$STATE_ROOT/venv/bin/python3" ]; then
  if [ -x "$_old_venv_py" ]; then
    OLD_SEARCH_ENV=1
    "$_old_venv_py" -I -c 'import sentence_transformers' >/dev/null 2>&1 && OLD_VENV_HAS_MODEL_LIB=1
  fi
  if [ "$OLD_SEARCH_ENV" = 0 ] && [ -f "$CLAUDE_DIR/settings.json" ] \
     && [ -n "$(python3 -I -c 'import json, sys
try:
    value = json.load(open(sys.argv[1])).get("env", {}).get("TOLLGATE_PYTHON", "")
except (OSError, ValueError, AttributeError):
    value = ""
print(value if isinstance(value, str) else "")' "$CLAUDE_DIR/settings.json" 2>/dev/null || true)" ]; then
    OLD_SEARCH_ENV=1
  fi
fi

DO_RAG=false
if [ "$SKIP_VENV" = 1 ]; then
  DO_RAG=false
elif [ "$WITH_VENV" = 1 ]; then
  DO_RAG=true
elif [ "$OLD_SEARCH_ENV" = 1 ]; then
  DO_RAG=true
elif [ "$SIMPLE_MODE" = true ]; then
  DO_RAG=false   # short setup: no question; --with-venv builds it
else
  header "Step 10: Vault Search Index"
  echo ""
  dim "Creates the Python environment (scripts/requirements.txt) and builds the initial index."
  dim "Re-running is safe: only changed files are re-indexed. Skip with --skip-venv."
  echo ""
  DO_RAG=true
fi

if [ "$DO_RAG" = true ]; then
  build_search_index
fi
# A venv from an earlier run is reused even when this run skipped the step.
if [ -z "$SEARCH_PYTHON" ] && _existing_venv="$(_venv_dir)" && [ -x "$_existing_venv/bin/python3" ]; then
  SEARCH_PYTHON="$_existing_venv/bin/python3"
fi

# Nightly index job (macOS launchd). Never loaded without a yes or --with-cron.
setup_nightly_job() {
  if [ "$OS" != "Darwin" ]; then
    note "Nightly job: scheduling is macOS only. Skipped."
    return 0
  fi
  if ( export TOLLGATE_HOME="$TOLLGATE_HOME" TOLLGATE_PATHS="$TOLLGATE_PATHS" TOLLGATE_KNOWLEDGE="$VAULT_DIR" \
         TOLLGATE_STATE_DIR="$STATE_ROOT"
       [ -z "$SEARCH_PYTHON" ] || export TOLLGATE_PYTHON="$SEARCH_PYTHON"
       python3 "$REPO_DIR/scripts/cron/setup_cron.py" --home "$HOME" --job nightly-index \
         --yes-install-job --launcher "${TOLLGATE_CRON_LAUNCHER:-launchctl}" ); then
    python3 "$REPO_DIR/installer/manifest.py" set-list --manifest "$MANIFEST" --key cron nightly-index
    ok "Nightly search-index job scheduled (2:00 AM)"
  else
    note "Could not schedule the nightly job. Run later: python3 $REPO_DIR/scripts/cron/setup_cron.py --home \"\$HOME\" --job nightly-index --yes-install-job"
  fi
}

DO_CRON=false
if [ "$WITH_CRON" = 1 ]; then
  DO_CRON=true
elif [ "$OS" = "Darwin" ] && [ "$SIMPLE_MODE" = false ]; then
  echo ""
  echo "  ── Nightly search update (optional) ──"
  echo "  Rebuilds your notes index every night at 2:00 AM, so search stays current."
  read -rp "  Schedule it now? [y/N]: " _cron_input || true
  [[ "${_cron_input:-n}" =~ ^[Yy]$ ]] && DO_CRON=true
fi
# The job itself is set up after the settings merge below, so it carries the final environment.

echo ""
if [ "$SIMPLE_MODE" = false ]; then
  note "Pre-commit secret protection hook:"
  dim "  Run in each repo: cp \"$REPO_DIR/hooks/pre-commit-secrets\" <repo>/.git/hooks/pre-commit && chmod +x <repo>/.git/hooks/pre-commit"
  echo ""
fi

# ════════════════════════════════════════════════════════════════════════════
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  You're all set."
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""
printf "  %-20s %s\n" "Name:"    "$USER_NAME"
printf "  %-20s %s\n" "Company:" "$USER_COMPANY"
printf "  %-20s %s\n" "Notes:"   "$VAULT_DIR"
printf "  %-20s %s\n" "Vault git:" "$VAULT_GIT"
echo ""
_conn_label() {
  case "$1" in
    mcp)  echo "Connected (browser sign-in)";;
    api)  echo "Connected (API key)";;
    skip) echo "Not connected: add with install.sh --advanced";;
    *)    echo "$1";;
  esac
}
if [ "$SIMPLE_MODE" = true ]; then
  echo "  Services: not changed. Add Jira: $REPO_DIR/install.sh --add jira. Other services: $REPO_DIR/install.sh --advanced"
else
  printf "  %-20s %s\n" "Jira / Confluence:" "$(_conn_label "$ATLASSIAN_METHOD")"
  printf "  %-20s %s\n" "Notion:"            "$(_conn_label "$NOTION_METHOD")"
  printf "  %-20s %s\n" "Slack:"             "$(_conn_label "$SLACK_METHOD")$([ "$SLACK_METHOD" = api ] && echo " (unsupported npm package, kept for now)")"
fi
echo ""

[ "$ATLASSIAN_METHOD" = "mcp" ] && note "Jira: a login page will open the first time Claude accesses Jira."
[ "$NOTION_METHOD"   = "mcp" ] && note "Notion: a login page will open the first time Claude accesses Notion."

# ── VS Code workspace file ────────────────────────────────────────────────────
cat > "$WORKSPACE_FILE.tollgate-tmp" << WORKSPACE
{
  "folders": [
    {
      "name": "${FOLDER_STEM}-knowledge (notes & vault)",
      "path": "${VAULT_DIR}"
    },
    {
      "name": "${FOLDER_STEM}-dotfiles (skills & config)",
      "path": "${REPO_DIR}"
    },
    {
      "name": "${FOLDER_STEM}-scripts (your scripts)",
      "path": "${SCRIPTS_DIR}"
    }
  ],
  "settings": {
    "files.exclude": {
      "**/__pycache__": true
    }
  }
}
WORKSPACE
install_rendered "$WORKSPACE_FILE.tollgate-tmp" "$WORKSPACE_FILE"
ok "VS Code workspace file (optional): $WORKSPACE_FILE"

# ── Merge settings ────────────────────────────────────────────────────────────
# Global settings carry the hooks, so they fire in every workspace, not only
# inside this repo. Paths are baked in as absolute values because Claude Code
# does not expand env vars in permission rules. The env block covers editors
# launched from the Dock, which do not load the shell profile.
# Merged, not overwritten: the user's own hooks, permissions, env, and other
# keys are kept (installer/merge_settings.py documents the rules).
chmod +x "$REPO_DIR"/hooks/*.py "$REPO_DIR"/hooks/*.sh 2>/dev/null || true
# The merge script makes the settings backup itself (settings.json.bak.<time>),
# only when the merge would change the file. Undo with: ./install.sh --restore-settings
_merge_extra=()
[ -z "$SEARCH_PYTHON" ] || _merge_extra=(--set "TOLLGATE_PYTHON=$SEARCH_PYTHON")
python3 "$REPO_DIR/installer/merge_settings.py" --backup --manifest "$MANIFEST" \
  ${_merge_extra[@]+"${_merge_extra[@]}"} \
  --set "TOLLGATE_INITIALS=$USER_INITIALS" \
  --set "TOLLGATE_TICKET_PREFIX=$TICKET_PREFIX" \
  --set "TOLLGATE_HOME=$TOLLGATE_HOME" \
  --set "TOLLGATE_PATHS=$TOLLGATE_PATHS" \
  --set "TOLLGATE_CONNECTORS=$TOLLGATE_CONNECTORS" \
  --set "TOLLGATE_STATE_DIR=$STATE_ROOT" \
  --backup-dir "$BACKUP_ROOT/files" \
  "$REPO_DIR/settings.json" "$CLAUDE_DIR/settings.json" \
  "$REPO_DIR" "$VAULT_DIR" "$SCRIPTS_DIR" "${CODE_DIR:-}"
ok "Settings merged (hooks active globally, your own settings kept)"

# The nightly job is set up again in every mode when the manifest records it, so its launcher file
# points at this code folder and this state folder (an earlier install's file named the old ones).
_cron_listed="$(python3 "$REPO_DIR/installer/manifest.py" get-list --manifest "$MANIFEST" --key cron 2>/dev/null || true)"
case "
$_cron_listed
" in
  *"
nightly-index
"*) DO_CRON=true ;;
esac
if [ "$DO_CRON" = true ]; then
  setup_nightly_job
fi

# Record which Tollgate version is installed (written only when it changes).
mkdir -p "$TG_STATE_DIR"
if [ "$(cat "$INSTALLED_VERSION_FILE" 2>/dev/null || true)" != "$TOLLGATE_VERSION" ]; then
  printf '%s\n' "$TOLLGATE_VERSION" > "$INSTALLED_VERSION_FILE"
fi

# ── Verify Claude Code hooks ──────────────────────────────────────────────────
# Hooks are defined in settings.json and merged globally above. Confirm
# every referenced hook exists and is executable; a missing PHI or secrets hook
# fails silently at runtime, so surface it here instead.
_hook_missing=$(python3 - "$CLAUDE_DIR/settings.json" <<'PYTHON'
import json, os, shlex, sys
settings = json.load(open(sys.argv[1]))
for groups in settings.get('hooks', {}).values():
    for group in groups:
        for hook in group.get('hooks', []):
            path = shlex.split(hook['command'])[0]
            if not os.access(path, os.X_OK):
                print(path)
PYTHON
)
if [ -z "$_hook_missing" ]; then
  ok "Claude Code hooks active in all workspaces"
  dim "  Hook paths point at ${REPO_DIR} — re-run install.sh after moving this directory"
else
  while IFS= read -r _hook; do note "Hook missing or not executable: $_hook"; done <<< "$_hook_missing"
  note "Some hooks will not run. PHI and secrets scanning may be off until fixed."
fi

# ── Old places that are now safe to delete ───────────────────────────────────
# Nothing here is deleted. Each place is listed only when it still exists and its content was copied
# into the state folder (the layout marker proves the copy was checked). A model folder is listed only
# when its copy is in the state folder.
_model_folder() {   # a model name -> its folder name in the Hugging Face cache
  case "$1" in
    */*) printf 'models--%s' "${1//\//--}" ;;
    *)   printf 'models--sentence-transformers--%s' "$1" ;;
  esac
}
_old_places=()
if [ -f "$LAYOUT_FILE" ]; then
  [ -z "${TOLLGATE_HANDOFF_FROM:-}" ] || [ ! -d "$TOLLGATE_HANDOFF_FROM" ] || [ "$TOLLGATE_HANDOFF_FROM" = "$REPO_DIR" ] \
    || [ -e "$TOLLGATE_HANDOFF_FROM/.git" ] \
    || { [ -d "$TOLLGATE_HANDOFF_FROM/memory" ] && [ ! -L "$TOLLGATE_HANDOFF_FROM/memory" ] \
         && [ "${_handoff_mem_copied:-}" != "$TOLLGATE_HANDOFF_FROM" ]; } \
    || _old_places+=("$TOLLGATE_HANDOFF_FROM")
  for _old in "$HOME/.tollgate" "$CLAUDE_DIR/tollgate" "$CLAUDE_DIR/tollgate-config" "$CLAUDE_DIR/credentials.sh"; do
    # The old search environment is not copied, so ~/.tollgate is listed only once a new one exists.
    [ "$_old" != "$HOME/.tollgate" ] || [ -x "$STATE_ROOT/venv/bin/python3" ] || [ ! -x "$_old/state/venv/bin/python3" ] \
      || continue
    [ ! -e "$_old" ] || _old_places+=("$_old")
  done
  for _old_model in "$EMBED_MODEL" "$RERANK_MODEL"; do
    _old_folder="$(_model_folder "$_old_model")"
    [ ! -d "$HOME/.cache/huggingface/hub/$_old_folder" ] || [ ! -d "$STATE_ROOT/cache/models/$_old_folder" ] \
      || _old_places+=("$HOME/.cache/huggingface/hub/$_old_folder")
  done
fi
if [ "${#_old_places[@]}" -gt 0 ]; then
  echo ""
  echo "  Old places that are now safe to delete (nothing was deleted; their content is in $STATE_ROOT):"
  for _old in "${_old_places[@]}"; do
    echo "    $_old"
  done
fi

echo ""
echo "  What to do next:"
echo ""
echo "    1.  Open a new terminal"
echo "        (or run:  source $SHELL_PROFILE)"
echo ""
echo "    2.  Run:  claude"
echo ""
echo "    3.  In Claude Code, type:  /tg-start"
echo ""
echo "  VS Code is optional. To use it: File → Open Workspace from File → $(basename "$WORKSPACE_FILE")"
echo ""
if [ "$SIMPLE_MODE" = true ]; then
  echo "  To change any setting:"
  echo "    $REPO_DIR/install.sh --advanced"
  echo ""
else
  echo "  To re-index after adding notes:"
  echo "    TOLLGATE_PYTHON=\"${SEARCH_PYTHON:-python3}\" bash $REPO_DIR/scripts/search/rebuild.sh"
  echo ""
  echo "  To rotate or add tokens at any time:  $REPO_DIR/install.sh --advanced"
  echo "  Worked example:  docs/walkthrough.md"
  echo ""
  echo "  If you move the Tollgate directory:"
  echo "    Re-run: ./install.sh  (updates hook paths automatically)"
  echo ""
fi
