#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
W="$PWD/.build/fortran"
D="$PWD/fortran-sdk"
mkdir -p "$W" "$D/reports" "$D/licenses"
exec > >(tee -a "$D/reports/build.log") 2>&1
phase="${1:-all}"
case "$phase" in bootstrap|runtime|all) ;; *) exit 2;; esac
version=22.1.8
base=https://github.com/llvm/llvm-project/releases/download/llvmorg-$version
fetch() {
  local file="$1" digest="$2"
  curl --proto '=https' --proto-redir '=https' -fL --retry 3 "$base/$file" -o "$W/$file"
  printf '%s  %s\n' "$digest" "$W/$file" | shasum -a 256 -c -
}
H="$W/host-build"
S="$W/src"
F="$H/bin/flang"
if [ "$phase" != runtime ]; then
# Build only the native ARM64 host Flang compiler and its required projects
# from the exact source that supplies the target runtime.
fetch llvm-project-22.1.8.src.tar.xz 922f1817a0df7b1489272d18134ee0087a8b068828f87ac63b9861b1a9965888
mkdir "$W/src"
tar -xJf "$W/llvm-project-22.1.8.src.tar.xz" -C "$W/src" --strip-components=1
rm "$W/llvm-project-22.1.8.src.tar.xz"
H="$W/host-build"
S="$W/src"
trap 'rc=$?; echo "ERROR at line $LINENO (exit $rc): $BASH_COMMAND" >&2; df -h . >&2; exit "$rc"' ERR
df -h .
cmake -S "$S/llvm" -B "$H" -G Ninja \
  -DCMAKE_BUILD_TYPE=Release -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DCMAKE_OSX_SYSROOT="$(xcrun --sdk macosx --show-sdk-path)" \
  -DCMAKE_C_COMPILER="$(xcrun --find clang)" -DCMAKE_CXX_COMPILER="$(xcrun --find clang++)" \
  '-DLLVM_ENABLE_PROJECTS=clang;mlir;flang' -DLLVM_TARGETS_TO_BUILD=AArch64 \
  -DLLVM_ENABLE_RUNTIMES= -DFLANG_ENABLE_FLANG_RT=OFF \
  -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF \
  -DLLVM_INCLUDE_DOCS=OFF -DLLVM_ENABLE_ASSERTIONS=OFF -DLLVM_ENABLE_BINDINGS=OFF \
  -DCLANG_INCLUDE_TESTS=OFF -DMLIR_INCLUDE_TESTS=OFF -DFLANG_INCLUDE_TESTS=OFF \
  -DLLVM_ENABLE_ZLIB=OFF -DLLVM_ENABLE_ZSTD=OFF -DLLVM_ENABLE_TERMINFO=OFF \
  -DLLVM_PARALLEL_COMPILE_JOBS=3 -DLLVM_PARALLEL_LINK_JOBS=1
# Do not build the default all target or unrelated LLVM command line tools.
cmake --build "$H" --target flang --parallel 3
F="$H/bin/flang"
if [ ! -x "$F" ]; then
  ls -la "$H/bin"
  echo 'Missing built Flang executable' >&2
  exit 1
