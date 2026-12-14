#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
W="$PWD/.build/fortran"
D="$PWD/fortran-sdk"
mkdir -p "$W" "$D/reports" "$D/licenses"
exec > >(tee -a "$D/reports/build.log") 2>&1
phase="${1:-all}"
case "$phase" in bootstrap|runtime|all|resume) ;; *) exit 2;; esac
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
# Keep this CPU-only interface list in one place, shared by preflight and runtime.
modules=(__fortran_builtins __fortran_type_info __fortran_ieee_exceptions iso_c_binding iso_fortran_env_impl iso_fortran_env ieee_arithmetic ieee_exceptions ieee_features flang_debug)
if [ "$phase" != runtime ]; then
# Build only the native ARM64 host Flang compiler and its required projects
# from the exact source that supplies the target runtime.
fetch llvm-project-22.1.8.src.tar.xz 922f1817a0df7b1489272d18134ee0087a8b068828f87ac63b9861b1a9965888
mkdir "$W/src"
tar -xJf "$W/llvm-project-22.1.8.src.tar.xz" -C "$W/src" --strip-components=1
rm "$W/llvm-project-22.1.8.src.tar.xz"
# Reject missing pinned sources, SDKs and changed patch anchors before the
# expensive compiler bootstrap, rather than discovering them hours later.
for name in "${modules[@]}"; do
  test -s "$S/flang/module/$name.f90"
done
test -s "$S/flang/include/flang/ISO_Fortran_binding.h"
test -s "$S/runtimes/CMakeLists.txt"
grep -F 'add_custom_target(module_files' "$S/flang/tools/f18/CMakeLists.txt"
grep -F -- 'fintrinsic-modules-path' "$S/clang/include/clang/Options/Options.td"
python3 - "$S/flang-rt/cmake/modules/AddFlangRT.cmake" <<'PY'
import pathlib, sys
anchor = '$<$<COMPILE_LANGUAGE:CXX>:${DARWIN_osx_BUILTIN_MIN_VER_FLAG} -D_POSIX_C_SOURCE=200809>'
if pathlib.Path(sys.argv[1]).read_text().count(anchor) != 1:
    raise SystemExit("Pinned Flang-RT Darwin flag anchor changed")
PY
for sdk in macosx iphoneos iphonesimulator; do
  test -d "$(xcrun --sdk "$sdk" --show-sdk-path)"
done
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
if [ "$phase" = resume ]; then
  # Regenerate build-tree metadata, not compiler objects.
  mkdir -p "$H/bin"
  cp "$PWD/fortran-host-compiler/bin/flang" "$H/bin/flang"
  chmod 755 "$H/bin/flang"
  cmp "$PWD/fortran-host-compiler/bin/flang" "$H/bin/flang"
else
  cmake --build "$H" --target flang --parallel 3
