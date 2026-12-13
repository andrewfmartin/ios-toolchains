#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
WORK="$ROOT/.build/compression"
DIST="$ROOT/dist"
MIN_IOS=16.0
mkdir -p "$WORK"
# Use the proven recipe to produce identical liblzma slices and host test inputs.
bash scripts/build-liblzma.sh
LZMA="$ROOT/.build/liblzma-5.8.5"
fetch() {
  local name="$1" url="$2" sha="$3"
  curl --fail --location --retry 3 "$url" -o "$WORK/$name.tar.gz"
  printf '%s  %s\n' "$sha" "$WORK/$name.tar.gz" | shasum -a 256 -c -
  mkdir -p "$WORK/$name"
  tar -xzf "$WORK/$name.tar.gz" --strip-components=1 -C "$WORK/$name"
}
fetch zstd https://github.com/facebook/zstd/releases/download/v1.5.7/zstd-1.5.7.tar.gz eb33e51f49a15e023950cd7825ca74a4a2b43db8354825ac24fc1b7ee09e6fa3
fetch lz4 https://github.com/lz4/lz4/releases/download/v1.11.1/lz4-1.11.1.tar.gz 683fed08a844ad012196381e40badf80c0bbe4962959761416d41c9e67d77ec7
fetch libarchive https://github.com/libarchive/libarchive/releases/download/v3.8.11/libarchive-3.8.11.tar.gz 900fe9fc7237c2b04f090f3c3648de8fe597525771f5035016537ce2d667d12b
build_slice() {
  local slice="$1" sdk="$2" target="$3" sdkroot p
  sdkroot="$(xcrun --sdk "$sdk" --show-sdk-path)"
  p="$WORK/$slice"
  mkdir -p "$p"
  local -a args=(-G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 "-DCMAKE_OSX_SYSROOT=$sdkroot" -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON)
  if [[ "$slice" != host ]]; then
    args+=(-DCMAKE_SYSTEM_NAME=iOS "-DCMAKE_OSX_DEPLOYMENT_TARGET=$MIN_IOS" -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY)
  fi
  export PKG_CONFIG_LIBDIR="$p/no-pkg-config"
  export PKG_CONFIG_PATH=""
  cmake -S "$WORK/zstd/build/cmake" -B "$p/zstd-build" "${args[@]}" -DZSTD_BUILD_STATIC=ON -DZSTD_BUILD_SHARED=OFF -DZSTD_BUILD_PROGRAMS=OFF -DZSTD_BUILD_TESTS=OFF -DZSTD_BUILD_CONTRIB=OFF -DZSTD_MULTITHREAD_SUPPORT=ON
  cmake --build "$p/zstd-build" --parallel 4
  cmake --install "$p/zstd-build" --prefix "$p/zstd"
  cmake -S "$WORK/lz4/build/cmake" -B "$p/lz4-build" "${args[@]}" -DBUILD_STATIC_LIBS=ON -DLZ4_BUILD_CLI=OFF -DLZ4_BUILD_LEGACY_LZ4C=OFF
  cmake --build "$p/lz4-build" --parallel 4
  cmake --install "$p/lz4-build" --prefix "$p/lz4"
  local lzma="$LZMA/$slice-install"
  test -s "$p/zstd/lib/libzstd.a"
  test -s "$p/lz4/lib/liblz4.a"
  cmake -S "$WORK/libarchive" -B "$p/archive-build" "${args[@]}" \
    -DENABLE_TEST=OFF -DBUILD_TESTING=OFF -DENABLE_TAR=OFF -DENABLE_CPIO=OFF -DENABLE_CAT=OFF -DENABLE_UNZIP=OFF \
    -DENABLE_OPENSSL=OFF -DENABLE_MBEDTLS=OFF -DENABLE_NETTLE=OFF -DENABLE_MD=OFF -DENABLE_LIBB2=OFF -DENABLE_LZO=OFF \
    -DENABLE_LIBXML2=OFF -DENABLE_BSDXML=OFF -DENABLE_EXPAT=OFF -DENABLE_PCREPOSIX=OFF -DENABLE_PCRE2POSIX=OFF -DENABLE_LIBGCC=OFF \
    -DENABLE_ACL=OFF -DENABLE_XATTR=OFF -DENABLE_ICONV=ON \
    -DENABLE_LZMA=ON "-DLIBLZMA_LIBRARY=$lzma/lib/liblzma.a" "-DLIBLZMA_INCLUDE_DIR=$lzma/include" \
    -DENABLE_ZSTD=ON "-DZSTD_LIBRARY=$p/zstd/lib/libzstd.a" "-DZSTD_INCLUDE_DIR=$p/zstd/include" \
    -DENABLE_LZ4=ON "-DLZ4_LIBRARY=$p/lz4/lib/liblz4.a" "-DLZ4_INCLUDE_DIR=$p/lz4/include" \
    -DENABLE_ZLIB=ON "-DZLIB_LIBRARY=$sdkroot/usr/lib/libz.tbd" "-DZLIB_INCLUDE_DIR=$sdkroot/usr/include" \
    -DENABLE_BZip2=ON "-DBZIP2_LIBRARIES=$sdkroot/usr/lib/libbz2.tbd" "-DBZIP2_LIBRARY_RELEASE=$sdkroot/usr/lib/libbz2.tbd" "-DBZIP2_INCLUDE_DIR=$sdkroot/usr/include" \
    -DHAVE_FORK=OFF -DHAVE_VFORK=OFF -DHAVE_POSIX_SPAWNP=OFF
  cmake --build "$p/archive-build" --target archive_static --parallel 4
  cmake --install "$p/archive-build" --prefix "$p/archive"
  test -s "$p/archive/lib/libarchive.a"
  printf 'module CZstd [system] { header "zstd.h" header "zdict.h" export * }\n' > "$p/zstd/include/module.modulemap"
  printf 'module CLZ4 [system] { header "lz4.h" header "lz4hc.h" header "lz4frame.h" export * }\n' > "$p/lz4/include/module.modulemap"
  printf 'module CArchive [system] { header "archive.h" header "archive_entry.h" export * }\n' > "$p/archive/include/module.modulemap"
  for lib in "$p/archive/lib/libarchive.a" "$p/zstd/lib/libzstd.a" "$p/lz4/lib/liblz4.a"; do
    xcrun lipo "$lib" -verify_arch arm64
  done
  xcrun --sdk "$sdk" clang -target "$target" -isysroot "$sdkroot" \
    -I"$p/archive/include" -I"$p/zstd/include" -I"$p/lz4/include" -I"$lzma/include" \
    "$ROOT/tests/compression_smoke.c" "$p/archive/lib/libarchive.a" "$p/zstd/lib/libzstd.a" "$p/lz4/lib/liblz4.a" "$lzma/lib/liblzma.a" \
    -lz -lbz2 -liconv -o "$p/smoke"
  if [[ "$slice" == host ]]; then "$p/smoke"; fi
}
build_slice host macosx arm64-apple-macos
build_slice iphoneos iphoneos arm64-apple-ios16.0
build_slice iphonesimulator iphonesimulator arm64-apple-ios16.0-simulator
for engine in archive zstd lz4; do
  xcodebuild -create-xcframework \
    -library "$WORK/iphoneos/$engine/lib/lib$engine.a" -headers "$WORK/iphoneos/$engine/include" \
    -library "$WORK/iphonesimulator/$engine/lib/lib$engine.a" -headers "$WORK/iphonesimulator/$engine/include" \
    -output "$DIST/lib$engine.xcframework"
done
for source in libarchive zstd lz4; do
  mkdir -p "$DIST/licenses/$source"
  for f in "$WORK/$source"/COPYING* "$WORK/$source"/LICENSE* "$WORK/$source"/lib/LICENSE*; do
    [[ ! -f "$f" ]] || cp "$f" "$DIST/licenses/$source/"
  done
  test -n "$(ls -A "$DIST/licenses/$source")"
done
printf '\nlibarchive 3.8.11\nzstd 1.5.7\nlz4 1.11.1\nExternal subprocess filters disabled; system zlib/bzip2/iconv linked by consumer.\n' >> "$DIST/build-info.txt"
(cd "$DIST"; find . -type f ! -name SHA256SUMS -print0 | xargs -0 shasum -a 256 > SHA256SUMS; shasum -a 256 -c SHA256SUMS)
