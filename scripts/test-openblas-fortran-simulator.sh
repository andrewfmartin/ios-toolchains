#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
R="$PWD/openblas-fortran-report/iphonesimulator"
udid="$(xcrun simctl list devices available -j | python3 -c 'import json,sys; d=json.load(sys.stdin)["devices"]; print(next(x["udid"] for k in sorted(d,reverse=True) if ".iOS-" in k for x in d[k] if x.get("isAvailable") and x["name"].startswith("iPhone")))')"
xcrun simctl boot "$udid" || true
trap 'xcrun simctl shutdown "$udid" || true' EXIT
xcrun simctl bootstatus "$udid" -b
xcrun simctl spawn "$udid" "$PWD/openblas-fortran-sdk/iphonesimulator/lapack-probe" | tee "$R/simulator-execution.txt"
grep -F 'DGESV DSYEV DGESVD ZGESV DGEMM numerical fixtures passed' "$R/simulator-execution.txt"