fi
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
if [ "$phase" != resume ]; then
mkdir -p "$PWD/fortran-host-compiler/bin"
cp -L "$F" "$PWD/fortran-host-compiler/bin/flang"
cp "$S/llvm/LICENSE.TXT" "$PWD/fortran-host-compiler/LICENSE.TXT"
cp "$D/reports/flang-version.txt" "$D/reports/host-compiler-dependencies.txt" "$PWD/fortran-host-compiler/"
printf '%s\n' 'llvm-project-22.1.8.src.tar.xz 922f1817a0df7b1489272d18134ee0087a8b068828f87ac63b9861b1a9965888' > "$PWD/fortran-host-compiler/SOURCE.txt"
(cd "$PWD/fortran-host-compiler"; shasum -a 256 bin/flang LICENSE.TXT flang-version.txt host-compiler-dependencies.txt SOURCE.txt > SHA256SUMS)
# Artifact ZIP does not preserve Unix executable permissions; archive the checkpoint.
tar -czf "$PWD/fortran-host-compiler.tar.gz" -C "$PWD" fortran-host-compiler
shasum -a 256 fortran-host-compiler.tar.gz > fortran-host-compiler.tar.gz.sha256
fi
fi
if [ "$phase" = bootstrap ]; then exit 0; fi
test -x "$F"
test -d "$S/runtimes"
# Check driver options against the executable we actually built.
"$F" --help > "$D/reports/flang-driver-help.txt"
grep -F -- '-fintrinsic-modules-path' "$D/reports/flang-driver-help.txt"
grep -F -- '-module-dir' "$D/reports/flang-driver-help.txt"
trap 'rc=$?; echo "ERROR at line $LINENO (exit $rc): $BASH_COMMAND" >&2; df -h . >&2; exit "$rc"' ERR
# LLVM 22.1.8 generates builtin interfaces in flang/tools/f18, not Flang-RT.
# Build the exact upstream module target once for the native host.
if [ "$phase" = resume ]; then
  # Avoid Ninja rebuilding Flang as a dependency of module_files.
  hostmod="$H/include/flang"
  mkdir -p "$hostmod"
  hostsysroot="$(xcrun --sdk macosx --show-sdk-path)"
  for name in "${modules[@]}"; do
    "$F" --target=arm64-apple-macosx13.0 -isysroot "$hostsysroot" -cpp -fsyntax-only \
      -I"$hostmod" -fintrinsic-modules-path "$hostmod" -module-dir "$hostmod" \
      "$S/flang/module/$name.f90"
    test -s "$hostmod/$name.mod"
  done
else
  cmake --build "$H" --target module_files --parallel 3
fi
test -s "$H/include/flang/iso_c_binding.mod"
# The pinned upstream runtime adds a macOS 10.7 minimum even on iOS.
# Use the explicit CMake SDK and target deployment flags instead.
python3 - "$S/flang-rt/cmake/modules/AddFlangRT.cmake" <<'PY'
import pathlib, sys
p=pathlib.Path(sys.argv[1])
s=p.read_text()
old='$<$<COMPILE_LANGUAGE:CXX>:${DARWIN_osx_BUILTIN_MIN_VER_FLAG} -D_POSIX_C_SOURCE=200809>'
new='$<$<COMPILE_LANGUAGE:CXX>:-D_POSIX_C_SOURCE=200809>'
if s.count(old) != 1:
    raise SystemExit("Pinned Flang-RT Darwin flag anchor changed")
p.write_text(s.replace(old,new))
PY
printf '%s\n' 'Removed upstream unconditional macOS minimum flag; CMake supplies each SDK deployment target.' > "$D/reports/source-patch.txt"
python3 scripts/patch-flang-ios-execute.py "$S/flang-rt/lib/runtime/execute.cpp"
printf '%s\n' 'iOS EXECUTE_COMMAND_LINE reports CMDSTAT=-1 (unsupported), or terminates with a genuine runtime error when CMDSTAT is absent; host path unchanged.' >> "$D/reports/source-patch.txt"
# Actual allocatable arrays, matrix multiplication, formatted I/O, C ABI.
cat > "$D/fixture.f90" <<'EOF'
module scientific_probe
  use, intrinsic :: iso_c_binding
  use, intrinsic :: iso_fortran_env, only: real64
  use, intrinsic :: ieee_arithmetic, only: ieee_is_finite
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
    if (.not. ieee_is_finite(result) .or. c_double /= real64) status = 2
    deallocate(a,b,c)
  end subroutine
  subroutine command_probe(expected, result) bind(C)
    integer(c_int), value :: expected
    integer(c_int), intent(out) :: result
    integer :: cmd_status, exit_status
    character(len=120) :: message
    result = 0
    exit_status = -99
    message = ''
    call execute_command_line('true', wait=.true., exitstat=exit_status, &
        cmdstat=cmd_status, cmdmsg=message)
    print *, 'Synchronous CMDSTAT=', cmd_status, ' CMDMSG=', trim(message)
    if (cmd_status /= expected) result = 1
    if (expected == 0 .and. exit_status /= 0) result = 2
    if (expected == -1 .and. (len_trim(message) == 0 .or. exit_status /= -99)) result = 3
    if (expected == -1) then
      message = ''
      call execute_command_line('true', wait=.false., cmdstat=cmd_status, cmdmsg=message)
      print *, 'Asynchronous CMDSTAT=', cmd_status, ' CMDMSG=', trim(message)
      if (cmd_status /= -1 .or. len_trim(message) == 0) result = 4
    end if
  end subroutine
  subroutine command_fatal_probe() bind(C)
    call execute_command_line('true')
  end subroutine
