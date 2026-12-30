# /tg-tracker - Ticket Tracker Routes

Author: {INITIALS}
Date:

**Role:** Set which tracker owns each ticket prefix. A route says where a prefix such as `HL` lives: on disk, in Jira or in Plane. This command only edits the routes file. It sends nothing to any tracker. The user runs every printed command in their own terminal.

---

## Trigger

```
/tg-tracker
```

---

## Rules

- Run only `tracker.py route list`, `route add` and `route remove`. No other tracker command.
- Never run `connect.py`, and never run `create`, `sync` or `drift`. Print the setup line for the user.
- Never ask for a token, an API key or a password. If the user pastes one, do not use it, do not repeat it, and tell the user to revoke it.
- Never edit `tracker-routes.json` by hand. Change routes only with the route commands.
- A prefix with no route is local. Say so when the user is unsure.

---

## Step 1: Show the routes

```bash
python3 $TOLLGATE_HOME/scripts/connectors/tracker/tracker.py route list
```

Show the lines as printed. `no routes: every prefix is local` means nothing is routed yet.

---

## Step 2: Ask

Ask the user:

1. Which ticket prefixes do you have?
2. For each prefix, where do its tickets live: Jira, Plane, or on disk (local)?
3. Does a board use other status names or issue type names than the defaults? If so, which ones?

Use only the names the user gives. Do not guess a board name.

---

## Step 3: Add the routes

Run one command per prefix. Add `--status` only for a status name the user gave, as `WORD=Board name`. Add `--issue-type` only for an issue type name the user gave, as `feature`, `fix` or `research` equals the board name.

```bash
python3 $TOLLGATE_HOME/scripts/connectors/tracker/tracker.py route add {code} {tracker}
```

Here `{code}` is the prefix and `{tracker}` is `local`, `jira` or `plane`. Quote the NAME part of every `--status` and `--issue-type` pair that has spaces, for example `--status 'DEV_COMPLETE=In Review'`. Show each `route | ... ` line. A second `route add` for the same prefix keeps the earlier settings. To drop a route, run `route remove` with the prefix.

---

## Step 4: Print the setup line

For a Jira or Plane route, tell the user to run this in their own terminal, not in this chat. It asks for the address and key there.

```text
python3 $TOLLGATE_HOME/scripts/connectors/connect.py on {tracker}
```

Print it once per tracker used. A route to `plane` also needs its prefix in the Plane settings file. A local route needs no setup.

---

## Step 5: Show the result

```bash
python3 $TOLLGATE_HOME/scripts/connectors/tracker/tracker.py route list
```

Show the lines as printed. Remind the user that nothing has been sent: a ticket reaches Jira or Plane only when the user runs `sync` or `create` with `--live` in their own terminal.
