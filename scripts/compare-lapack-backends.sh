#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
backend="${1:?backend}"
sdk="${2:?sdk}"
case "$sdk" in
  iphoneos) triple=arm64-apple-ios16.0; platform=IOS;;
  iphonesimulator) triple=arm64-apple-ios16.0-simulator; platform=IOSSIMULATOR;;
  *) exit 2;;
esac
W="$PWD/.build/backend-$backend"
P="$PWD/backend-sdk/$backend/$sdk"
R="$PWD/backend-report/$backend/$sdk"
mkdir -p "$W/driver/bin" "$W/driver/include" "$W/driver/lib/clang/22/lib/ios" "$P" "$R"
root="$PWD/fortran-sdk/$sdk"
mod="$root/include/flang"
runtime="$root/$(cat "$root/runtime-relative-path.txt")"
sysroot="$(xcrun --sdk "$sdk" --show-sdk-path)"
driver="$W/driver/bin/flang"
cp -p fortran-host-compiler/bin/flang "$driver"
ln -s "$mod" "$W/driver/include/flang"
ln -s "$runtime" "$W/driver/lib/clang/22/lib/ios/libflang_rt.runtime.a"
flags="--target=$triple -isysroot $sysroot -I$mod -fintrinsic-modules-path $mod"
case "$backend" in
 reference)
  rev=6ec7f2bc4ecf4c4a93496aa2fa519575bc0e39ca
  git clone --filter=blob:none --no-checkout https://github.com/Reference-LAPACK/lapack.git "$W/src"
  git -C "$W/src" fetch --no-tags origin "$rev"
  git -C "$W/src" checkout --detach FETCH_HEAD
  test "$(git -C "$W/src" rev-parse HEAD)" = "$rev"
  export PKG_CONFIG_PATH="" PKG_CONFIG_LIBDIR="$W/empty"
  mkdir -p "$PKG_CONFIG_LIBDIR"
  cmake -S "$W/src" -B "$W/build" -G Ninja \
    -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_SYSTEM_PROCESSOR=arm64 \
    -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 -DCMAKE_OSX_SYSROOT="$sysroot" \
    -DCMAKE_INSTALL_PREFIX="$P" -DCMAKE_INSTALL_LIBDIR=lib \
    -DCMAKE_C_COMPILER="$(xcrun --sdk "$sdk" --find clang)" -DCMAKE_C_COMPILER_TARGET="$triple" \
    -DCMAKE_Fortran_COMPILER="$driver" -DCMAKE_Fortran_COMPILER_TARGET="$triple" "-DCMAKE_Fortran_FLAGS=$flags" \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DCMAKE_TRY_COMPILE_TARGET_TYPE=EXECUTABLE \
    "-DCMAKE_EXE_LINKER_FLAGS=-L$(dirname "$runtime") -lc++" \
    -DBUILD_SHARED_LIBS=OFF -DBUILD_TESTING=OFF -DBUILD_INDEX64=OFF -DBUILD_DEPRECATED=ON \
    -DUSE_OPTIMIZED_BLAS=OFF -DUSE_OPTIMIZED_LAPACK=OFF -DCBLAS=ON -DLAPACKE=ON \
    -DCMAKE_EXPORT_COMPILE_COMMANDS=ON
  python3 - "$W/build/compile_commands.json" "$driver" <<'PY'
import json,pathlib,sys
entries=json.loads(pathlib.Path(sys.argv[1]).read_text())
names={pathlib.Path(x["file"]).name.lower() for x in entries if sys.argv[2] in x.get("command","")}
assert {"dgesv.f","dsyev.f","dgesvd.f","zgesv.f","dgemm.f"} <= names
PY
  # CBLAS and LAPACKE remain enabled. The executable try-compile allows
  # CMake FortranCInterface to inspect real linked symbols rather than an archive.
  cmake --build "$W/build" --parallel 4
  find "$W/build" -name '*.a' -exec stat -f '%z %N' {} \; > "$R/built-archive-sizes.txt"
  cmake --install "$W/build"
  libs=("$P/lib/liblapack.a" "$P/lib/libblas.a")
  for lib in "${libs[@]}"; do test -s "$lib"; xcrun lipo "$lib" -verify_arch arm64; done
  cp "$W/src/LICENSE" "$P/LICENSE"
  printf '%s\n' "$rev" > "$P/source-revision.txt"
  ;;
 accelerate)
  # iOS 16-compatible, legacy LP64 interface. Do not infer newer symbol coverage.
  libs=(-framework Accelerate)
  ;;
 *) exit 2;;
esac
"$driver" --target="$triple" -isysroot "$sysroot" -I"$mod" -fintrinsic-modules-path "$mod" \
  -c scripts/lapack-backend-probe.f90 -o "$W/probe.o"
xcrun --sdk "$sdk" clang++ -target "$triple" -isysroot "$sysroot" "$W/probe.o" "${libs[@]}" "$runtime" -lm -Wl,-undefined,error -o "$P/lapack-probe"
xcrun vtool -show-build "$P/lapack-probe" | tee "$R/target-link.txt"
grep -E "platform[[:space:]]+$platform$" "$R/target-link.txt"
xcrun otool -L "$P/lapack-probe" | tee "$R/dependencies.txt"
stat -f '%z %N' "$P/lapack-probe" > "$R/linked-size.txt"
find "$P" -name '*.a' -exec stat -f '%z %N' {} \; > "$R/archive-sizes.txt"
(cd "$P"; find . -type f ! -name SHA256SUMS -print0 | xargs -0 shasum -a 256 > SHA256SUMS; shasum -a 256 -c SHA256SUMS)
if [ "$sdk" = iphonesimulator ]; then
  udid="$(xcrun simctl list devices available -j | python3 -c 'import json,sys; d=json.load(sys.stdin)["devices"]; print(next(x["udid"] for k in sorted(d,reverse=True) if ".iOS-" in k for x in d[k] if x.get("isAvailable") and x["name"].startswith("iPhone")))')"
  xcrun simctl boot "$udid" || true
  trap 'xcrun simctl shutdown "$udid" || true' EXIT
  xcrun simctl bootstatus "$udid" -b
  xcrun simctl spawn "$udid" "$P/lapack-probe" | tee "$R/simulator-execution.txt"
  grep -F 'DGESV DSYEV DGESVD ZGESV DGEMM numerical fixtures passed' "$R/simulator-execution.txt"
fi
