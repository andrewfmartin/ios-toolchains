#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
W="$PWD/.build/openmp"
D="$PWD/openmp-sdk"
mkdir -p "$W/src" "$D/reports" "$D/licenses"
archive="$W/llvm-project-22.1.8.src.tar.xz"
curl --proto '=https' --proto-redir '=https' -fL --retry 3 https://github.com/llvm/llvm-project/releases/download/llvmorg-22.1.8/llvm-project-22.1.8.src.tar.xz -o "$archive"
echo "922f1817a0df7b1489272d18134ee0087a8b068828f87ac63b9861b1a9965888  $archive" | shasum -a 256 -c -
tar -xJf "$archive" -C "$W/src" --strip-components=1
cp "$W/src/openmp/LICENSE.TXT" "$D/licenses/"
cat > "$D/probe.c" <<'EOF'
#include <omp.h>
#include <stdio.h>
int main(void) {
    long sum=0;
    int threads=0;
    omp_set_dynamic(0);
    #pragma omp parallel num_threads(2) reduction(+:sum) reduction(max:threads)
    {
        threads=omp_get_num_threads();
        #pragma omp for
        for (long i=1; i<=10000; i++) sum+=i;
    }
    printf("sum=%ld threads=%d\n",sum,threads);
    return sum!=50005000L || threads!=2;
}
EOF
for s in host iphoneos iphonesimulator; do
  sdk=macosx; triple=arm64-apple-macos
  case "$s" in iphoneos) sdk=iphoneos; triple=arm64-apple-ios16.0;; iphonesimulator) sdk=iphonesimulator; triple=arm64-apple-ios16.0-simulator;; esac
  root="$(xcrun --sdk "$sdk" --show-sdk-path)"
  prefix="$W/$s/install"
  cc="$(xcrun --sdk "$sdk" --find clang)"
  cxx="$(xcrun --sdk "$sdk" --find clang++)"
  args=(-G Ninja -DCMAKE_BUILD_TYPE=Release "-DCMAKE_INSTALL_PREFIX=$prefix" "-DCMAKE_OSX_SYSROOT=$root" -DCMAKE_OSX_ARCHITECTURES=arm64 "-DCMAKE_C_COMPILER=$cc" "-DCMAKE_CXX_COMPILER=$cxx" "-DCMAKE_C_COMPILER_TARGET=$triple" "-DCMAKE_CXX_COMPILER_TARGET=$triple" -DLIBOMP_ARCH=aarch64 -DLIBOMP_ENABLE_SHARED=OFF -DLIBOMP_USE_HWLOC=OFF -DLIBOMP_OMPT_SUPPORT=OFF -DLIBOMP_OMPD_SUPPORT=OFF -DLIBOMP_USE_ITT_NOTIFY=OFF -DLIBOMP_INSTALL_ALIASES=OFF -DOPENMP_ENABLE_LIBOMPTARGET=OFF -DOPENMP_ENABLE_OMPT_TOOLS=OFF -DOPENMP_ENABLE_LIBOMP_PROFILING=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON)
  if [ "$s" != host ]; then args+=(-DCMAKE_SYSTEM_NAME=iOS -DCMAKE_SYSTEM_PROCESSOR=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 -DCMAKE_TRY_COMPILE_TARGET_TYPE=STATIC_LIBRARY); fi
  cmake -S "$W/src/openmp" -B "$W/$s/build" "${args[@]}"
  cmake --build "$W/$s/build" --parallel 4
  cmake --install "$W/$s/build"
  lib="$(find "$prefix" -type f -name libomp.a -print)"
  header="$(find "$prefix" -type f -name omp.h -print)"
  test -f "$lib"; test -f "$header"
  xcrun lipo "$lib" -verify_arch arm64
  "$cc" -target "$triple" -isysroot "$root" -Xclang -fopenmp -I"$(dirname "$header")" -c "$D/probe.c" -o "$W/$s/probe.o"
  "$cxx" -target "$triple" -isysroot "$root" "$W/$s/probe.o" "$lib" -Wl,-undefined,error -o "$W/$s/probe"
  if [ "$s" = host ]; then "$W/$s/probe" | tee "$D/reports/host.txt"; else
    xcrun vtool -show-build "$W/$s/probe" | tee "$D/reports/$s.txt"
    if [ "$s" = iphoneos ]; then grep -E 'platform[[:space:]]+IOS$' "$D/reports/$s.txt"; else grep -E 'platform[[:space:]]+IOSSIMULATOR$' "$D/reports/$s.txt"; fi
    mkdir -p "$D/$s/lib" "$D/$s/include"
    cp "$lib" "$D/$s/lib/libomp.a"; cp "$header" "$D/$s/include/omp.h"
    du -h "$D/$s/lib/libomp.a" | tee "$D/reports/$s-size.txt"
    xcrun otool -L "$W/$s/probe" > "$D/reports/$s-dependencies.txt"
  fi
done
echo "LLVM OpenMP 22.1.8 static runtime; host two-thread reduction executed; device and simulator linked against real libomp, not executed." > "$D/VALIDATION.txt"
(cd "$D"; find . -type f ! -name SHA256SUMS -print0 | xargs -0 shasum -a 256 > SHA256SUMS)
