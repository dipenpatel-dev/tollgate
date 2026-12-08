#!/usr/bin/env bash
# Throwaway-home helper for the installer tests (sourced by test_ins.sh).
# Self-contained: it does not use any other test harness in this repo.
#
# Every install runs in a home folder made with mktemp, under a user name that is
# not the real one, against a COPY of the repo. The real ~/.claude, the real shell
# profile, the real keychain and the real repo are never touched.

# Optional: INSTALL_REPO (run another repo copy), RUN_PATH (replace PATH inside the run).
# Needs from the caller: WORK (a mktemp -d folder), TOLLGATE_DIR (repo root).

FAKE_USER="tg_tester_$$"

# Drop every inherited CLAUDE* and TOLLGATE_* variable, so no run can reach the real setup.
# Names are read from the shell itself and no value is printed. Call it before setting TOLLGATE_DIR.
clean_inherited_env() {
    local _v
    for _v in $(compgen -v | grep -E '^(CLAUDE|TOLLGATE_)' || true); do unset "$_v" 2>/dev/null || true; done
    unset CODE_DIR SAVED_BASE BASH_ENV ZDOTDIR XDG_CONFIG_HOME XDG_STATE_HOME XDG_DATA_HOME XDG_CACHE_HOME
}

# make_stubs HOME: stand-ins in HOME/bin, which goes first on PATH. Each one logs its arguments.
# security, secret-tool and launchctl succeed and do nothing. claude only reports a version.
# id reports no full name (id -F), so the short setup has no default name to use.
# node, npm, npx and code fail, so any call to them is visible.
make_stubs() {
    local h="$1" t
    mkdir -p "$h/bin"
    printf '#!/bin/sh\necho "$@" >> "%s/security.log"\n' "$h" > "$h/bin/security"
    for t in secret-tool launchctl; do
        printf '#!/bin/sh\necho "$@" >> "%s/bin/%s.log"\n' "$h" "$t" > "$h/bin/$t"
    done
    printf '#!/bin/sh\necho "$@" >> "%s/bin/claude.log"\n[ "$1" = "--version" ] && echo "99.0.0 (Claude Code)"\nexit 0\n' "$h" > "$h/bin/claude"
    # id: the account's full name (id -F) is blank unless a test writes its own stub, so a run never reads the real one.
    printf '#!/bin/sh\n[ "$1" = "-F" ] && exit 0\nexec /usr/bin/id "$@"\n' > "$h/bin/id"
    for t in node npm npx code; do
        printf '#!/bin/sh\necho "%s $*" >> "%s/bin/forbidden.log"\nexit 97\n' "$t" "$h" > "$h/bin/$t"
    done
    chmod +x "$h/bin/security" "$h/bin/secret-tool" "$h/bin/launchctl" "$h/bin/claude" \
        "$h/bin/node" "$h/bin/npm" "$h/bin/npx" "$h/bin/code" "$h/bin/id"
}

# One private copy of the repo per run. The installer writes a few files into the
# repo it runs from (memory folder, custom commands), so tests never run in the real one.
make_repo_copy() {
    local dest="$WORK/repo"
    [ -d "$dest" ] && return 0
    mkdir -p "$dest"
    tar -C "$TOLLGATE_DIR" --exclude=.git --exclude=__pycache__ -cf - . | tar -C "$dest" -xf -
}

# clone_repo NAME -> prints the path of another private copy of the repo (for tests that change the repo).
clone_repo() {
    local dest="$WORK/$1"
    mkdir -p "$dest"
    tar -C "$TOLLGATE_DIR" --exclude=.git --exclude=__pycache__ -cf - . | tar -C "$dest" -xf -
    echo "$dest"
}

# new_world NAME -> prints the home folder, with the stub commands made, so a stray
# keychain, scheduler, Claude or Node call can never reach the real one.
new_world() {
    local h="$WORK/$1/home"
    make_stubs "$h"
    echo "$h"
}

