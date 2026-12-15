#!/usr/bin/env bash
set -euo pipefail
sdk=${1:?sdk}
out=${2:?report}
mkdir -p "$out"
out=$(cd "$out" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
sysroot=$(xcrun --sdk "$sdk" --show-sdk-path)
target=arm64-apple-ios16.0
[[ "$sdk" != iphonesimulator ]] || target+=-simulator
cat > "$work/CMakeLists.txt" <<'EOF'
cmake_minimum_required(VERSION 3.24)
project(strict_probe LANGUAGES C CXX)
if(REPAIR)
  foreach(lang C CXX)
    set(CMAKE_SHARED_LIBRARY_CREATE_${lang}_FLAGS "-dynamiclib")
    set(CMAKE_SHARED_LIBRARY_LINK_${lang}_FLAGS "")
    set(CMAKE_SHARED_MODULE_CREATE_${lang}_FLAGS "-bundle")
    set(CMAKE_SHARED_MODULE_LINK_${lang}_FLAGS "")
  endforeach()
endif()
foreach(v CMAKE_SYSTEM_NAME CMAKE_OSX_DEPLOYMENT_TARGET CMAKE_CXX_COMPILER_TARGET CMAKE_SHARED_LIBRARY_CREATE_CXX_FLAGS CMAKE_SHARED_LIBRARY_LINK_CXX_FLAGS CMAKE_SHARED_MODULE_CREATE_CXX_FLAGS CMAKE_SHARED_MODULE_LINK_CXX_FLAGS CMAKE_CXX_CREATE_SHARED_LIBRARY)
  message(STATUS "${v}=${${v}}")
endforeach()
add_library(provider SHARED provider.cpp)
add_library(consumer SHARED consumer.cpp)
target_link_libraries(consumer PRIVATE provider)
target_link_options(provider PRIVATE "LINKER:-fatal_warnings")
target_link_options(consumer PRIVATE "LINKER:-fatal_warnings")
EOF
echo 'extern "C" int answer() { return 42; }' > "$work/provider.cpp"
echo 'extern "C" int answer(); extern "C" int probe() { return answer(); }' > "$work/consumer.cpp"
for mode in OFF ON; do
  cmake -S "$work" -B "$work/$mode" -G Ninja -DCMAKE_SYSTEM_NAME=iOS -DCMAKE_OSX_SYSROOT="$sysroot" -DCMAKE_OSX_ARCHITECTURES=arm64 -DCMAKE_OSX_DEPLOYMENT_TARGET=16.0 -DCMAKE_C_COMPILER_TARGET="$target" -DCMAKE_CXX_COMPILER_TARGET="$target" -DREPAIR="$mode" 2>&1 | tee "$out/configure-$mode.log"
  ninja -C "$work/$mode" -t commands > "$out/commands-$mode.txt"
done
if grep -E 'dynamic_lookup|miphoneos-version-min=12|mios-simulator-version-min=12' "$out/commands-ON.txt"; then
  echo 'Unsafe effective flags remain'; exit 1
fi
cmake --build "$work/ON" --verbose 2>&1 | tee "$out/build.log"
for lib in "$work/ON/"*.dylib; do
  xcrun vtool -show-build "$lib" | tee -a "$out/platform.txt"
  xcrun otool -L "$lib" | tee -a "$out/links.txt"
  xcrun nm -um "$lib" | tee -a "$out/undefined.txt"
done
! grep -q 'dynamically looked up' "$out/undefined.txt"
