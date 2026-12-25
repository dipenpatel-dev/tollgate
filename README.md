# Tollgate

**A governed harness for Claude Code. Claude proposes, you approve.**

Context engineering, structured skills and safeguards for sensitive data take each ticket from specification to review, with human approval at every checkpoint.

Created by Dipen Patel.

Claude Code is fast, but it forgets between sessions, skips steps, and can touch things it should not. Tollgate adds three things: with search set up, your notes are searched and injected into every prompt, each ticket moves through spec, design, build and QA with an approval at each step, and hooks check every tool call before it runs. If a hook cannot start, the action is blocked on Claude Code 2.1.295 or newer.

## Why it exists

An AI assistant doing real data work fails in three predictable ways. Tollgate closes each one.

| Failure | What Tollgate does |
|---|---|
| It forgets between sessions | **Context engineering.** With search set up, every prompt is searched against your notes vault and relevant excerpts are injected. Standards, memory and per ticket state files load automatically. |
| It skips steps | **A skill chain with gates.** Spec, architecture, build and QA are separate roles with defined handoffs. Hooks refuse to start a later step until the earlier one is approved. |
| It sees or writes what it should not | **Guardrail hooks.** PHI, credentials, sensitive paths, writes into the read-only code folder (`TOLLGATE_CODE_DIR`) and Databricks row queries are checked before and after each tool call. |

### What you can verify

