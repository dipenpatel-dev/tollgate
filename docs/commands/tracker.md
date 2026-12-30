# /tg-tracker

**It sets which tracker owns each ticket prefix, so a prefix such as `HL` can live on disk, in Jira or in Plane.** It only edits the routes file. It sends nothing to any tracker.

The command name is fixed: `/tg-tracker`.

## What it does

1. Runs `tracker.py route list` and shows the routes. `no routes: every prefix is local` means nothing is routed yet.
2. Asks which prefixes you have, where each one's tickets live, and whether a board uses other status or issue type names.
3. Runs `tracker.py route add` for each prefix. It passes `--status` and `--issue-type` only for names you gave it. It puts every value you typed (the prefix, each status name and each issue type name) in single quotes. If a value holds a single quote, a dollar sign, a backtick, a semicolon, a pipe, an ampersand, a less than or greater than sign, a backslash or a line break, it refuses that value and asks you for another one.
4. For Jira or Plane, prints the `connect.py on NAME` line for you to run in your own terminal.
5. Runs `route list` again and shows the result.

## What it reads and writes

It writes one file: the routes file in your state folder, `config/tracker-routes.json`, and only through the route commands. It never edits that file by hand. A prefix with no route is local, and deleting the routes file makes every prefix local.

## What it never does

- It never runs `connect.py`, `create`, `sync` or `drift`, and never sends anything with `--live`.
- It never asks for a token, API key or password. If you paste one, it is told not to use or repeat it, and to tell you to revoke it. The pasted value is still in the chat.

These are instructions to the model, not a technical block.

## More

The full guide, with every flag, exit code and the PHI scan limit, is in [scripts/connectors-tracker.md](../scripts/connectors-tracker.md).

## Hooks and gate lines

No gate line applies.
