#!/usr/bin/env bash
# File: test_docs.sh
# Author: Dipen Patel (dipenpatel-dev)
# Date:
# Scope: check that README.md, docs/prerequisites.md and docs/setup.md agree with install.sh and
#        commands/. Reads files only; the one program it runs is `install.sh --help`, in a throwaway home.
# Ticket: TG-4
# Usage: bash tests/installer/test_docs.sh
# ChangeLog:
#   Created.

set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
README="$ROOT/README.md"
PREREQ="$ROOT/docs/prerequisites.md"
SETUP="$ROOT/docs/setup.md"
PAGES=("$README" "$PREREQ" "$SETUP")
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
fails=0

# check NAME PROBLEMS -> pass when PROBLEMS is empty.
check() {
    if [ -z "$2" ]; then
        echo "PASS : $1"
    else
        echo "FAIL : $1: $2"
        fails=$((fails + 1))
    fi
}

# missing FILE TEXT... -> prints each TEXT the file does not hold.
missing() {
    local file="$1" text
    shift
    for text in "$@"; do
        grep -qF -- "$text" "$file" || printf '[%s] ' "$text"
    done
}

HELP="$(env -i HOME="$WORK" PATH="$PATH" /bin/bash "$ROOT/install.sh" --help)" \
    || { echo "FAIL : install.sh --help did not run" >&2; exit 1; }

check "no /start command in the three pages or install.sh" \
    "$(grep -nE '(^|[^A-Za-z0-9_./}-])/start([^A-Za-z0-9_/-]|$)' "${PAGES[@]}" "$ROOT/install.sh" | cut -c1-120)"

check "setup.md names the six add-on flags" \
    "$(missing "$SETUP" --advanced '--add jira' --replace-claude-md --replace-commands --with-venv --with-cron)"

check "setup.md holds the optional Claude check" \
    "$(missing "$SETUP" '## Check with Claude before installing (optional)' 'not a guarantee' \
        'Do not run the installer or any repo script' 'Do not open credential files')"

# Flags shown after install.sh (up to the end of the code span or cell), and in flag table rows.
shown="$( { grep -ohE 'install\.sh[ \t][^`|{}]*' "${PAGES[@]}"; grep -ohE '^\| `--[^|]*' "${PAGES[@]}"; } \
    | grep -oE -- '--[a-z][a-z-]*' | sort -u)"
unknown=""
for flag in $shown; do
    printf '%s\n' "$HELP" | grep -qE -- "(^|[^a-z-])${flag}([^a-z-]|$)" || unknown="$unknown $flag"
done
[ -n "$shown" ] || unknown="no flag found in the pages"
check "every install.sh flag in the pages is in --help" "$unknown"

table="$(sed -n '/^## For the Short Install$/,/^---$/p' "$PREREQ")"
problems=""
for tool in 'Claude Code' 'git' 'Python 3.12 or later' 'A terminal'; do
    printf '%s\n' "$table" | grep -qF "| $tool |" || problems="$problems [$tool]"
done
rows="$(printf '%s\n' "$table" | grep -c '^| ')"
[ "$rows" -eq 5 ] || problems="$problems table has $((rows - 1)) tools, not 4"
check "prerequisites lists the four tools of the short install" "$problems"

actual="$(find "$ROOT/commands" -maxdepth 1 -name '*.md' | wc -l | tr -d ' ')"
counts="$(grep -ohE '[0-9]+ (commands|`?tg-\*\.md`? files|command files)' "${PAGES[@]}" | grep -oE '^[0-9]+')"
problems=""
[ -n "$counts" ] || problems="no command count found"
for n in $counts; do
    [ "$n" = "$actual" ] || problems="$problems says $n, commands/ has $actual"
done
check "command counts match commands/" "$problems"

if [ "$fails" -ne 0 ]; then
    echo "$fails check(s) failed"
    exit 1
fi
echo "all docs checks passed"
