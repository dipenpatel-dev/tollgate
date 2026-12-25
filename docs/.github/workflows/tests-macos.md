---
doc_type: config
catalog_type: code_doc   # ticket | reference | knowledge | session | code_doc
doc_role: config         # module | config | test | notebook | sql | pipeline | script | terraform | shell | dockerfile | index
indexable: true          # false for conversation and trajectory doc_types
indexed: null            # machine-stamped by indexer; never fill manually
repo: "tollgate"
source_file: ".github/workflows/tests-macos.yml"
status: ACTIVE     # ACTIVE or ARCHIVED
last_updated: 2026-12-11
scores: []         # list of: {model, system, score, scored_on}
                   # model: dedup key. Same model replaces, new model appends.
                   # system: local_llm | local_eval | frontier
                   # score: 0.0-1.0, scored_on: YYYY-MM-DD
format: "yaml"         # yaml | toml | json | env
governs: "the macOS run of the same tests as the tests workflow, on pull requests and by hand"        # what component or behavior this config controls
tags: [ci, github-actions, tests, macos]
links: []
# classifier:        # machine-authored by post-write hooks; never fill manually
#   stakes: ""       # high | medium | low | none
#   verified_at: ""  # YYYY-MM-DD
#   staleness_score: 0.0
#   integrity_pass: true
#   voice_pass: true
update_needed: 2026-12-21
---

## Purpose

A GitHub Actions workflow named `tests (macOS)`. It runs the same steps as [tests](tests.md), on a hosted Mac. {src:.github/workflows/tests-macos.yml:1} {src:.github/workflows/tests-macos.yml:19} It is kept apart from that workflow because GitHub's hosted Macs are often all busy: a Mac job that gets no machine ends as a failure after a wait, and kept apart it cannot mark main as failed. {src:.github/workflows/tests-macos.yml:3}

## Dependencies

**Depends on.** GitHub Actions and a free hosted Mac. The same two pinned actions as [tests](tests.md): `actions/checkout` (comment `v7.0.1`) {src:.github/workflows/tests-macos.yml:24} and `actions/setup-python` (comment `v7.1.0`) {src:.github/workflows/tests-macos.yml:27}. The same test runners as [tests](tests.md).

**Used by.** GitHub Actions reads it from `.github/workflows/`. No file in the repo imports it. Dependabot bumps its pinned actions along with the other workflow, through [dependabot](../dependabot.md). {src:.github/workflows/tests-macos.yml:23}

## Behavior

Triggers: every `pull_request`, and `workflow_dispatch`, which adds a "Run workflow" button on the Actions tab. It does not run on `push`, so a merge to main runs only the Linux tests. {src:.github/workflows/tests-macos.yml:10} {src:.github/workflows/tests-macos.yml:11}

Token rights: `contents: read` only. {src:.github/workflows/tests-macos.yml:14}

One job, shown as `test (macos-latest)`, the same check name the Mac half had before the split. {src:.github/workflows/tests-macos.yml:18} A job that runs longer than 30 minutes is cancelled. {src:.github/workflows/tests-macos.yml:20}

The steps and commands are the same as in [tests](tests.md), in the same order, from `Hook shell tests` {src:.github/workflows/tests-macos.yml:32} to `PHI benchmark check against baseline` {src:.github/workflows/tests-macos.yml:58}.

## Diagram

```mermaid
flowchart TD
  A["Pull request, or Run workflow button"] --> C["Mac job"]
  C --> W{"Free Mac machine?"}
  W -- yes --> D["Same steps as the Linux tests"]
  W -- no --> X["Shows failed on the pull request; main is not affected"]
```

## Notes

The steps are copied from [tests](tests.md), not shared, so a step added to one file must be added to the other by hand. The file says so in its header comment. {src:.github/workflows/tests-macos.yml:7} No check compares the two.

Before 2026-12-11 macOS was a second entry in the `tests` workflow. In the 20 runs before the split, the Mac job got a machine 7 times and passed all 7; the other 13 never started.
