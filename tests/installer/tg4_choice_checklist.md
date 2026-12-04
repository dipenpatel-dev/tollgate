# TG-4 choice checklist: every flag and prompt, before the short install

Line numbers are `install.sh` on `main` (a7ef838). "Both" means the short and the advanced install.

## Flags (all keep their meaning, in both)

| Flag | Line on main | New home |
|---|---|---|
| `--non-interactive` (env `TOLLGATE_NONINTERACTIVE=1`) | 72 | Both |
| `--dry-run` | 73 | Both |
| `--restore-settings` | 74 | Both |
| `--uninstall` | 75 | Both |
| `--with-cron` | 76 | Both |
| `--with-venv` | 77 | Both |
| `--skip-venv` | 78 | Both |
| `--strict` | 79 | Both |
| `--help`, `-h` | 80 | Both |
| `--vault`, `--vault=` | 81, 86 | Both; skips the notes folder question |
| `--vault-git`, `--vault-git=` (env `TOLLGATE_VAULT_GIT`) | 82, 86 | Both |
| `--initials`, `--initials=` | 83, 86 | Both |
| `--ticket-prefix`, `--ticket-prefix=` | 84, 86 | Both |
| `--name`, `--name=` | 85, 86 | Both; in short mode skips the name question |

New in TG-4: `--advanced`, `--replace-claude-md`.

## Prompts

| Prompt | Line on main | New home |
|---|---|---|
| Ready? Press Enter | 521 | Removed |
| Advanced setup? | 529 | Removed; flag `--advanced` |
| Keep and update, or start fresh (simple mode) | 594 | Removed. Short mode keeps (migrate). Start fresh is `--advanced`, then Clean |
| Migrate or Clean | 621 | `--advanced` |
| Proceed with this migration plan? | 719 | `--advanced` |
| Full name | 793 | Both |
| Name is required (repeat) | 796 | Both |
| Job title | 798 | `--advanced`; short mode uses saved, detected or `Engineer` |
| Company | 799 | `--advanced`; short mode uses saved, detected or `Not set` |
| Industry | 800 | `--advanced`; short mode uses saved or `Health AI` |
| Initials | 824 | `--advanced` or `--initials`; short mode derives them |
| Ticket prefix | 829 | `--advanced` or `--ticket-prefix`; short mode uses `T` |
| Notes folder (simple wording) | 865 | Short mode, or `--vault` |
| Base folder path | 876 | `--advanced` |
| Notes folder (advanced wording) | 882 | `--advanced`, or `--vault` |
| Vault git: none, local or remote | 971 | `--advanced` or `--vault-git`; short mode takes today's default |
| Run git init? | 991 | `--advanced`; short mode runs it when the default is local (attended only) |
| Track scripts with git? | 1040 | `--advanced` |
| Scripts repo URL | 1064 | `--advanced` |
| Repo URL to mirror | 1091 | `--advanced` |
| Enable each Cursor rule | 1211 | `--advanced`; short mode keeps the current state of each rule |
| Code reference directory | 1285 | `--advanced`; short mode keeps the saved value or derives it |
| Jira and Confluence: b, k or s | 316, called at 1328 | `--advanced` |
| Atlassian URL, email, API key | 1333 to 1335 | `--advanced` |
| Notion: b, k or s | 316, called at 1356 | `--advanced` |
| Notion key | 1361 | `--advanced` |
| Slack: k or s | 325, called at 1383 | `--advanced` |
| Slack token and team ID | 1388, 1389 | `--advanced` |
| Saved or new secret (shared helper) | 286, 290 | `--advanced` |
| Install the local search model? | 1595 | Both, only when the search environment is built (`--with-venv` or advanced) |
| Set up vault search now? | 1647 | Removed from the short mode; `--with-venv`. Advanced builds it unless `--skip-venv`, as today |
| Schedule the nightly job? | 1690 | `--advanced` on macOS (new there), or `--with-cron` |

The shared `ask` helper (lines 208, 211) serves the prompts above and adds no choice of its own.