fi
"$F" --version | tee "$D/reports/flang-version.txt"
grep -F '22.1.8' "$D/reports/flang-version.txt"
xcrun lipo "$F" -verify_arch arm64
du -h "$F" | tee "$D/reports/host-compiler-size.txt"
xcrun otool -L "$F" | tee "$D/reports/host-compiler-dependencies.txt"
cp "$S/llvm/LICENSE.TXT" "$D/licenses/LLVM-LICENSE.TXT"
# Checkpoint the expensive host compiler, even if the runtime later fails.
mkdir -p "$PWD/fortran-host-compiler/bin"
cp -L "$F" "$PWD/fortran-host-compiler/bin/flang"
cp "$S/llvm/LICENSE.TXT" "$PWD/fortran-host-compiler/LICENSE.TXT"
cp "$D/reports/flang-version.txt" "$PWD/fortran-host-compiler/"
(cd "$PWD/fortran-host-compiler"; shasum -a 256 bin/flang LICENSE.TXT flang-version.txt > SHA256SUMS)
fi
if [ "$phase" = bootstrap ]; then exit 0; fi
test -x "$F"
test -d "$S/runtimes"
trap 'rc=$?; echo "ERROR at line $LINENO (exit $rc): $BASH_COMMAND" >&2; df -h . >&2; exit "$rc"' ERR
# Actual allocatable arrays, matrix multiplication, formatted I/O, C ABI.
cat > "$D/fixture.f90" <<'EOF'
module scientific_probe
  use iso_c_binding
  implicit none
contains
  subroutine solve_probe(result, status) bind(C)
    real(c_double), intent(out) :: result
    integer(c_int), intent(out) :: status
    real(c_double), allocatable :: a(:,:), b(:,:), c(:,:)
    character(len=80) :: text
    integer :: ios
    allocate(a(2,2), b(2,2), c(2,2))
    a = reshape([1.0_c_double, 3.0_c_double, 2.0_c_double, 4.0_c_double], [2,2])
    b = a
    c = matmul(a,b)
    result = sum(c)
    write(text,'(F10.3)',iostat=ios) result
    status = ios
    if (ios == 0 .and. trim(adjustl(text)) /= '54.000') status = 1
    deallocate(a,b,c)
  end subroutine
