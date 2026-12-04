#!/usr/bin/env bash
# Installer tests TG4-11: install.sh --add jira. Sourced by run.sh, which supplies check(), WORK and
# TOLLGATE_DIR, and after test_short_install.sh, which supplies tree_hash(). Every run is in a
# throwaway home with a stub claude (see helpers.sh).
# Author: Dipen Patel (dipenpatel-dev)
# Date:
# Ticket: TG-4
# ChangeLog:
#   Created.
# shellcheck source=/dev/null
source "$(dirname "${BASH_SOURCE[0]}")/helpers.sh"
make_repo_copy

echo "── TG4 add Jira ─────────────────────────────────────────────────"

# Built at run time so no secret shaped literal sits in this file.
_fake="synthetic-$(printf '%s' value)-never-printed"
_add_line="mcp add --scope user --transport http atlassian https://mcp.atlassian.com/v1/mcp"

# jira_world NAME CONFIG -> a home with a fake ~/.claude.json. CONFIG: present, absent, invalid, none.
jira_world() {
    local h; h=$(new_world "$1"); mkdir -p "$h"
    case "$2" in
        present) printf '{"mcpServers":{"atlassian":{"url":"%s"}},"k":"%s"}\n' "$_fake" "$_fake" > "$h/.claude.json" ;;
        absent)  printf '{"mcpServers":{"other":{"env":{"K":"%s"}}}}\n' "$_fake" > "$h/.claude.json" ;;
        invalid) printf '{broken %s\n' "$_fake" > "$h/.claude.json" ;;
    esac
    echo "$h"
}
claude_calls() { cat "$1/bin/claude.log" 2>/dev/null || true; }
no_value_printed() { ! grep -qF -- "$_fake" "$1/../last.out"; }

for _cfg in absent none invalid; do
    H=$(jira_world "tg4-11-$_cfg" "$_cfg"); _before=$(tree_hash "$H")
    run_install "$H" --add jira; rc=$?
    check "TG4-11 config $_cfg: exactly one add call, no other claude call, says /mcp, no config value, home unchanged" \
        "$([ $rc -eq 0 ] && [ "$(claude_calls "$H")" = "$_add_line" ] && grep -q 'run /mcp in Claude Code' "$H/../last.out" && no_value_printed "$H" && [ "$(tree_hash "$H")" = "$_before" ] && echo true || { cat "$H/../last.out" >&2; echo false; })"
done

H=$(jira_world tg4-11-present present); _before=$(tree_hash "$H")
run_install "$H" --add=jira; rc=$?
check "TG4-11 already added: no claude call, says already added, no config value, home unchanged" \
    "$([ $rc -eq 0 ] && [ -z "$(claude_calls "$H")" ] && grep -q 'already added' "$H/../last.out" && no_value_printed "$H" && [ "$(tree_hash "$H")" = "$_before" ] && echo true || { cat "$H/../last.out" >&2; echo false; })"

H=$(jira_world tg4-11-failed absent)
printf '#!/bin/sh\necho "$@" >> "%s/bin/claude.log"\necho "%s" >&2\nexit 1\n' "$H" "$_fake" > "$H/bin/claude"
_before=$(tree_hash "$H"); run_install "$H" --add jira; rc=$?
check "TG4-11 failed add: exit 1, a next step, no remove call, home unchanged" \
    "$([ $rc -eq 1 ] && [ "$(claude_calls "$H")" = "$_add_line" ] && grep -qF "To see why, run: claude $_add_line" "$H/../last.out" && grep -qF "Jira may already be added" "$H/../last.out" && no_value_printed "$H" && [ "$(tree_hash "$H")" = "$_before" ] && echo true || { cat "$H/../last.out" >&2; echo false; })"

# No claude command: PATH holds only the tools the add step needs, so no real claude can be reached.
H=$(jira_world tg4-11-noclaude absent); _tools="$H/../tools"; mkdir -p "$_tools"
for _t in bash dirname tr uname cat; do ln -s "$(command -v "$_t")" "$_tools/$_t"; done
ln -s "$(python3 -c 'import sys; print(sys.executable)')" "$_tools/python3"
_before=$(tree_hash "$H"); RUN_PATH="$_tools" run_install "$H" --add jira; rc=$?
check "TG4-11 no claude command: exit 1 with a next step, home unchanged" \
    "$([ $rc -eq 1 ] && grep -q 'Install Claude Code' "$H/../last.out" && [ "$(tree_hash "$H")" = "$_before" ] && echo true || { cat "$H/../last.out" >&2; echo false; })"

H=$(jira_world tg4-11-dry absent); _before=$(tree_hash "$H")
run_install "$H" --add jira --dry-run; rc=$?
check "TG4-11 dry run: prints the command, never calls claude, home unchanged" \
    "$([ $rc -eq 0 ] && grep -qF "would run: claude $_add_line" "$H/../last.out" && [ -z "$(claude_calls "$H")" ] && [ "$(tree_hash "$H")" = "$_before" ] && echo true || { cat "$H/../last.out" >&2; echo false; })"

_bad=""
for _args in "--add notion" "--add=" "--add" "--add --dry-run"; do
    H=$(jira_world "tg4-11-bad-${_args//[^a-z]/_}${#_args}" absent); _before=$(tree_hash "$H")
    # shellcheck disable=SC2086
    run_install "$H" $_args; rc=$?
    [ $rc -eq 2 ] && [ -z "$(claude_calls "$H")" ] && [ "$(tree_hash "$H")" = "$_before" ] || _bad="$_bad [$_args rc=$rc]"
done
check "TG4-11 any --add value other than jira exits 2 and changes nothing${_bad:+ (bad:$_bad)}" \
    "$([ -z "$_bad" ] && echo true || echo false)"
check "TG4-11 no add run called node, npm, npx or code" \
    "$([ -z "$(find "$WORK" -path '*tg4-11-*' -name forbidden.log)" ] && echo true || echo false)"