1. Guards run before the action: 26 hook scripts cover credentials, sensitive paths, commits and pushes. Hook unit tests, hook shell tests and installer tests are in `tests/`.
2. Work survives the session: ticket state lives in the vault. Connectors cover Jira, Plane, Slack, Notion and calendar.
3. It states its limits: these are guardrails for a cooperative model, not a sandbox. See [Safeguards and their limits](#safeguards-and-their-limits).

**Not for:** Windows without WSL, Claude Code older than 2.1.295, or anyone who needs a sandbox.

What happens on every prompt:

```mermaid
flowchart LR
    A["Your prompt"] --> B["Vault adds notes"]
    B --> C["Claude with skill"]
    C --> D{"Pre tool hooks"}
    D -->|blocked| C
    D -->|allowed| E["Tool runs"]
    E --> F["Post tool scan"]
    F --> C
    C --> G["Draft output"]
    G --> H{"You approve"}
    H -->|no| C
    H -->|yes| I["Next step"]
```

## How a ticket moves

Every Tollgate command starts with `tg-`, so the ticket command is `/tg-ticket` and the session commands are `/tg-start` and `/tg-close`.

```
Coordination:  /tg-start → /tg-ticket → /tg-close
Bug:           /tg-start → /tg-ticket → support → spec → arch → dev → qa → /tg-close
Build:         /tg-start → /tg-ticket → spec → arch → dev → qa → /tg-close
```

```mermaid
flowchart LR
    T[Ticket] --> S[Spec]
    S -->|approved| A[Architecture]
    A -->|approved| D[Dev]
    D -->|validated| Q[QA]
    Q -->|passed| P[Pull request by you]
```

Each skill is a role: product manager, architect, engineer, adversary. State is written to the vault in `02-tickets/{KEY}/{KEY}-state.md`, so any session picks up where the last one stopped. Every output is a draft. Nothing is sent or committed without you.

See the [Walkthrough](docs/walkthrough.md) for a full bug ticket with fake data.

## Repo layout

```mermaid
treeView-beta
    Tollgate/
        commands/ ## the skills
        hooks/ ## guardrails
        scripts/ ## vault search (scripts/search), path loader, state and cron tools
        standards/ ## writing and code rules
        templates/
        cursor-rules/ ## second review policy
        installer/
        tests/ ## hooks, installer, e2e, retrieval eval
        docs/
        CLAUDE.md ## core rules
        settings.json ## permissions and hook wiring
        install.sh
        README.md
```

## Vault layout

The installer creates the vault. Skills read from it and write to it.

```mermaid
treeView-beta
    vault/
        00-landing/ ## rough notes
        01-system-map/
            clients/
            pipelines/
            architecture/
            data-model/
            platform-learning/
        02-tickets/
            TG-200/
                TG-200-state.md ## read and updated by every skill
                TG-200-support-handoff.md
                TG-200-spec.md
                TG-200-design.md
                TG-200-qa-findings.md
                TG-200-session-YYYY-MM-DD.md
        03-knowledge-base/
            decisions/
            learnings/
            patterns/
            whiteboard/ ## idea validation notes
        04-education/ ## learning progress
        05-conversations/ ## Claude conversation logs and learning notes
        06-chat-threads/ ## saved chat threads
        08-reference/ ## doc mirrors of repos
        meetings/ ## meeting transcripts and summaries
```

The folder names come from `scripts/core/paths.py` (`LAYOUT`). The full tree is in [File Structure](docs/structure.md).

## Safeguards and their limits

Hooks block or ask before PHI or credentials are written, run in a command, or returned by a tool. They also ask before reading sensitive paths and before Databricks commands that return rows. A hook that cannot start blocks the action (fails closed) only on Claude Code 2.1.295 or newer; on older versions the action goes through. The installer checks this (`install.sh` line 8) and [Setup](docs/setup.md) explains it.

PHI detection is a safety net built from fixed text patterns. It does not understand meaning, it raises false alarms, and it is not deidentification. It misses names with no nearby clue, non US formats, images and PDFs, and anything typed in the chat prompt. When it fires, replace the value with a placeholder. Do not add an exception. The levels, the rules and the full list of what is not caught are in the [Hook Reference](docs/hooks.md).

These hooks are guardrails for a cooperative model, not a sandbox. Approvals are plain `Status:` lines that a model can write, so any text it reads (Jira, Slack, pull request bodies, vault notes) can try to talk it into writing one. The one exception is the spec and design approval for `/tg-arch` and `/tg-dev`, which needs a record only root can write ([docs/approvals.md](docs/approvals.md)). Check what Claude writes into the other approval lines yourself. The git commit and push ask hook can be bypassed by indirection (shell variables, `xargs`, `sh -c`, aliases); treat it as a safety net, not a lock. The guard that protects Tollgate's own files also has known gaps (a bare subshell, `sudo` options, `rsync`, `xargs`). Native Windows is unsupported; use WSL. Running chromadb in server mode is unsupported, and chromadb has open advisories with no fixed release as of 2026-11-21. The Slack MCP server is an npm package its author no longer supports; it is kept for now. These gaps are tracked for v2.

## Quick start

You need four things: Claude Code, git, Python 3.12 or later and a terminal. No service token is needed. See [Prerequisites](docs/prerequisites.md).

1. Clone the repo. If you like, run the [optional Claude check](docs/setup.md#check-with-claude-before-installing-optional) first.
2. Run `./install.sh`. It asks your name and notes folder, plus one question if you have a `CLAUDE.md` that Tollgate has no record of writing. A `CLAUDE.md` Tollgate wrote and you edited since is kept as it is (add `--replace-claude-md` to replace it). The same goes for a command file you edited since Tollgate wrote it, or replaced with a link: it is kept and named (add `--replace-commands` to replace an edited one, after a backup). After an older version has run, the next upgrade replaces every command file, with a backup. Before it changes an existing `~/.claude`, it makes a full copy, or on an update keeps `.bak` copies of many (not all) of the files it replaces; if a needed full copy fails, it stops and changes nothing. It creates the vault and installs 30 commands (`commands/tg-*.md`), the safety hooks and the settings.
3. Open a new terminal, run `claude` and type `/tg-start`. VS Code is optional.

Add-ons: run `/tg-setup` to see what is set up. `./install.sh --add jira` adds Jira, `./install.sh --with-venv` adds search and `./install.sh --advanced` asks every question, including the other services and how the vault is saved (`vault_git`: `none`, `local` or `remote`; see [Setup](docs/setup.md)). In advanced setup, tokens go to the OS credential store. On Linux without `secret-tool` the installer stores nothing and tells you to install `libsecret-tools`.

Details: [Setup](docs/setup.md). To check Python, run `python3 --version`.

## Documentation

| Read | Covers |
|---|---|
| [Overview](docs/overview.md) | What the system is and why |
| [Skill Chains](docs/skill-chains.md) | Which chain for which ticket |
| [System Design](docs/system-design.md) | Architecture and how to adapt it |
| [Hook Reference](docs/hooks.md) | Every hook, with testing and recovery |
| [File Structure](docs/structure.md) | Where everything lives |

## Support

If Tollgate is useful to you, you can buy me a coffee. It helps me keep improving it.

<a href="https://buymeacoffee.com/dipenpatel">
  <img src="https://media.giphy.com/media/TDQOtnWgsBx99cNoyH/giphy.gif" alt="Buy me a coffee" width="150">
</a>

## License

MIT. See [LICENSE](LICENSE). Copyright (c) 2026 Dipen Patel.
