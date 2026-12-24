#!/bin/bash
# module_name: setup_approvals.sh
# description: One time owner setup for approvals. Makes the root owned folder, installs the grant program, pins the tickets folder.
# author: Dipen Patel (dipenpatel-dev)
# date:
# version: 1.0.0
# scope: Run as: sudo bash scripts/approvals/setup_approvals.sh [TICKETS_FOLDER]  (the folder is asked from Tollgate paths when not given)
# ticket: TG-3
# change_log:
#   1.0.0: TG-3. First version.
set -euo pipefail
PATH=/usr/bin:/bin:/usr/sbin:/sbin
export PATH

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO="$(cd "$HERE/../.." && pwd)"
GRANT_SOURCE="$REPO/scripts/approvals/tollgate_approve.py"
TG_PATH="$REPO/scripts/core/tg_path"

die() { echo "Setup stopped: $1" >&2; exit 1; }

[ "$(/usr/bin/id -u)" = "0" ] || die "run this with sudo."
[ -n "${SUDO_USER:-}" ] && [ "$SUDO_USER" != "root" ] || die "run this with sudo from your own account, not as root."

case "$(/usr/bin/uname -s)" in
  Darwin) BASE=/Library/Tollgate; GROUP=wheel; HASH_CMD=(/usr/bin/shasum -a 256); UID_CMD=(/usr/bin/stat -f %u) ;;
  Linux)  BASE=/var/lib/tollgate; GROUP=root;  HASH_CMD=(/usr/bin/sha256sum); UID_CMD=(/usr/bin/stat -c %u) ;;
  *) die "this system is not supported." ;;
esac

# Helpers, not protection: a script that was edited can skip them.
DIRTY="$(/usr/bin/sudo -u "$SUDO_USER" /usr/bin/git -C "$REPO" status --porcelain -- scripts/approvals)" \
  || die "could not read the git state of scripts/approvals."
[ -z "$DIRTY" ] || die "commit or discard changes in scripts/approvals first."
echo "Repo commit for scripts/approvals: $(/usr/bin/sudo -u "$SUDO_USER" /usr/bin/git -C "$REPO" log -1 --format=%H -- scripts/approvals)"

if [ -e "$BASE" ]; then
  [ -d "$BASE" ] && [ ! -L "$BASE" ] && [ "$("${UID_CMD[@]}" "$BASE")" = "0" ] \
    || die "$BASE exists but is not a folder owned by root."
  [ -z "$(/usr/bin/find "$BASE" -maxdepth 0 -perm -0020 -o -maxdepth 0 -perm -0002)" ] \
    || die "$BASE can be written by others."
fi

/usr/bin/install -d -m 0755 -o root -g "$GROUP" "$BASE" "$BASE/approvals"
/usr/bin/install -m 0644 -o root -g "$GROUP" "$GRANT_SOURCE" "$BASE/tollgate_approve.py"
echo "sha256 of the installed grant program: $("${HASH_CMD[@]}" "$BASE/tollgate_approve.py" | /usr/bin/cut -d' ' -f1)"

if [ "$#" -ge 1 ]; then
  TICKETS="$1"
else
  TICKETS="$(/usr/bin/sudo -u "$SUDO_USER" "$TG_PATH" tickets)" || die "Tollgate paths are not set up. Run setup again with the tickets folder as an argument."
fi
case "$TICKETS" in /*) ;; *) die "the tickets folder is not an absolute path." ;; esac
[ -d "$TICKETS" ] || die "the tickets folder does not exist."
TICKETS="$(cd "$TICKETS" && pwd -P)"
echo "Tickets folder to pin (physical path): $TICKETS"
read -r -p "Type yes to pin this folder: " ANSWER < /dev/tty
[ "$ANSWER" = "yes" ] || die "not confirmed."

TEMP="$(/usr/bin/mktemp)"
trap '/bin/rm -f "$TEMP"' EXIT
printf 'tickets_root=%s\n' "$TICKETS" > "$TEMP"
/usr/bin/install -m 0644 -o root -g "$GROUP" "$TEMP" "$BASE/config"

echo "Setup done."
echo "To approve a ticket stage, in your editor's terminal panel: sudo /usr/bin/python3 -I $BASE/tollgate_approve.py TICKET spec|design"
echo "To check the boundary, as yourself: python3 $REPO/scripts/approvals/check_approvals_boundary.py"