end module
EOF
cat > "$D/fixture.c" <<'EOF'
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "ISO_Fortran_binding.h"
#include <TargetConditionals.h>
extern void solve_probe(double *, int *);
extern void command_probe(int, int *);
extern void command_fatal_probe(void);
int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "--fatal-command") == 0) {
        command_fatal_probe();
        fprintf(stderr, "Command returned without the expected fatal diagnostic\n");
        return 99;
    }
    double result=0; int status=-1;
    solve_probe(&result,&status);
    printf("Fortran result=%.3f status=%d\n",result,status);
    int command_status=-1;
    command_probe(TARGET_OS_IOS ? -1 : 0, &command_status);
    printf("Fortran command capability status=%d\n",command_status);
    return status || fabs(result-54.0)>1e-10 || command_status;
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
  moddir="$prefix/include/flang"
  mkdir -p "$moddir"
  cp "$S/flang/include/flang/ISO_Fortran_binding.h" "$moddir/"
  # Explicit USE, INTRINSIC in this release may search only the executable's
  # default ../include/flang directory. A per-target driver copy prevents
  # accidental reuse of macOS modules (a symlink to the executable would
  # resolve to the host path). The compiler is not recompiled.
  driver="$F"
  if [ "$sdk" != macosx ]; then
    driverroot="$W/$sdk-driver"
    mkdir -p "$driverroot/bin" "$driverroot/include"
    cp -c "$F" "$driverroot/bin/flang" 2>/dev/null || cp -L "$F" "$driverroot/bin/flang"
    ln -s "$moddir" "$driverroot/include/flang"
    driver="$driverroot/bin/flang"
    "$driver" --version | grep -F '22.1.8'
  fi
  for name in "${modules[@]}"; do
    if [ "$sdk" = macosx ]; then
      cp "$H/include/flang/$name.mod" "$moddir/"
    else
      # Same source and compiler as host, with this target's preprocessing/ABI.
      "$driver" --target="$triple" -isysroot "$sysroot" -cpp -fsyntax-only \
        -I"$moddir" -fintrinsic-modules-path "$moddir" -module-dir "$moddir" \
        "$S/flang/module/$name.f90"
    fi
    test -s "$moddir/$name.mod"
  done
  # Fail before runtime compilation if the required intrinsic interface
  # cannot be consumed by the selected compiler target.
  (cd "$W/$sdk-test"; "$driver" --target="$triple" -isysroot "$sysroot" -I"$moddir" -fintrinsic-modules-path "$moddir" -O2 -c "$D/fixture.f90" -o fixture.o)
  xcrun vtool -show-build "$W/$sdk-test/fixture.o" | tee "$D/reports/$sdk-object.txt"
  case "$sdk" in
    macosx) platform=MACOS;; iphoneos) platform=IOS;; iphonesimulator) platform=IOSSIMULATOR;;
  esac
  grep -E "platform[[:space:]]+${platform}$" "$D/reports/$sdk-object.txt"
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
    -DCMAKE_Fortran_COMPILER="$driver" -DCMAKE_Fortran_COMPILER_WORKS=YES \
    -DCMAKE_C_COMPILER_TARGET="$triple" -DCMAKE_CXX_COMPILER_TARGET="$triple" \
    -DCMAKE_Fortran_COMPILER_TARGET="$triple" \
    "-DCMAKE_Fortran_FLAGS=--target=$triple -isysroot $sysroot -I$moddir -fintrinsic-modules-path $moddir" \
    -DLLVM_INCLUDE_TESTS=OFF -DLLVM_INCLUDE_BENCHMARKS=OFF -DLLVM_INCLUDE_EXAMPLES=OFF \
    -DFLANG_RT_INCLUDE_TESTS=OFF -DFLANG_RT_ENABLE_STATIC=ON -DFLANG_RT_ENABLE_SHARED=OFF \
    -DFLANG_RT_LIBC_PROVIDER=system -DFLANG_RT_LIBCXX_PROVIDER=system \
    -DFLANG_RT_INCLUDE_CUF=OFF -DFLANG_RT_EXPERIMENTAL_OFFLOAD_SUPPORT= -DFLANG_RUNTIME_F128_MATH_LIB= \
    -DCMAKE_POSITION_INDEPENDENT_CODE=ON "${extra[@]}"
  ninja -C "$build" -t commands > "$D/reports/$sdk-runtime-commands.txt"
  if [ "$sdk" != macosx ] && grep -q -- '-mmacosx-version-min=' "$D/reports/$sdk-runtime-commands.txt"; then
    echo "Unexpected macOS minimum flag in $sdk runtime commands" >&2; exit 1
  fi
  cmake --build "$build" --parallel 3
  cmake --install "$build"
  find "$prefix" -type f -name '*.mod' -print | tee "$D/reports/$sdk-modules.txt"
  test -s "$moddir/iso_c_binding.mod"
  printf '%s\n' 'include/flang' > "$prefix/module-relative-path.txt"
  cmake -LA -N "$build" > "$D/reports/$sdk-cmake-cache.txt"
  runtime="$(find "$prefix" -type f -name 'libflang_rt.runtime.a' -print)"
  if [ ! -f "$runtime" ]; then find "$prefix" -type f; echo "Missing unique Flang runtime archive" >&2; exit 1; fi
  xcrun lipo "$runtime" -verify_arch arm64
  xcrun ar -t "$runtime" > "$D/reports/$sdk-archive-members.txt"
  test -s "$D/reports/$sdk-archive-members.txt"
  du -h "$runtime" | tee "$D/reports/$sdk-runtime-size.txt"
  xcrun --sdk "$sdk" clang -target "$triple" -isysroot "$sysroot" -I"$moddir" -c "$D/fixture.c" -o "$W/$sdk-test/main.o"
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
  # Independently verify and mark each completed target even if the next
  # target fails; the workflow always retains the runtime output tree.
  (cd "$prefix"; find . -type f ! -name SHA256SUMS -print0 | xargs -0 shasum -a 256 > SHA256SUMS; shasum -a 256 -c SHA256SUMS)
  printf '%s\n' "$triple compiled and linked successfully (not executed)" > "$D/reports/$sdk-validated.txt"
done
cat > "$D/VALIDATION.txt" <<'EOF'
LLVM Flang 22.1.8 built from checksum-pinned source, ARM64 host backend only.
Matching Flang-RT sources with explicit Apple deployment targets and CPU intrinsic interfaces. Host Fortran allocatable arrays, matmul, formatted I/O
and C interoperability executed; device and simulator ARM64 iOS 16 fixtures
compiled and linked against their target static runtime with no unresolved symbols.
iOS EXECUTE_COMMAND_LINE reports unsupported rather than launching a subprocess.
Host command execution fixture ran; iOS error-path fixture cross-linked only.
No simulator or physical iPhone execution; no complete SciPy build; no on-device compiler.
EOF
# build.log is still open; do not hash a file that is actively being appended.
(cd "$D"; find . -type f ! -name SHA256SUMS ! -name build.log -print0 | xargs -0 shasum -a 256 > SHA256SUMS)
