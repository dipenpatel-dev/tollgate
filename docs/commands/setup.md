# /tg-setup

**It shows which optional parts are set up and prints the terminal command that adds a missing one.** It changes nothing: no settings, files or service registrations.

The command name is fixed: `/tg-setup`.

## What it does

1. Runs `python3 $TOLLGATE_HOME/scripts/setup/status.py` and shows its three lines: `jira`, `search` and `nightly`. If the script fails, it says so and goes on.
2. Prints, for you to run in your own terminal, only the commands that apply:
   - Jira, when `not added` or `unknown`: `install.sh --add jira`, then `/mcp` in Claude Code to sign in.
   - Search, when not `set up`: `install.sh --with-venv`.
   - Other services, when you want one: `install.sh --advanced`.

It shows the nightly job state but prints no command to add it. On macOS, `./install.sh --with-cron` schedules the job.

## What it reads and writes

The status script is the only command it is told to run. It is told not to open `~/.claude.json` or a credential file itself. It writes nothing. There is no new permission rule for the script, so expect one permission prompt.

## What it never does

- It never runs `install.sh`, `claude mcp` or another command that changes a setup.
- It never asks for a token, API key or password. If you paste one, it is told not to use or repeat it, and to tell you to revoke it. The pasted value is still in the chat.

These are instructions to the model, not a technical block.

## Hooks and gate lines

No gate line applies.
