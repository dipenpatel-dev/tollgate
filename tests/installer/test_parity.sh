#!/usr/bin/env bash
# File: test_parity.sh
# Author: Dipen Patel (dipenpatel-dev)
# Date:
# Scope: install a base tree (a checkout of main) and this tree into two throwaway homes with the same
#        answers, then compare hooks, permissions and env of the merged settings.json as JSON.
# Ticket: TG-4
# Usage: TOLLGATE_BASE_REPO=/path/to/main-checkout bash tests/installer/test_parity.sh
# ChangeLog:
#   Created.

set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=/dev/null
source "$HERE/helpers.sh"
BASE_REPO="${TOLLGATE_BASE_REPO:-}"
clean_inherited_env
if [ -z "$BASE_REPO" ] || [ ! -f "$BASE_REPO/install.sh" ]; then
    echo "FAIL : TOLLGATE_BASE_REPO must name a checkout of main (it holds install.sh)" >&2
    exit 1
fi
TOLLGATE_DIR="$(cd "$HERE/../.." && pwd)"
WORK="$(mktemp -d)"
trap 'chmod -R u+rwx "$WORK" 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME="$WORK/suite-home" PYTHONDONTWRITEBYTECODE=1 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1
mkdir -p "$HOME"

copy_tree() { mkdir -p "$2"; tar -C "$1" --exclude=.git --exclude=__pycache__ -cf - . | tar -C "$2" -xf -; }
copy_tree "$BASE_REPO" "$WORK/base-repo"
copy_tree "$TOLLGATE_DIR" "$WORK/branch-repo"

FLAGS=(--non-interactive --name "Ada Tester" --initials at --ticket-prefix tk)

# The old advanced install: answers for main's questions, with the user's own code folder.
# Order: ready, advanced, name, title, company, industry, base folder, scripts git, repo URL,
# two Cursor rules, code folder, Jira, Notion, Slack.
# The repo argument holds main's code at the path the update will run from.
seed_old_advanced() {
    local h="$1"
    mkdir -p "$h/own-code"
    printf '%s\n' "" "y" "Ada Tester" "" "Example Co" "" "" "n" "" "" "" "$h/own-code" "s" "s" "s" > "$h/../answers"
    INSTALL_REPO="$2" INSTALL_STDIN="$h/../answers" run_install "$h" \
        --initials at --ticket-prefix tk --vault "$h/vault" --vault-git none --skip-venv
}

# run_side SIDE CASE -> installs into a fresh home and writes WORK/CASE.SIDE.json (paths replaced).
run_side() {
    local side="$1" case_name="$2" h repo extra=()
    h="$(new_world "$case_name-$side")"
    repo="$WORK/$case_name-$side/repo"
    copy_tree "$WORK/base-repo" "$repo"
    case "$case_name" in
        user-entries) seed_user_settings "$h" ;;
        old-advanced)
            seed_old_advanced "$h" "$repo" || { echo "seed failed:" >&2; tail -20 "$h/../last.out" >&2; return 1; } ;;
    esac
    # As after a git pull: the same path now holds this side's code.
    rm -rf "$repo"; copy_tree "$WORK/$side-repo" "$repo"
    if [ "$case_name" = old-advanced ] && grep -q -- '--replace-claude-md' "$repo/install.sh"; then
        extra=(--replace-claude-md)
    fi
    INSTALL_REPO="$repo" run_install "$h" "${FLAGS[@]}" --vault "$h/vault" ${extra[@]+"${extra[@]}"} \
        || { echo "$side install failed:" >&2; tail -20 "$h/../last.out" >&2; return 1; }
    if [ -e "$h/bin/forbidden.log" ]; then echo "node, npm, npx or code was called" >&2; return 1; fi
    python3 -I - "$h/.claude/settings.json" "$h" "$repo" > "$WORK/$case_name.$side.json" <<'PY'
import json, sys
settings = json.load(open(sys.argv[1]))
picked = {k: settings.get(k) for k in ("hooks", "permissions", "env")}
env = picked["env"] or {}
# TG-5 (reviewed): the installer runs from a fixed code folder, not from the folder it was started in, and keeps its
# config in <state>/config instead of ~/.claude/tollgate. Those two places are written as <REPO> and
# <HOME>/.claude/tollgate, the names the base side uses, and the new TOLLGATE_STATE_DIR variable is left out.
code, state = env.get("TOLLGATE_HOME", ""), env.pop("TOLLGATE_STATE_DIR", "")
text = json.dumps(picked, indent=1, sort_keys=True)
if state and code:
    text = text.replace(state + "/config", sys.argv[2] + "/.claude/tollgate").replace(code, sys.argv[3])
print(text.replace(sys.argv[3], "<REPO>").replace(sys.argv[2], "<HOME>"))
PY
}

# compare CASE -> exit 0 when equal, or when the only difference is a reviewed one listed here.
compare() {
    python3 -I - "$1" "$WORK/$1.base.json" "$WORK/$1.branch.json" <<'PY'
import difflib, json, sys
case, base_text, branch_text = sys.argv[1], open(sys.argv[2]).read(), open(sys.argv[3]).read()
# Reviewed differences: (case, text in the base result, text in the branch result, reason).
REVIEWED = [
    ("old-advanced", "<HOME>/Developer/ada-tester/tollgate-code", "<HOME>/own-code",
     "main's simple rerun replaces the saved code folder with a derived one, which moves the code folder "
     "guard. TG-4 keeps the saved folder (spec REQ-10, VS-03a)."),
]
if json.loads(base_text) == json.loads(branch_text):
    print("PASS : %s: hooks, permissions and env are identical" % case)
    raise SystemExit(0)
rewritten, used = base_text, []
for where, old, new, reason in REVIEWED:
    if where == case and old in rewritten:
        rewritten, used = rewritten.replace(old, new), used + [reason]
if used and json.loads(rewritten) == json.loads(branch_text):
    print("PASS : %s: identical apart from reviewed differences" % case)
    for reason in used:
        print("       reviewed: %s" % reason)
    raise SystemExit(0)
print("FAIL : %s: unreviewed difference" % case)
sys.stdout.writelines(difflib.unified_diff(rewritten.splitlines(True), branch_text.splitlines(True), "base", "branch"))
raise SystemExit(1)
PY
}

status=0
for c in empty user-entries old-advanced; do
    if run_side base "$c" && run_side branch "$c"; then
        compare "$c" || status=1
    else
        echo "FAIL : $c: an install failed"; status=1
    fi
done
exit $status
