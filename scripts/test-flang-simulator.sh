#!/usr/bin/env bash
# Execute the linked simulator fixture; retain evidence independently of SDK.
set -euo pipefail
cd "$(dirname "$0")/.."
R="$PWD/fortran-simulator-validation"
mkdir -p "$R"
exec > >(tee "$R/console.log") 2>&1
probe="$PWD/fortran-sdk/iphonesimulator/fortran-probe"
test -s "$probe"
xcrun simctl list devices available -j > "$R/devices.json"
udid="$(python3 - "$R/devices.json" <<'PY'
import json,sys
devices=json.load(open(sys.argv[1]))["devices"]
for runtime,entries in reversed(sorted(devices.items())):
    if ".iOS-" not in runtime:
        continue
    for device in entries:
        if device.get("isAvailable") and device["name"].startswith("iPhone"):
            print(device["udid"])
            sys.exit(0)
sys.exit("No available iPhone simulator")
PY
)"
printf '%s\n' "$udid" > "$R/device.txt"
xcrun simctl boot "$udid" || true
trap 'xcrun simctl shutdown "$udid" || true' EXIT
xcrun simctl bootstatus "$udid" -b
xcrun simctl spawn "$udid" "$probe" > "$R/handled-command.txt" 2>&1
cat "$R/handled-command.txt"
grep -F 'Fortran result=54.000 status=0' "$R/handled-command.txt"
grep -F 'Fortran command capability status=0' "$R/handled-command.txt"
grep -E 'Synchronous CMDSTAT=[[:space:]]*-1' "$R/handled-command.txt"
grep -E 'Asynchronous CMDSTAT=[[:space:]]*-1' "$R/handled-command.txt"
rc=0
xcrun simctl spawn "$udid" "$probe" --fatal-command > "$R/unhandled-command.txt" 2>&1 || rc=$?
cat "$R/unhandled-command.txt"
printf '%s\n' "$rc" > "$R/unhandled-exit-status.txt"
test "$rc" -ne 0
test "$rc" -ne 99
grep -F 'External command execution is not supported on iOS.' "$R/unhandled-command.txt"
printf '%s\n' 'Simulator numerical fixture passed; handled synchronous and asynchronous requests returned CMDSTAT=-1; request without CMDSTAT terminated with expected diagnostic.' > "$R/VALIDATION.txt"
cat "$R/VALIDATION.txt"
