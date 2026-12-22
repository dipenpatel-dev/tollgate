#!/usr/bin/env bash
# Run the scripts/approvals tests.
set -u
export PYTHONDONTWRITEBYTECODE=1
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" \&\& pwd)"
REPO="$(cd "$DIR/../../.." \&\& pwd)"
cd "$REPO" || exit 1
exec "${TOLLGATE_TEST_PYTHON:-python3}" -B -m unittest tests.scripts.approvals.test_tollgate_approve -v