# run_install HOME [installer args...]; stdin comes from $INSTALL_STDIN (default: closed).
# RUN_CODE_DIR, when set (blank included), is passed in as TOLLGATE_CODE_DIR.
# RUN_SHELL sets the login shell (default /bin/zsh). INSTALL_TRACE=1 traces the installer and the copy it starts from the fixed code folder (SHELLOPTS=xtrace).
# Output goes to HOME/../last.out. Returns the installer exit code.
run_install() {
    local h="$1"; shift
    local out="$h/../last.out"
    (
        unset TOLLGATE_CONFIG TOLLGATE_PATHS TOLLGATE_CONNECTORS TOLLGATE_KNOWLEDGE TOLLGATE_INITIALS \
              TOLLGATE_TICKET_PREFIX TOLLGATE_HOME TOLLGATE_NONINTERACTIVE TOLLGATE_CODE_DIR \
              TOLLGATE_SKILL_PREFIX CLAUDE_DOTFILES
        [ -z "${RUN_CODE_DIR+x}" ] || export TOLLGATE_CODE_DIR="$RUN_CODE_DIR"
        export HOME="$h" USER="$FAKE_USER" LOGNAME="$FAKE_USER" SHELL="${RUN_SHELL:-/bin/zsh}"
        export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 PYTHONDONTWRITEBYTECODE=1
        export PATH="${RUN_PATH:-$h/bin:$PATH}"
        # The installer starts itself again from the fixed code folder, which drops a bash -x flag, so the
        # trace is switched on through SHELLOPTS, which every bash it starts inherits.
        cd "$h" || exit 99
        if [ -n "${INSTALL_STDIN:-}" ]; then
            /usr/bin/env ${INSTALL_TRACE:+SHELLOPTS=xtrace} bash "${INSTALL_REPO:-$WORK/repo}/install.sh" "$@" < "$INSTALL_STDIN"
        else
            /usr/bin/env ${INSTALL_TRACE:+SHELLOPTS=xtrace} bash "${INSTALL_REPO:-$WORK/repo}/install.sh" "$@" < /dev/null
        fi
    ) > "$out" 2>&1
}

# code_home HOME / state_home HOME -> the fixed code folder and the state folder a run in HOME uses
# (the default base is HOME/Developer/<login>, and run_install sets the login to FAKE_USER).
code_home() { echo "$1/Developer/$FAKE_USER/tollgate-dotfiles"; }
state_home() { echo "$1/Developer/$FAKE_USER/tollgate-state"; }

# bak_prefix HOME PATH -> where the installer keeps backups of PATH, without ".bak.<time>":
# <state>/backups/files/<path below HOME, or below / when outside HOME, with / as __>.
bak_prefix() {
    local h="$1" p="$2" rel
    case "$p" in "$h"/*) rel="${p#"$h"/}" ;; *) rel="${p#/}" ;; esac
    echo "$(state_home "$h")/backups/files/${rel//\//__}"
}

# snapshot HOME -> sorted "path checksum" lines for every file, leaving out the
# backup copies the installer makes on purpose (settings.json.bak.*, profile .bak.*, the full
# copies in <state>/backups/claude and the kept code copies in <state>/backups/code). Used to prove a second run changes nothing else.
snapshot() {
    local h="$1"
    ( cd "$h" && find . -type f \
        -not -path './.claude.backup.*' -not -path '*/backups/claude/*' -not -path '*/backups/code/*' \
        -not -name '*.bak.*' -not -name 'security.log' \
        -not -path './bin/*' | sort | while IFS= read -r f; do
            printf '%s %s\n' "$f" "$(cksum < "$f")"
        done )
}

# Compare JSON files by value, not by spacing. Prints "true" or "false".
json_equal() {
    python3 -I - "$1" "$2" <<'PY'
import json, sys
a = json.load(open(sys.argv[1])); b = json.load(open(sys.argv[2]))
print("true" if a == b else "false")
PY
}

# Replace the throwaway home path in a file with <HOME> so two homes can be compared.
normalise() {
    python3 -I - "$1" "$2" <<'PY'
import sys
print(open(sys.argv[2]).read().replace(sys.argv[1], "<HOME>"), end="")
PY
}

# Write the user's own settings used by INS-03 and INS-05.
seed_user_settings() {
    mkdir -p "$1/.claude"
    cat > "$1/.claude/settings.json" <<'JSON'
{
  "model": "my-model",
  "env": {"MY_OWN_VAR": "keep-me"},
  "enabledPlugins": {"my-plugin@somewhere": true},
  "statusLine": {"type": "command", "command": "echo my-status"},
  "permissions": {"allow": ["Bash(echo my-allowed)"], "deny": ["Read(./my-secret-file)"]},
  "hooks": {
    "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "python3 /home/me/my-own-hook.py"}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "/home/me/stop.sh"}]}]
  }
}
JSON
}

# user_settings_survive SETTINGS_FILE -> "true" when every seeded user key is still there.
user_settings_survive() {
    python3 -I - "$1" <<'PY'
import json, sys
s = json.load(open(sys.argv[1]))
cmds = [h["command"] for g in s["hooks"].get("UserPromptSubmit", []) for h in g["hooks"]]
stop = [h["command"] for g in s["hooks"].get("Stop", []) for h in g["hooks"]]
ok = (s.get("model") == "my-model"
      and s["env"].get("MY_OWN_VAR") == "keep-me"
      and s.get("enabledPlugins") == {"my-plugin@somewhere": True}
      and s.get("statusLine") == {"type": "command", "command": "echo my-status"}
      and "Bash(echo my-allowed)" in s["permissions"]["allow"]
      and "Read(./my-secret-file)" in s["permissions"]["deny"]
      and "python3 /home/me/my-own-hook.py" in cmds
      and stop == ["/home/me/stop.sh"])
print("true" if ok else "false")
PY
}
