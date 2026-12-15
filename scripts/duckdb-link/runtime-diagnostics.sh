#!/usr/bin/env bash
# Reuse the exact DuckDB SDK. No engine compilation or IPA assembly.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
archive=${1:?Path to pinned duckdb-ios-arm64.zip}
output=${2:?New report directory}
export DEVELOPER_DIR=${DEVELOPER_DIR:-/Applications/Xcode_26.4.1.app/Contents/Developer}
xcodebuild -version | grep -Fx 'Xcode 26.4.1'
mkdir -p "$output"
output=$(cd "$output" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
python3 - "$archive" "$work" <<'PY'
import hashlib,io,pathlib,sys,zipfile
p=pathlib.Path(sys.argv[1]); out=pathlib.Path(sys.argv[2]); data=p.read_bytes()
if hashlib.sha256(data).hexdigest()!='b835e923717183c6bb6c6f537de8720e384fb9c76ebadd525ba846631788e0e1': raise SystemExit('release digest mismatch')
with zipfile.ZipFile(io.BytesIO(data)) as z: inner=z.read('duckdb/upstream.zip')
if hashlib.sha256(inner).hexdigest()!='b626ce714f0b693918ee8b504aa8c1136bd8e71312dc148abf5cff30ad1acf82':raise SystemExit('SDK digest mismatch')
with zipfile.ZipFile(io.BytesIO(inner)) as z:
 for sdk,prefix,lib in [('iphoneos','ios-arm64','libCduckdb-ios-arm64.a'),('iphonesimulator','ios-arm64_x86_64-simulator','libCduckdb-iossim-universal.a'),('macosx','macos-arm64_x86_64','libCduckdb-macos-universal.a')]:
  d=out/sdk;d.mkdir();base=f'Cduckdb.xcframework/{prefix}/';(d/'duckdb.h').write_bytes(z.read(base+'Headers/duckdb.h'));(d/'libduckdb.a').write_bytes(z.read(base+lib))
PY
d="$work/macosx"
root=$(xcrun --sdk macosx --show-sdk-path)
for src in diagnostics duckdb_query acceptance; do
  xcrun --sdk macosx clang -target arm64-apple-macos26.0 -isysroot "$root" -I"$d" -std=c11 -O2 -c "$here/$src.c" -o "$d/$src.o"
done
for mode in diagnostics acceptance; do
  objects=("$d/$mode.o")
  if [[ "$mode" == acceptance ]]; then objects+=("$d/duckdb_query.o"); fi
  xcrun --sdk macosx clang++ -target arm64-apple-macos26.0 -isysroot "$root" "${objects[@]}" "$d/libduckdb.a" -Wl,-fatal_warnings -Wl,-map,"$output/$mode.map" -o "$d/$mode"
done
# Inspect the preserved archive without changing its contents.
inventory_failed=0
if ! xcrun nm -arch arm64 -g "$d/libduckdb.a" > "$output/archive-symbols.txt" 2> "$output/archive-symbols.stderr"; then inventory_failed=1; fi
grep -iE 'core.?functions|extensionloader|loadextension' "$output/archive-symbols.txt" > "$output/extension-symbols.txt" || true
if ! xcrun ar -t "$d/libduckdb.a" > "$output/archive-members.txt" 2> "$output/archive-members.stderr"; then inventory_failed=1; fi
failed=$inventory_failed
for mode in raw config secure adapter; do
  echo "=== $mode ==="
  if [[ "$mode" == adapter ]]; then cmd=("$d/acceptance"); else cmd=("$d/diagnostics" "$mode"); fi
  if "${cmd[@]}" 2>&1 | tee "$output/$mode.log"; then
    echo "$mode PASS" | tee -a "$output/summary.txt"
  else
    echo "$mode FAIL" | tee -a "$output/summary.txt"
    failed=1
  fi
done
exit "$failed"
