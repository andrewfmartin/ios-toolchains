#!/usr/bin/env bash
# Build original Fortran LAPACK, with the verified matching Flang runtime.
set -euo pipefail
cd "$(dirname "$0")/.."
sdk="${1:?target required}"
case "$sdk" in
  iphoneos) triple=arm64-apple-ios16.0; platform=IOS;;
  iphonesimulator) triple=arm64-apple-ios16.0-simulator; platform=IOSSIMULATOR;;
  *) exit 2;;
esac
W="$PWD/.build/openblas-fortran"
R="$PWD/openblas-fortran-report/$sdk"
P="$PWD/openblas-fortran-sdk/$sdk"
mkdir -p "$W" "$R" "$P"
sysroot="$(xcrun --sdk "$sdk" --show-sdk-path)"
sdkroot="$PWD/fortran-sdk/$sdk"
mod="$sdkroot/include/flang"
runtime="$sdkroot/$(cat "$sdkroot/runtime-relative-path.txt")"
test -s "$runtime"
test -s "$mod/iso_c_binding.mod"
# Copy the actual executable, not a symlink to the macOS intrinsic-module root.
driver="$W/driver/bin/flang"
mkdir -p "$W/driver/bin" "$W/driver/include" "$W/driver/lib/clang/22/lib/ios"
cp -p fortran-host-compiler/bin/flang "$driver"
ln -s "$mod" "$W/driver/include/flang"
ln -s "$runtime" "$W/driver/lib/clang/22/lib/ios/libflang_rt.runtime.a"
"$driver" --version | tee "$R/compiler.txt"
grep -F '22.1.8' "$R/compiler.txt"
f_flags="--target=$triple -isysroot $sysroot -I$mod -fintrinsic-modules-path $mod"
# Real compilation and link before OpenBLAS configuration.
cat > "$W/probe.f90" <<'EOF'
subroutine flang_probe(x) bind(C)
  use, intrinsic :: iso_c_binding
  real(c_double), intent(out) :: x
  real(c_double), allocatable :: a(:)
  allocate(a(2))
  a = [2.0_c_double, 3.0_c_double]
  x = sum(a)
  deallocate(a)
end subroutine
EOF
cat > "$W/probe.c" <<'EOF'
extern void flang_probe(double *);
int main(void){double x=0; flang_probe(&x); return x!=5.0;}
EOF
"$driver" --target="$triple" -isysroot "$sysroot" -I"$mod" -fintrinsic-modules-path "$mod" -c "$W/probe.f90" -o "$W/probe.o"
xcrun --sdk "$sdk" clang -target "$triple" -isysroot "$sysroot" -c "$W/probe.c" -o "$W/probe-main.o"
xcrun --sdk "$sdk" clang++ -target "$triple" -isysroot "$sysroot" "$W/probe-main.o" "$W/probe.o" "$runtime" -lm -Wl,-undefined,error -o "$W/probe"
xcrun vtool -show-build "$W/probe" | tee "$R/flang-link.txt"
grep -E "platform[[:space:]]+$platform$" "$R/flang-link.txt"
# Identical source revision as the preserved C-LAPACK variant, no fallback.
revision=e0166008be8e466242aa76b2ff75ce3f0fbf574a
git clone --filter=blob:none --no-checkout https://github.com/OpenMathLib/OpenBLAS.git "$W/src"
git -C "$W/src" fetch --no-tags origin "$revision"
git -C "$W/src" checkout --detach FETCH_HEAD
test "$(git -C "$W/src" rev-parse HEAD)" = "$revision"
printf '%s\n' "$revision" > "$R/source-revision.txt"
export PKG_CONFIG_PATH="" PKG_CONFIG_LIBDIR="$W/empty"
mkdir -p "$PKG_CONFIG_LIBDIR"
cmake -S "$W/src" -B "$W/build" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_SYSTEM_PROCESSOR=arm64 \
  -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 \
  -DCMAKE_OSX_SYSROOT="$sysroot" -DCMAKE_INSTALL_PREFIX="$P" -DCMAKE_INSTALL_LIBDIR=lib \
  -DCMAKE_C_COMPILER="$(xcrun --sdk "$sdk" --find clang)" \
  -DCMAKE_CXX_COMPILER="$(xcrun --sdk "$sdk" --find clang++)" \
  -DCMAKE_C_COMPILER_TARGET="$triple" -DCMAKE_CXX_COMPILER_TARGET="$triple" \
  -DCMAKE_Fortran_COMPILER="$driver" -DCMAKE_Fortran_COMPILER_TARGET="$triple" \
  "-DCMAKE_Fortran_FLAGS=$f_flags" "-DCMAKE_EXE_LINKER_FLAGS=-L$(dirname "$runtime") -lc++" \
  -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
  "-DCMAKE_FIND_ROOT_PATH=$sysroot;$sdkroot" -DCMAKE_FIND_ROOT_PATH_MODE_LIBRARY=ONLY \
  -DCMAKE_FIND_ROOT_PATH_MODE_INCLUDE=ONLY -DCMAKE_FIND_ROOT_PATH_MODE_PACKAGE=ONLY \
  -DCMAKE_FIND_ROOT_PATH_MODE_PROGRAM=NEVER -DCMAKE_EXPORT_COMPILE_COMMANDS=ON \
  -DTARGET=ARMV8 -DDYNAMIC_ARCH=OFF -DNOFORTRAN=OFF -DC_LAPACK=OFF \
  -DBUILD_WITHOUT_LAPACK=OFF -DBUILD_WITHOUT_LAPACKE=OFF -DBUILD_STATIC_LIBS=ON \
  -DBUILD_SHARED_LIBS=OFF -DUSE_THREAD=OFF -DUSE_OPENMP=OFF -DINTERFACE64=OFF \
  -DBUILD_TESTING=OFF -DBUILD_BENCHMARKS=OFF
