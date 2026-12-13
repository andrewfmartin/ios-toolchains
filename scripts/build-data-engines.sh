#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
WORK="$ROOT/.build/data-engines"
DIST="$ROOT/dist-data"
mkdir -p "$WORK/src" "$DIST/licenses"
fetch() {
  local name="$1" url="$2" sum="$3" alg="$4"
  curl --proto '=https' --proto-redir '=https' -fL --retry 2 "$url" -o "$WORK/$name.tar.gz"
  printf '%s  %s\n' "$sum" "$WORK/$name.tar.gz" | shasum -a "$alg" -c -
  mkdir -p "$WORK/src/$name"
  tar -xzf "$WORK/$name.tar.gz" --strip-components=1 -C "$WORK/src/$name"
}
fetch pcre2 https://github.com/PCRE2Project/pcre2/releases/download/pcre2-10.48/pcre2-10.48.tar.gz ebcc25aadf2a51fa1fefa9b8bc9e7a79b3dae86870a0f1152a22e42befd46888 256
fetch xxhash https://github.com/Cyan4973/xxHash/archive/v0.8.3.tar.gz aae608dfe8213dfd05d909a57718ef82f30722c392344583d3f39050c7f29a80 256
fetch deflate https://github.com/ebiggers/libdeflate/releases/download/v1.26/libdeflate-1.26.tar.gz 125856d4656e0feab660f94842f835923410c9281fedbcee64598c918da42b5a 256
fetch nanoarrow https://archive.apache.org/dist/arrow/apache-arrow-nanoarrow-0.8.0/apache-arrow-nanoarrow-0.8.0.tar.gz 98f9f4c8dada0175e39e02d2baa01d0f63ad94636925cd289cbffa423de26bf0ede437aaa1ec10ff91e7d375e72cfddd950d040602520ab7891ab4c6337ce4f7 512
mkdir -p "$WORK/src/simdjson"
for spec in 'simdjson.cpp f22871a7a0205bceb721620015e616bfad571f110f1b35e4bc1c65d459c55302' 'simdjson.h c2bd73e053456b3095dfa583c599ae223c17a5c980932ba3ab9b2ff8ddf48560'; do
  read -r file sum <<< "$spec"
  curl --proto '=https' --proto-redir '=https' -fL --retry 2 "https://github.com/simdjson/simdjson/releases/download/v5.4.1/$file" -o "$WORK/src/simdjson/$file"
  printf '%s  %s\n' "$sum" "$WORK/src/simdjson/$file" | shasum -a 256 -c -
