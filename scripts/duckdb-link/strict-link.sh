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
for sdk in iphoneos iphonesimulator macosx; do
  case "$sdk" in iphoneos) target=arm64-apple-ios16.0;; iphonesimulator) target=arm64-apple-ios16.0-simulator;; macosx) target=arm64-apple-macos26.0;; esac
  d="$work/$sdk"; report="$output/$sdk"; mkdir -p "$report"
  root=$(xcrun --sdk "$sdk" --show-sdk-path)
  xcrun --sdk "$sdk" clang -target "$target" -isysroot "$root" -I"$d" -std=c11 -O2 -c "$here/duckdb_query.c" -o "$d/adapter.o"
  xcrun --sdk "$sdk" clang -target "$target" -isysroot "$root" -I"$d" -std=c11 -O2 -c "$here/acceptance.c" -o "$d/acceptance.o"
  xcrun --sdk "$sdk" clang++ -target "$target" -isysroot "$root" "$d/adapter.o" "$d/acceptance.o" "$d/libduckdb.a" -Wl,-fatal_warnings -Wl,-map,"$report/link.map" -o "$d/duckdb-acceptance" 2>&1 | tee "$report/link.log"
  xcrun lipo "$d/duckdb-acceptance" -verify_arch arm64
  xcrun vtool -show-build "$d/duckdb-acceptance" | tee "$report/platform.txt"
  xcrun otool -L "$d/duckdb-acceptance" | tee "$report/dependencies.txt"
  xcrun nm -m -u "$d/duckdb-acceptance" > "$report/undefined.txt"
  if grep -i 'dynamically looked up' "$report/undefined.txt"; then echo 'Unexpected dynamic lookup';exit 1;fi
  if [[ "$sdk" == iphonesimulator ]]; then cp "$d/duckdb-acceptance" "$work/sim-test"; fi
  if [[ "$sdk" == macosx ]]; then "$d/duckdb-acceptance" | tee "$report/host-result.txt"; fi
done
printf '%s\n' 'Apple cross-links and macOS fixture passed; device execution and app integration still pending.' | tee "$output/validation.txt"
sim=$(xcrun simctl list devices available -j | python3 -c 'import sys,json; print(next(d["udid"] for r,ds in json.load(sys.stdin)["devices"].items() if ".iOS-26-" in r for d in ds if d["name"].startswith("iPhone")))')
xcrun simctl bootstatus "$sim" -b
xcrun simctl spawn "$sim" "$work/sim-test" 2>&1 | tee "$output/iphonesimulator/runtime.log"
