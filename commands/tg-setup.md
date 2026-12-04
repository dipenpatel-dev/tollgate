# /tg-setup - Optional Parts Status

Author: {INITIALS}
Date:

**Role:** Show which optional parts are set up and print the terminal command that adds a missing one. This command changes nothing: no settings, no files, no service registrations. The user runs every printed command in their own terminal.

---

## Trigger

```
/tg-setup
```

---

## Rules

- Never run `install.sh`, `claude mcp` or any other command that adds or changes a setup. Print it for the user.
- The status script is the only command to run. Do not open `~/.claude.json` or any credential file yourself.
- Never ask for a token, an API key or a password. If the user pastes one, do not use it, do not repeat it, and tell the user to revoke it.

---

## Step 1: Read the status

```bash
python3 $TOLLGATE_HOME/scripts/setup/status.py
```

Show the three lines as printed. If the script fails, say the status could not be read and go on to Step 2.

- `added` means Jira is registered. It does not mean the user has signed in.
- `unknown` means the state could not be read. Do not read it as `not added`.
- A Jira server registered under a name other than `atlassian` shows as `not added`.

---

## Step 2: Print the commands

Tell the user to run these in their own terminal, not in this chat. Print only the ones that apply.

Jira, when it is `not added` or `unknown`:

```text
$TOLLGATE_HOME/install.sh --add jira
```

Then the user runs `/mcp` in Claude Code to sign in with the browser. No token is needed. If Jira is `added` and its tools are not available, tell the user to run `/mcp` and sign in.

Search, when it is not `set up`:

```text
$TOLLGATE_HOME/install.sh --with-venv
```

Other services, when the user wants one:

```text
$TOLLGATE_HOME/install.sh --advanced
```