# Prove original Fortran sources are actually configured, not C translations.
python3 - "$W/build/compile_commands.json" "$driver" <<'PY'
import json,pathlib,sys
entries=json.loads(pathlib.Path(sys.argv[1]).read_text())
wanted={"dsyev.f","dgesvd.f","zheev.f"}
found={pathlib.Path(e["file"]).name.lower() for e in entries if sys.argv[2] in e.get("command","")}
if not wanted <= found:
    raise RuntimeError("Original LAPACK Fortran sources not configured: "+str(wanted-found))
if not any(pathlib.Path(e["file"]).name.lower()=="dgesv.c" for e in entries):
    raise RuntimeError("Missing upstream optimized DGESV implementation")
print("Confirmed original Fortran DSYEV, DGESVD, ZHEEV and upstream optimized DGESV")
PY
cp "$W/build/CMakeCache.txt" "$R/CMakeCache.txt"
# Build the actual SDK target first. The default ALL target includes upstream
# test executables even with BUILD_TESTING=OFF. Preserve the library before
# separately testing it with the common fixture.
cmake --build "$W/build" --target openblas_static --parallel 4
test -s "$W/build/lib/libopenblas.a"
stat -f '%z %N' "$W/build/lib/libopenblas.a" > "$R/built-archive-size.txt"
mkdir -p "$P/lib"
cp "$W/build/lib/libopenblas.a" "$P/lib/libopenblas.a"
cmake --install "$W/build"
lib="$P/lib/libopenblas.a"
test -s "$lib"
xcrun lipo "$lib" -verify_arch arm64
xcrun ar -t "$lib" > "$R/archive-members.txt"
xcrun nm -u "$lib" > "$R/undefined-symbols.txt"
xcrun nm -gU "$lib" > "$R/defined-symbols.txt"
for routine in dgesv dsyev dgesvd zheev zgesv dgemm; do
  grep -Eq "[[:space:]]T[[:space:]]_${routine}_$" "$R/defined-symbols.txt"
done
# Real LAPACK numerical fixture, including eigenvalues and solve.
cp scripts/lapack-backend-probe.f90 "$W/lapack-probe.f90"
"$driver" --target="$triple" -isysroot "$sysroot" -I"$mod" -fintrinsic-modules-path "$mod" -c "$W/lapack-probe.f90" -o "$W/lapack-probe.o"
# Flang emits the program entry through its runtime; use explicit runtime
# and Apple's target linker, as in the validated Flang SDK.
xcrun --sdk "$sdk" clang++ -target "$triple" -isysroot "$sysroot" "$W/lapack-probe.o" "$lib" "$runtime" -lm -Wl,-undefined,error -o "$P/lapack-probe"
xcrun vtool -show-build "$P/lapack-probe" | tee "$R/target-link.txt"
grep -E "platform[[:space:]]+$platform$" "$R/target-link.txt"
xcrun otool -L "$P/lapack-probe" | tee "$R/dependencies.txt"
stat -f '%z %N' "$P/lapack-probe" > "$R/linked-size.txt"
find "$P" -name '*.a' -exec stat -f '%z %N' {} \; > "$R/archive-sizes.txt"
mkdir -p "$P/licenses"
cp "$W/src/LICENSE" "$P/licenses/OpenBLAS-LICENSE"
printf '%s\n' "$revision" > "$P/source-revision.txt"
printf '%s\n' 'Original Fortran LAPACK, OpenBLAS 0.3.34 LP64, serial CPU, no OpenMP. Matching Flang-RT 22.1.8 must be linked separately. Target fixture compiled and linked; physical device not executed.' > "$P/VALIDATION.txt"
(cd "$P"; find . -type f ! -name SHA256SUMS -print0 | xargs -0 shasum -a 256 > SHA256SUMS; shasum -a 256 -c SHA256SUMS)
