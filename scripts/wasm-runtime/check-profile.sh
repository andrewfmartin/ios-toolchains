#!/usr/bin/env bash
# Validate a fresh Linux profile after authenticating its outer archive.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
cd "${1:?profile directory}"
test -f SHA256SUMS
if find . ! -type d ! -type f -print -quit | grep -q .; then
    echo "nonregular profile member" >&2
    exit 1
fi
# Recompute from disk. Do not pass untrusted manifest paths to sha256sum.
find . -type f ! -path ./SHA256SUMS -printf '%P\0' |
    LC_ALL=C sort -z | xargs -0 sha256sum -- | cmp - SHA256SUMS
cmp "$here/packages.sha256" sysroot/packages.sha256
test -s bin/flang
test -s sysroot/licenses/llvm-debian.txt
test -s sysroot/licenses/libc.txt
test -s sysroot/lib/wasm32-wasi/traps.o
for width in 32 64; do
    target=wasm$width-wasi
    for path in include/flang/wasm"$width"/{__fortran_builtins,iso_c_binding,__fortran_type_info}.mod \
            sysroot/include/"$target"/{ISO_Fortran_binding.h,stdint.h,c++/v1/vector} \
            sysroot/lib/"$target"/lib{c,c++,c++abi,clang_rt.builtins-wasm"$width",flang_rt,flang_records}.a \
            modules/{mixed,containers,formatted}"$width".wasm; do
        test -s "$path" || { echo "missing $path" >&2; exit 1; }
    done
done
test "$(find modules -type f | wc -l)" -eq 6
