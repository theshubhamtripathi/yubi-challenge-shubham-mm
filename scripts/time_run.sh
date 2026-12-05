#!/usr/bin/env bash
# Time a cold `make run` and assert it finishes within the 3-minute limit.
set -euo pipefail

start=$(date +%s)
make run
end=$(date +%s)
elapsed=$((end - start))

echo "make run took ${elapsed}s"
if [ "$elapsed" -gt 180 ]; then
    echo "FAIL: make run exceeded the 180s hard limit" >&2
    exit 1
fi
if [ "$elapsed" -gt 150 ]; then
    echo "WARN: make run exceeded the 150s soft target (still under the 180s limit)"
fi
echo "OK: within the time budget"
