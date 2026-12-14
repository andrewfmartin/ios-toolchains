#!/usr/bin/env bash
# Only rebuild four Arrow ExternalProjects. Do not compile Arrow core or Python.
set -euo pipefail
cd "$(dirname "$0")/.."
sdk="${1:?sdk}"
case "$sdk" in iphoneos|iphonesimulator) ;; *) exit 2;; esac
root="$(xcrun --sdk "$sdk" --show-sdk-path)"
w="$PWD/.build/arrow-repair"
mkdir -p "$w" science-report
src="$w/source"
b="$w/$sdk-build"
old="$PWD/.build/science/$sdk/arrow26"
test -f "$old/lib/libarrow_bundled_dependencies.a"
if [ ! -d "$src/.git" ]; then
  git init "$src"
  git -C "$src" fetch --depth 1 https://github.com/apache/arrow.git 9e5d6978e9acf372cc989aaaf94e863fe8582c90
  git -C "$src" checkout --detach FETCH_HEAD
  test "$(git -C "$src" rev-parse HEAD)" = 9e5d6978e9acf372cc989aaaf94e863fe8582c90
  python3 scripts/patch-arrow26-boost.py "$src/cpp/cmake_modules/ThirdpartyToolchain.cmake" "$PWD/scripts/patch-boost-locale.cmake"
  python3 scripts/patch-arrow26-deployment.py "$src/cpp/cmake_modules/ThirdpartyToolchain.cmake"
fi
python3 scripts/repair-arrow26-bundled.py "$old/lib/libarrow_bundled_dependencies.a" --sdk "$sdk" --report "science-report/$sdk-arrow-repair-plan.json"
export PKG_CONFIG_PATH="" PKG_CONFIG_LIBDIR="$w/empty"
mkdir -p "$PKG_CONFIG_LIBDIR"
cmake -S "$src/cpp" -B "$b" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_SYSTEM_PROCESSOR=arm64 -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 "-DCMAKE_OSX_SYSROOT=$root" "-DCMAKE_INSTALL_PREFIX=$w/$sdk-install" -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON "-DCMAKE_FIND_ROOT_PATH=$root;$PWD/.build/science/$sdk" -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_PROGRAM=NEVER \
  -DARROW_BUILD_STATIC=ON -DARROW_BUILD_SHARED=OFF -DARROW_PARQUET=ON -DARROW_IPC=ON -DARROW_COMPUTE=ON -DARROW_ACERO=ON -DARROW_FILESYSTEM=ON -DARROW_DATASET=ON -DARROW_CSV=ON -DARROW_JSON=ON -DARROW_BUILD_TESTS=OFF -DARROW_BUILD_UTILITIES=OFF -DARROW_BUILD_BENCHMARKS=OFF -DARROW_JEMALLOC=OFF -DARROW_MIMALLOC=OFF -DARROW_WITH_ZLIB=ON -DARROW_WITH_ZSTD=ON -DARROW_WITH_LZ4=ON -DARROW_WITH_SNAPPY=ON -DARROW_WITH_BROTLI=OFF -DARROW_WITH_BZ2=OFF -DARROW_DEPENDENCY_SOURCE=BUNDLED -DARROW_DEPENDENCY_USE_SHARED=OFF -DARROW_SIMD_LEVEL=NONE -DARROW_RUNTIME_SIMD_LEVEL=NONE -DARROW_WITH_BACKTRACE=OFF -DARROW_WITH_OPENSSL=OFF -DARROW_S3=OFF -DARROW_FLIGHT=OFF -DARROW_GCS=OFF -DARROW_AZURE=OFF
cmake --build "$b" --target utf8proc_ep zstd_ep zlib_ep snappy_ep --parallel 4
out="$PWD/arrow-repair-candidate/$sdk"
mkdir -p "$out"
python3 scripts/repair-arrow26-bundled.py "$old/lib/libarrow_bundled_dependencies.a" --sdk "$sdk" --report "$out/repair.json" --output "$out/libarrow_bundled_dependencies.a" -- \
  "$b/utf8proc_ep-install/lib/libutf8proc.a" \
  "$b/zstd_ep-install/lib/libzstd.a" \
  "$b/zlib_ep/src/zlib_ep-install/lib/libz.a" \
  "$b/snappy_ep/src/snappy_ep-install/lib/libsnappy.a"
python3 scripts/verify-ios-static-archives.py "$out" --sdk "$sdk" --report "$out/target-audit.json"
# Force all archive members into a temporary strict dylib link, so missing
# dependency exports and incompatible deployment warnings cannot hide.
target=arm64-apple-ios16.0
if [ "$sdk" = iphonesimulator ]; then target="$target-simulator"; fi
libs=()
for lib in libarrow.a libarrow_compute.a libarrow_acero.a libarrow_dataset.a libparquet.a; do
  libs+=("-Wl,-force_load,$old/lib/$lib")
done
xcrun --sdk "$sdk" clang++ -target "$target" -isysroot "$root" -dynamiclib "${libs[@]}" "-Wl,-force_load,$out/libarrow_bundled_dependencies.a" -Wl,-undefined,error -Wl,-fatal_warnings -framework CoreFoundation -lm -o "$w/$sdk-arrow-strict.dylib" 2>&1 | tee "$out/strict-link.txt"
xcrun vtool -show-build "$w/$sdk-arrow-strict.dylib" | tee "$out/strict-link-platform.txt"
xcrun otool -L "$w/$sdk-arrow-strict.dylib" | tee "$out/strict-link-deps.txt"
echo "Strict force-loaded Arrow link succeeded. Runtime and Python binding tests pending." | tee "$out/validation.txt"
