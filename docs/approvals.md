# Owner approvals for spec and design

`/tg-arch` and `/tg-dev` start only when you, the owner, have approved the spec or the design with a command the model cannot run. A `Status:` line in a file is not enough for these two skills, because the model can write that line, and so can any text it reads.

## How it works

1. You run a small program with `sudo`, in a terminal, for one ticket and one stage (`spec` or `design`).
2. It reads the file once, shows you the path, size, last change time and the headings, and asks you to type the first 8 characters of the file's sha256 that you computed yourself.
3. If they match, it writes a record into a folder only root can write to. The record holds the ticket, the stage, the file's hash, the time and your user id.
4. When `/tg-arch` or `/tg-dev` starts, the gate hook finds the record, checks that it and every folder above it belong to root, and hashes the file again. A missing record, a record for another ticket or stage, or a changed file blocks.

The model runs as you, so it cannot create a file in a root-owned folder and does not have your password. That is the boundary. The deny rules and the guards are extra, not the lock.

## One-time setup

Needs an admin account. Run it in your editor's own terminal panel (in VS Code, Ctrl and the backtick key), not in a window the session opened for you, so a lookalike password prompt cannot reach the model.

1. Read `scripts/approvals/setup_approvals.sh` and `scripts/approvals/tollgate_approve.py` in full. They run as root, so the first run is a matter of trust. Read them, then run them without any change in between. Setup prints the repo commit and, after installing, the sha256 of the installed grant program, so you can compare it with `shasum -a 256` of the file you read.
2. Commit or discard any change in `scripts/approvals` (setup refuses a dirty folder; this is a helper, not protection).
3. Run `sudo bash /full/path/to/scripts/approvals/setup_approvals.sh`, adding your tickets folder as an argument when Tollgate paths are not set up on this machine (for example `.../patel-knowledge/02-tickets`). It makes `/Library/Tollgate` (macOS) or `/var/lib/tollgate` (Linux), installs a root-owned copy of the grant program, shows the tickets folder and asks you to type `yes` to pin it. Moving your vault later means running setup again.
4. Run the boundary check as yourself, not with sudo: `python3 scripts/approvals/check_approvals_boundary.py`. It prints PASS or FAIL for seven checks: the folder chain is root owned and closed, the config and the installed grant program are root owned, this user has no write access, a new file cannot be created, a record cannot be forged, there are no macOS access control entries, and your sudo cannot be used without a password from a detached session, the way an agent runs it. If you just typed your sudo password in that terminal, a plain run there still works because sudo caches the password per terminal; the check reports that and still passes. Only a detached run that succeeds (passwordless sudo) fails. Rerun it any time.

## Granting an approval

Order of work: the skill finishes and writes its last line, you read the file, you compute its hash, then you grant. Any edit after that voids the approval and you grant again.

1. Read the spec or design file.
2. Run `/usr/bin/shasum -a 256 <the file>` (macOS) or `/usr/bin/sha256sum <the file>` (Linux) and note the first 8 characters.
3. Run `sudo /usr/bin/python3 -I /Library/Tollgate/tollgate_approve.py TG-3 spec` (or `design`; on Linux the folder is `/var/lib/tollgate`). Type the 8 characters when asked.

The block message of `/tg-arch` and `/tg-dev` prints this exact command.

## What a block message means

Every block for these two skills contains the words "owner approval". The common cases:

| Message says | Do this |
|---|---|
| approvals are not set up on this machine | run the setup above |
| there is no owner approval for the spec (or design) of TG-3 | grant it |
| the spec (or design) changed after the owner approval | read the change, then grant again |
| the owner approval record is for a different ticket or stage, or is not valid | grant again |
| a folder is not owned by the system account or can be written by others | fix the folder with sudo, or run setup again |
| the pinned config is missing or malformed | run setup again |
| no ticket id was given, or no ticket folder under the pinned folder | write one ticket id after the command, for example `/tg-arch TG-3` |
| more than one ticket id was written | write one ticket id; the check covers one, and any second id-shaped word (even `UTF-8`) blocks |

The override file (`{KEY}-gate-override.md`) no longer opens `/tg-arch` or `/tg-dev`. It still works for `/tg-qa`.

## What is not protected

- The gate's own code, `settings.json` and your shell profiles are protected by text pattern guards only. The gate also imports code from the scripts folder for its log. A model that edits those can switch the gate off. The gate writes its log after it has printed and flushed its decision, so code the log path loads cannot cancel a block, even with `sys.exit` or `os._exit`. It still imports that code, and a model that edits the gate itself can switch it off. Closing that needs root-owned gate code.
- Work done by hand, without calling the skill.
- The approval binds the file's hash at the moment the gate runs. A model can edit the file after the gate allows and before the skill reads it. Grant, then start the skill straight away, and do not leave a session running on an approved file you did not watch.
- A model can create an empty flat folder `tickets/TG-3/` ahead of the real one in a prefix folder. Both the gate and the grant program prefer the flat folder, so approvals for that ticket fail until you delete it. That blocks work; it does not allow anything.
- The skill finds the ticket through the paths file, so it could read a different ticket folder than the one the gate checked. The gate takes its folder from the pinned config.
- First install: the setup and grant files are only as trusted as your reading of them.
- The `Bash(sudo:*)` deny rule is a prefix match. `env sudo` or a full path does not match. The real boundary is that the model does not have your password.
- Without an admin account there is no grant, and there is no fallback yet.
- Native Windows is not supported.

## Rollback

Remove the folder with `sudo rm -r /Library/Tollgate` (or the Linux path). Revert the hook change with git to return to `Status:` lines and the override file.

## Files

- `scripts/approvals/tollgate_approve.py`: the grant program, installed as a root-owned copy.
- `scripts/approvals/setup_approvals.sh`: the one-time setup.
- `scripts/approvals/check_approvals_boundary.py`: the owner-run boundary check.
- `hooks/approvals_check.py`: the gate's helper that reads and verifies the record.
