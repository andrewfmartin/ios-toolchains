#!/usr/bin/env bash
set -euo pipefail
archive=${1:?SDK zip}
out=${2:?report}
mkdir -p "$out"
out=$(cd "$out" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
echo "b835e923717183c6bb6c6f537de8720e384fb9c76ebadd525ba846631788e0e1  $archive" | shasum -a 256 -c -
unzip -p "$archive" duckdb/upstream.zip > "$work/inner.zip"
echo "b626ce714f0b693918ee8b504aa8c1136bd8e71312dc148abf5cff30ad1acf82  $work/inner.zip" | shasum -a 256 -c -
base=Cduckdb.xcframework/macos-arm64_x86_64
unzip -p "$work/inner.zip" "$base/Headers/duckdb.h" > "$work/duckdb.h"
unzip -p "$work/inner.zip" "$base/libCduckdb-macos-universal.a" > "$work/libduckdb.a"
xcrun clang -target arm64-apple-macos26.0 -I"$work" -c scripts/duckdb-link/diagnostics.c -o "$work/probe.o"
failed=0
for mode in normal force; do
  args=("$work/libduckdb.a")
  if [[ "$mode" == force ]]; then args=(-Wl,-force_load,"$work/libduckdb.a"); fi
  if xcrun clang++ -target arm64-apple-macos26.0 "$work/probe.o" "${args[@]}" -Wl,-fatal_warnings -Wl,-map,"$out/$mode.map" -o "$work/$mode" 2>&1 | tee "$out/$mode.link"; then
    xcrun nm -arch arm64 -g "$work/$mode" > "$out/$mode.symbols" || failed=1
    for policy in raw secure; do
      if "$work/$mode" "$policy" 2>&1 | tee "$out/$mode-$policy.log"; then echo "$mode $policy PASS"; else echo "$mode $policy FAIL"; failed=1; fi
    done
  else failed=1; fi
done
exit "$failed"
