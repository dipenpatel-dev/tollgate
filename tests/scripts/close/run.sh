#!/usr/bin/env bash
# Run the close script tests, then the hook test that pins the sweep as not blocked.
set -u
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONDONTWRITEBYTECODE=1
PY="${TOLLGATE_TEST_PYTHON:-python3}"
STATUS=0
"$PY" -B -m unittest discover -s "$DIR" -p 'test_*.py' -v || STATUS=1
"$PY" -B -m unittest discover -s "$DIR/../../hooks" -p 'test_sweep_not_blocked.py' -v || STATUS=1
exit "$STATUS"
