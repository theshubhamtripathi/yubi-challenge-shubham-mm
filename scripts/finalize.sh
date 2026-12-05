#!/usr/bin/env bash
# Pre-freeze gate: everything must pass before the code-freeze commit.
set -euo pipefail

echo "== make check (lint + mypy + tests + submission check) =="
make check

echo "== timed cold run =="
bash scripts/time_run.sh

echo "== deadline status =="
python scripts/deadline.py

echo
echo "ALL FINALIZE CHECKS PASSED. Safe to make the code-freeze commit."
