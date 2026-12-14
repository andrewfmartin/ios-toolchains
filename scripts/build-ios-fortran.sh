#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
W="$PWD/.build/fortran"
D="$PWD/fortran-sdk"
mkdir -p "$W" "$D/reports" "$D/licenses"
exec > >(tee "$D/reports/build.log") 2>&1
version=22.1.8
base=https://github.com/llvm/llvm-project/releases/download/llvmorg-$version
fetch() {
  local file="$1" digest="$2"
  curl --proto '=https' --proto-redir '=https' -fL --retry 3 "$base/$file" -o "$W/$file"
  printf '%s  %s\n' "$digest" "$W/$file" | shasum -a 256 -c -
}
# Official LLVM host compiler and exactly matching runtime sources.
fetch LLVM-22.1.8-macOS-ARM64.tar.xz f260f4f7c0d430828a81ae8a3826a1d63fc0963ec2459489308cc23b1f7eab4f
fetch llvm-project-22.1.8.src.tar.xz 922f1817a0df7b1489272d18134ee0087a8b068828f87ac63b9861b1a9965888
mkdir "$W/host" "$W/src"
tar -xJf "$W/LLVM-22.1.8-macOS-ARM64.tar.xz" -C "$W/host" --strip-components=1
tar -xJf "$W/llvm-project-22.1.8.src.tar.xz" -C "$W/src" --strip-components=1
rm "$W/"*.tar.xz
H="$W/host"
S="$W/src"
F="$H/bin/flang"
test -x "$F"
"$F" --version | tee "$D/reports/flang-version.txt"
grep -F '22.1.8' "$D/reports/flang-version.txt"
xcrun lipo "$F" -verify_arch arm64
cp "$S/llvm/LICENSE.TXT" "$D/licenses/LLVM-LICENSE.TXT"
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
# Establish the same compiler's normal host behavior first.
mkdir "$W/host-test"
(cd "$W/host-test"; "$F" -O2 -c "$D/fixture.f90" -o fixture.o
  xcrun --sdk macosx clang -c "$D/fixture.c" -o main.o
  "$F" main.o fixture.o -o probe
  ./probe) | tee "$D/reports/host-fixture.txt"
for sdk in iphoneos iphonesimulator; do
  triple=arm64-apple-ios16.0
  if [ "$sdk" = iphonesimulator ]; then triple=arm64-apple-ios16.0-simulator; fi
  sysroot="$(xcrun --sdk "$sdk" --show-sdk-path)"
  prefix="$D/$sdk"
  build="$W/$sdk-build"
  mkdir -p "$prefix" "$W/$sdk-test"
  # Prove actual Fortran frontend code generation before runtime configuration.
  (cd "$W/$sdk-test"; "$F" --target="$triple" -isysroot "$sysroot" -O2 -c "$D/fixture.f90" -o fixture.o)
  xcrun vtool -show-build "$W/$sdk-test/fixture.o" | tee "$D/reports/$sdk-object.txt"
  # Standalone runtime build documented by LLVM; use matching Flang, and
  # Apple's SDK with target flags for every language. Static archive only.
  cmake -S "$S/runtimes" -B "$build" -G Ninja \
    -DLLVM_ENABLE_RUNTIMES=flang-rt -DLLVM_BINARY_DIR="$H" \
    -DLLVM_DIR="$H/lib/cmake/llvm" -DClang_DIR="$H/lib/cmake/clang" \
    -DLLVM_DEFAULT_TARGET_TRIPLE="$triple" -DLLVM_RUNTIMES_TARGET="$triple" \
    -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_SYSTEM_PROCESSOR=arm64 \
    -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 \
    -DCMAKE_OSX_SYSROOT="$sysroot" -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="$prefix" -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY \
    -DCMAKE_C_COMPILER="$H/bin/clang" -DCMAKE_CXX_COMPILER="$H/bin/clang++" \
    -DCMAKE_Fortran_COMPILER="$F" -DCMAKE_Fortran_COMPILER_WORKS=YES \
    -DCMAKE_C_COMPILER_TARGET="$triple" -DCMAKE_CXX_COMPILER_TARGET="$triple" \
    -DCMAKE_Fortran_COMPILER_TARGET="$triple" \
    "-DCMAKE_Fortran_FLAGS=--target=$triple -isysroot $sysroot" \
    -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF \
    -DFLANG_RT_INCLUDE_TESTS=OFF -DFLANG_RT_ENABLE_STATIC=ON -DFLANG_RT_ENABLE_SHARED=OFF \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON
  cmake --build "$build" --parallel 4
  cmake --install "$build"
  runtime="$(find "$prefix" -type f -name 'libflang_rt.runtime.a' -print)"
  test -n "$runtime"; test -f "$runtime"
  xcrun lipo "$runtime" -verify_arch arm64
  xcrun vtool -show-build "$W/$sdk-test/fixture.o"
  # Real target linkage, no unresolved-symbol escape and no host runtime.
  xcrun --sdk "$sdk" clang -target "$triple" -isysroot "$sysroot" -c "$D/fixture.c" -o "$W/$sdk-test/main.o"
  xcrun --sdk "$sdk" clang++ -target "$triple" -isysroot "$sysroot" \
    "$W/$sdk-test/main.o" "$W/$sdk-test/fixture.o" "$runtime" -lm \
    -Wl,-undefined,error -o "$prefix/fortran-probe"
  xcrun vtool -show-build "$prefix/fortran-probe" | tee "$D/reports/$sdk-link.txt"
  if [ "$sdk" = iphoneos ]; then grep -E 'platform[[:space:]]+IOS$' "$D/reports/$sdk-link.txt"; else grep -E 'platform[[:space:]]+IOSSIMULATOR$' "$D/reports/$sdk-link.txt"; fi
  xcrun otool -L "$prefix/fortran-probe" | tee "$D/reports/$sdk-dependencies.txt"
  # Preserve a relocatable runtime path and a target-specific compiler wrapper.
  rel="${runtime#"$prefix/"}"
  printf '%s\n' "$rel" > "$prefix/runtime-relative-path.txt"
  printf '%s\n' "$triple" > "$prefix/target.txt"
  cp "$W/$sdk-test/fixture.o" "$prefix/fixture.o"
done
cat > "$D/VALIDATION.txt" <<'EOF'
LLVM Flang 22.1.8 from the checksum-pinned official macOS ARM64 release.
Matching Flang-RT sources. Host Fortran allocatable arrays, matmul, formatted I/O
and C interoperability executed; device and simulator ARM64 iOS 16 fixtures
compiled and linked against their target static runtime with no unresolved symbols.
No simulator or physical iPhone execution; no complete SciPy build; no on-device compiler.
EOF
# build.log is still open; do not hash a file that is actively being appended.
(cd "$D"; find . -type f ! -name SHA256SUMS ! -name build.log -print0 | xargs -0 shasum -a 256 > SHA256SUMS)
