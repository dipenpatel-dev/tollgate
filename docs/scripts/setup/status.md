---
doc_type: module
catalog_type: code_doc
doc_role: module
indexable: true
indexed: null
repo: "tollgate"
source_file: "scripts/setup/status.py"
status: ACTIVE
last_updated: 2026-11-30
scores: []
tags: []
links: []
---

## Purpose

A read only status of the optional parts: Jira, vault search and the nightly index job. It prints state words only, never other file content, and uses no network. `/tg-setup` and `install.sh --add jira` call it.

## Behavior

Command line: `python3 status.py [--config FILE] [--manifest FILE] [--only jira]`. By default it prints exactly three lines, `jira: <state>`, `search: <state>` and `nightly: <state>`. `--only jira` prints the Jira word alone. Any state exits 0. With no `--manifest` and no state folder (`TOLLGATE_STATE_DIR` unset) it prints `not set up` and exits 1. Bad arguments exit 2.

| Line | States |
|---|---|
| `jira` | `added` when the top level `mcpServers` of `~/.claude.json` has the name `atlassian`. `not added` when the file or name is absent. `unknown` when the file cannot be read or parsed, `mcpServers` is not an object, or `CLAUDE_CONFIG_DIR` is set and `--config` is not given. It says nothing about sign-in |
| `search` | `set up` when both `<state folder>/venv` and the vault index folder exist. `not set up` when either is absent. `unknown` when the paths cannot be resolved |
| `nightly` | `set up` when the manifest `cron` list holds `nightly-index`. `not set up` when the manifest or entry is absent. `unknown` when the manifest cannot be read or parsed, or `cron` is not a list |

The two default file paths come from `claude_config_file()` and `install_manifest_file()` in `scripts/core/paths.py`. The manifest default is `<state>/config/manifest.json`.

## Limits

A Jira server registered under another name shows as `not added`.

Tests: [test_status](../../tests/scripts/setup/test_status.md).
