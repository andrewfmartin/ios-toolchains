#!/usr/bin/env bash
# Apple linker defaults to rejecting unresolved strong symbols in dylibs.
# Explicit -undefined error is deprecated in Xcode 26.4.1; retain fatal warnings.
set -euo pipefail
cd "$(dirname "$0")/.."
sdk="${1:?sdk}"
case "$sdk" in iphoneos|iphonesimulator) ;; *) exit 2;; esac
root="$(xcrun --sdk "$sdk" --show-sdk-path)"
w="$PWD/.build/arrow-repair"
old="$PWD/.build/science/$sdk/arrow26"
out="$PWD/arrow-repair-candidate/$sdk"
mkdir -p "$w"
test -s "$out/libarrow_bundled_dependencies.a"
python3 scripts/verify-ios-static-archives.py "$out" --sdk "$sdk" --report "$out/target-audit.json"
# Force all archive members into a temporary strict dylib link, so missing
# dependency exports and incompatible deployment warnings cannot hide.
target=arm64-apple-ios16.0
if [ "$sdk" = iphonesimulator ]; then target="$target-simulator"; fi
libs=()
for lib in libarrow.a libarrow_compute.a libarrow_acero.a libarrow_dataset.a libparquet.a; do
  libs+=("-Wl,-force_load,$old/lib/$lib")
done
xcrun --sdk "$sdk" clang++ -target "$target" -isysroot "$root" -dynamiclib "${libs[@]}" "-Wl,-force_load,$out/libarrow_bundled_dependencies.a" -Wl,-fatal_warnings -framework CoreFoundation -lm -o "$w/$sdk-arrow-strict.dylib" 2>&1 | tee "$out/strict-link.txt"
xcrun nm -m -u "$w/$sdk-arrow-strict.dylib" > "$out/strict-link-undefined.txt"
if grep -i 'dynamically looked up' "$out/strict-link-undefined.txt"; then
  echo "Unexpected dynamic lookup"; exit 1
fi
xcrun vtool -show-build "$w/$sdk-arrow-strict.dylib" | tee "$out/strict-link-platform.txt"
xcrun otool -L "$w/$sdk-arrow-strict.dylib" | tee "$out/strict-link-deps.txt"
echo "Strict force-loaded Arrow link succeeded. Runtime and Python binding tests pending." | tee "$out/validation.txt"