end module
EOF
cat > "$D/fixture.c" <<'EOF'
#include <math.h>
#include <stdio.h>
extern void solve_probe(double *, int *);
int main(void) {
    double result=0; int status=-1;
    solve_probe(&result,&status);
    printf("Fortran result=%.3f status=%d\n",result,status);
    return status || fabs(result-54.0)>1e-10;
}
EOF
# Build host runtime first and execute real code, then build the two
# independently targeted iOS runtime archives from the same exact source.
for sdk in macosx iphoneos iphonesimulator; do
  triple=arm64-apple-macosx13.0
  case "$sdk" in iphoneos) triple=arm64-apple-ios16.0;; iphonesimulator) triple=arm64-apple-ios16.0-simulator;; esac
  sysroot="$(xcrun --sdk "$sdk" --show-sdk-path)"
  prefix="$D/$sdk"
  if [ "$sdk" = macosx ]; then prefix="$W/host-runtime"; fi
  build="$W/$sdk-build"
  mkdir -p "$prefix" "$W/$sdk-test"
  extra=()
  if [ "$sdk" != macosx ]; then
    extra+=(-DCMAKE_SYSTEM_NAME=iOS -DCMAKE_SYSTEM_PROCESSOR=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0)
  else
    extra+=(-DCMAKE_OSX_DEPLOYMENT_TARGET=13.0)
  fi
  cmake -S "$S/runtimes" -B "$build" -G Ninja \
    -DLLVM_ENABLE_RUNTIMES=flang-rt -DLLVM_BINARY_DIR="$H" \
    -DLLVM_DIR="$H/lib/cmake/llvm" -DClang_DIR="$H/lib/cmake/clang" \
    -DLLVM_DEFAULT_TARGET_TRIPLE="$triple" -DLLVM_RUNTIMES_TARGET="$triple" \
    -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_SYSROOT="$sysroot" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY \
    -DCMAKE_C_COMPILER="$(xcrun --sdk "$sdk" --find clang)" \
    -DCMAKE_CXX_COMPILER="$(xcrun --sdk "$sdk" --find clang++)" \
    -DCMAKE_Fortran_COMPILER="$F" -DCMAKE_Fortran_COMPILER_WORKS=YES \
    -DCMAKE_C_COMPILER_TARGET="$triple" -DCMAKE_CXX_COMPILER_TARGET="$triple" \
    -DCMAKE_Fortran_COMPILER_TARGET="$triple" \
    "-DCMAKE_Fortran_FLAGS=--target=$triple -isysroot $sysroot" \
    -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF \
    -DFLANG_RT_INCLUDE_TESTS=OFF -DFLANG_RT_ENABLE_STATIC=ON -DFLANG_RT_ENABLE_SHARED=OFF \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON "${extra[@]}"
  cmake --build "$build" --parallel 3
  cmake --install "$build"
  # Upstream generates target-dependent intrinsic modules in the runtime build.
  # Locate a single installed module directory and explicitly pass it to Flang.
  find "$prefix" -type f -name '*.mod' -print | tee "$D/reports/$sdk-modules.txt"
  module="$(find "$prefix" -type f -name iso_c_binding.mod -print)"
  if [ ! -f "$module" ]; then
    echo "Expected one installed iso_c_binding.mod for $sdk" >&2
    exit 1
  fi
  moddir="$(dirname "$module")"
  (cd "$W/$sdk-test"; "$F" --target="$triple" -isysroot "$sysroot" -fintrinsic-module-path "$moddir" -O2 -c "$D/fixture.f90" -o fixture.o)
  xcrun vtool -show-build "$W/$sdk-test/fixture.o" | tee "$D/reports/$sdk-object.txt"
  runtime="$(find "$prefix" -type f -name 'libflang_rt.runtime.a' -print)"
  if [ ! -f "$runtime" ]; then find "$prefix" -type f; echo "Missing unique Flang runtime archive" >&2; exit 1; fi
  xcrun lipo "$runtime" -verify_arch arm64
  du -h "$runtime" | tee "$D/reports/$sdk-runtime-size.txt"
  xcrun --sdk "$sdk" clang -target "$triple" -isysroot "$sysroot" -c "$D/fixture.c" -o "$W/$sdk-test/main.o"
  xcrun --sdk "$sdk" clang++ -target "$triple" -isysroot "$sysroot" \
    "$W/$sdk-test/main.o" "$W/$sdk-test/fixture.o" "$runtime" -lm \
    -Wl,-undefined,error -o "$W/$sdk-test/fortran-probe"
  if [ "$sdk" = macosx ]; then
    "$W/$sdk-test/fortran-probe" | tee "$D/reports/host-fixture.txt"
    continue
  fi
  cp "$W/$sdk-test/fortran-probe" "$prefix/fortran-probe"
  xcrun vtool -show-build "$prefix/fortran-probe" | tee "$D/reports/$sdk-link.txt"
  if [ "$sdk" = iphoneos ]; then grep -E 'platform[[:space:]]+IOS$' "$D/reports/$sdk-link.txt"; else grep -E 'platform[[:space:]]+IOSSIMULATOR$' "$D/reports/$sdk-link.txt"; fi
  xcrun otool -L "$prefix/fortran-probe" | tee "$D/reports/$sdk-dependencies.txt"
  rel="${runtime#"$prefix/"}"
  printf '%s\n' "$rel" > "$prefix/runtime-relative-path.txt"
  printf '%s\n' "$triple" > "$prefix/target.txt"
  cp "$W/$sdk-test/fixture.o" "$prefix/fixture.o"
done
cat > "$D/VALIDATION.txt" <<'EOF'
LLVM Flang 22.1.8 built from checksum-pinned source, ARM64 host backend only.
Matching Flang-RT sources. Host Fortran allocatable arrays, matmul, formatted I/O
and C interoperability executed; device and simulator ARM64 iOS 16 fixtures
compiled and linked against their target static runtime with no unresolved symbols.
No simulator or physical iPhone execution; no complete SciPy build; no on-device compiler.
EOF
# build.log is still open; do not hash a file that is actively being appended.
(cd "$D"; find . -type f ! -name SHA256SUMS ! -name build.log -print0 | xargs -0 shasum -a 256 > SHA256SUMS)