done
curl -fL --retry 2 https://raw.githubusercontent.com/simdjson/simdjson/v5.4.1/LICENSE -o "$WORK/src/simdjson/LICENSE"
build() {
  local name="$1" sdk="$2" target="$3" p="$WORK/$1" sdkroot
  sdkroot="$(xcrun --sdk "$sdk" --show-sdk-path)"
  local -a flags=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 "-DCMAKE_OSX_SYSROOT=$sdkroot" -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON)
  if [[ "$name" != host ]]; then
    flags+=(-DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0)
  fi
  export PKG_CONFIG_PATH="" PKG_CONFIG_LIBDIR="$p/no-pkg-config"
  for engine in pcre2 deflate nanoarrow; do
    local -a extra=()
    case "$engine" in
      pcre2) extra=(-DPCRE2_SUPPORT_JIT=OFF -DPCRE2_BUILD_PCRE2_8=ON -DPCRE2_BUILD_PCRE2_16=OFF -DPCRE2_BUILD_PCRE2_32=OFF -DPCRE2_BUILD_PCRE2GREP=OFF -DPCRE2_BUILD_TESTS=OFF);;
      deflate) extra=(-DLIBDEFLATE_BUILD_SHARED_LIB=OFF -DLIBDEFLATE_BUILD_GZIP=OFF -DLIBDEFLATE_BUILD_TESTS=OFF);;
      nanoarrow) extra=(-DNANOARROW_INSTALL_SHARED=OFF -DNANOARROW_IPC=OFF -DNANOARROW_DEVICE=OFF -DNANOARROW_BUILD_TESTS=OFF -DNANOARROW_NAMESPACE=BLIData);;
    esac
    cmake -S "$WORK/src/$engine" -B "$p/$engine-build" "${flags[@]}" "${extra[@]}"
    cmake --build "$p/$engine-build" --parallel 4
    cmake --install "$p/$engine-build" --prefix "$p/$engine"
  done
  for engine in xxhash simdjson; do mkdir -p "$p/$engine/lib" "$p/$engine/include"; done
  xcrun --sdk "$sdk" clang -target "$target" -isysroot "$sdkroot" -O2 -c "$WORK/src/xxhash/xxhash.c" -o "$p/xxhash.o"
  xcrun ar rcs "$p/xxhash/lib/libxxhash.a" "$p/xxhash.o"
  cp "$WORK/src/xxhash/xxhash.h" "$p/xxhash/include/"
  xcrun --sdk "$sdk" clang++ -target "$target" -isysroot "$sdkroot" -std=c++20 -O2 -c "$WORK/src/simdjson/simdjson.cpp" -o "$p/simdjson.o"
  xcrun ar rcs "$p/simdjson/lib/libsimdjson.a" "$p/simdjson.o"
  cp "$WORK/src/simdjson/simdjson.h" "$p/simdjson/include/"
  xcrun --sdk "$sdk" clang++ -target "$target" -isysroot "$sdkroot" -std=c++20 \
    -I"$p/pcre2/include" -I"$p/deflate/include" -I"$p/nanoarrow/include" -I"$p/xxhash/include" -I"$p/simdjson/include" \
    "$ROOT/tests/data_engines_smoke.cpp" "$p/pcre2/lib/libpcre2-8.a" "$p/deflate/lib/libdeflate.a" "$p/nanoarrow/lib/libnanoarrow_static.a" "$p/xxhash/lib/libxxhash.a" "$p/simdjson/lib/libsimdjson.a" -o "$p/smoke"
  if [[ "$name" == host ]]; then "$p/smoke"; fi
}
build host macosx arm64-apple-macos
build iphoneos iphoneos arm64-apple-ios16.0
build iphonesimulator iphonesimulator arm64-apple-ios16.0-simulator
for spec in 'pcre2 pcre2-8' 'deflate deflate' 'nanoarrow nanoarrow_static' 'xxhash xxhash' 'simdjson simdjson'; do
  read -r engine lib <<< "$spec"
  for slice in iphoneos iphonesimulator; do
    xcrun lipo "$WORK/$slice/$engine/lib/lib$lib.a" -verify_arch arm64
  done
  xcodebuild -create-xcframework \
    -library "$WORK/iphoneos/$engine/lib/lib$lib.a" -headers "$WORK/iphoneos/$engine/include" \
    -library "$WORK/iphonesimulator/$engine/lib/lib$lib.a" -headers "$WORK/iphonesimulator/$engine/include" \
    -output "$DIST/lib$lib.xcframework"
  mkdir -p "$DIST/licenses/$engine"
  for f in "$WORK/src/$engine"/LICENSE* "$WORK/src/$engine"/COPYING* "$WORK/src/$engine"/NOTICE*; do
    [[ ! -f "$f" ]] || cp "$f" "$DIST/licenses/$engine/"
  done
  test -n "$(ls -A "$DIST/licenses/$engine")"
done
printf '%s\n' 'PCRE2 10.48 (8-bit, no JIT)' 'libdeflate 1.26' 'nanoarrow 0.8.0 (core only, prefixed symbols)' 'xxHash 0.8.3' 'simdjson 5.4.1' > "$DIST/build-info.txt"
(cd "$DIST"; find . -type f ! -name SHA256SUMS -print0 | xargs -0 shasum -a 256 > SHA256SUMS; shasum -a 256 -c SHA256SUMS)
