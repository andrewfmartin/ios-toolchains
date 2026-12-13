#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
VERSION=5.8.5
SHA=753b33d20371fc0765e202763ef7771000b255fcb0b73951cf8c2baa86be47d2
MIN_IOS=16.0
WORK="$ROOT/.build/liblzma-$VERSION"
DIST="$ROOT/dist"
mkdir -p "$WORK" "$DIST/licenses"
xcodebuild -version | tee "$WORK/xcode-version.txt"
grep -Eq '^Xcode 26\.4(\.[0-9]+)?$' "$WORK/xcode-version.txt"
ARCHIVE="$WORK/xz-$VERSION.tar.xz"
curl --fail --location --retry 3 "https://github.com/tukaani-project/xz/releases/download/v$VERSION/xz-$VERSION.tar.xz" -o "$ARCHIVE"
printf '%s  %s\n' "$SHA" "$ARCHIVE" | shasum -a 256 -c -
tar -xf "$ARCHIVE" -C "$WORK"
SRC="$WORK/xz-$VERSION"
COMMON=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF -DXZ_NLS=OFF -DCMAKE_INSTALL_LIBDIR=lib)
build_slice() {
  local name="$1"; shift
  cmake -S "$SRC" -B "$WORK/$name-build" "${COMMON[@]}" "$@"
  cmake --build "$WORK/$name-build" --target liblzma --parallel 4
  cmake --install "$WORK/$name-build" --prefix "$WORK/$name-install" --component liblzma_Development
  test -s "$WORK/$name-install/lib/liblzma.a"
  test -f "$WORK/$name-install/include/lzma.h"
  printf 'module CLZMA [system] { header "lzma.h" export * }\n' > "$WORK/$name-install/include/module.modulemap"
}
build_slice host -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_SYSROOT="$(xcrun --sdk macosx --show-sdk-path)"
xcrun --sdk macosx clang -arch arm64 -I"$WORK/host-install/include" "$ROOT/tests/liblzma_smoke.c" "$WORK/host-install/lib/liblzma.a" -o "$WORK/host-smoke"
"$WORK/host-smoke"
for sdk in iphoneos iphonesimulator; do
  build_slice "$sdk" -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_SYSROOT="$(xcrun --sdk "$sdk" --show-sdk-path)" -DCMAKE_OSX_DEPLOYMENT_TARGET="$MIN_IOS"
  target="arm64-apple-ios$MIN_IOS"
  if [[ "$sdk" == iphonesimulator ]]; then target="$target-simulator"; fi
  xcrun --sdk "$sdk" clang -target "$target" -isysroot "$(xcrun --sdk "$sdk" --show-sdk-path)" -I"$WORK/$sdk-install/include" "$ROOT/tests/liblzma_smoke.c" "$WORK/$sdk-install/lib/liblzma.a" -o "$WORK/$sdk-smoke"
  xcrun lipo "$WORK/$sdk-install/lib/liblzma.a" -verify_arch arm64
done
test ! -e "$DIST/liblzma.xcframework" || { echo 'Remove existing dist/liblzma.xcframework before rebuilding'; exit 1; }
xcodebuild -create-xcframework -library "$WORK/iphoneos-install/lib/liblzma.a" -headers "$WORK/iphoneos-install/include" -library "$WORK/iphonesimulator-install/lib/liblzma.a" -headers "$WORK/iphonesimulator-install/include" -output "$DIST/liblzma.xcframework"
for f in "$SRC"/COPYING* "$SRC"/LICENSE*; do if [[ -f "$f" ]]; then cp "$f" "$DIST/licenses/"; elif [[ -d "$f" ]]; then cp -R "$f" "$DIST/licenses/"; fi; done
test -n "$(ls -A "$DIST/licenses")"
{ cat "$WORK/xcode-version.txt"; cmake --version; ninja --version; printf 'XZ %s\nsource sha256 %s\nminimum iOS %s\n' "$VERSION" "$SHA" "$MIN_IOS"; git rev-parse HEAD; xcrun --sdk iphoneos --show-sdk-version; xcrun --sdk iphonesimulator --show-sdk-version; } > "$DIST/build-info.txt"
(cd "$DIST"; find liblzma.xcframework licenses build-info.txt -type f -print0 | xargs -0 shasum -a 256 > SHA256SUMS)
(cd "$DIST"; shasum -a 256 -c SHA256SUMS)
