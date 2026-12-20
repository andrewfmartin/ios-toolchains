#!/usr/bin/env bash
# Debian trixie amd64. Use a new output directory outside the checkout.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
mkdir "${1:?provide a fresh output directory}"
out=$(cd "$1" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cache=${2:-"$work"}
while read -r digest url; do
    file="$cache/${url##*/}"
    if [[ $# == 1 ]]; then
        curl --proto '=https' --max-time 240 -fsSL "$url" -o "$file"
    fi
    echo "$digest  $file" | sha256sum -c --status -
    case "$file" in
        *.deb) dpkg-deb -x "$file" "$work" ;;
        *.whl) python3 -m zipfile -e "$file" "$work/python" ;;
        */llvm-project-*.tar.xz)
            mkdir "$work/llvm-src"
            tar xf "$file" -C "$work/llvm-src" --strip-components=1 --wildcards \
                '*/libc/shared/*' '*/libc/src/__support/*' '*/libc/hdr/*' '*/libc/include/*' '*/libc/LICENSE.TXT' \
                '*/libcxx/src/*' '*/libcxxabi/src/*' '*/libcxxabi/include/*' \
                '*/libcxx/LICENSE.TXT' '*/libcxxabi/LICENSE.TXT' '*/flang/LICENSE.TXT' \
                '*/flang/lib/Optimizer/CodeGen/TypeConverter.cpp' '*/flang/lib/Frontend/CompilerInvocation.cpp' \
                '*/flang/lib/Semantics/compute-offsets.cpp' '*/flang/lib/Semantics/compute-offsets.h' \
                '*/flang/lib/Decimal/*' '*/flang/module/*' '*/flang/include/flang/*' '*/flang-rt/lib/runtime/*' '*/flang-rt/include/*' '*/flang-rt/LICENSE.TXT' \
                '*/compiler-rt/lib/builtins/*' '*/compiler-rt/LICENSE.TXT' \
                '*/flang/tools/flang-driver/*' '*/flang/lib/Optimizer/CodeGen/Target.cpp'
            ;;
        */wasi-libc_*.tar.xz)
            mkdir "$work/wasi"
            tar xf "$file" -C "$work/wasi" --strip-components=1 ;;
        *) exit 1 ;;
    esac
done < "$here/packages.sha256"
export LLVM="$work/usr/lib/llvm-22" PYTHONPATH="$work/python"
export PATH="$LLVM/bin:/usr/bin:/bin" LD_LIBRARY_PATH="$LLVM/lib:$work/usr/lib/x86_64-linux-gnu"
cd "$work/wasi"
SYSROOT_INC="$PWD/sysroot/include/wasm64-wasi" TARGET_TRIPLE=wasm64-wasi bash scripts/install-include-headers.sh > ../headers.log
python3 "$here/prepare.py"
# Header-only reuse. Never copy a wasm32 object or runtime archive.
inc="$PWD/sysroot/include/wasm64-wasi"
lib="$PWD/sysroot/lib/wasm64-wasi"
mkdir -p "$inc/c++" "$lib" sysroot/licenses
cp -R "$LLVM/include/wasm32-wasi/c++/v1" "$inc/c++/"
cp LICENSE* libc-top-half/musl/COPYRIGHT sysroot/licenses/
for component in libc compiler-rt flang flang-rt libcxx libcxxabi; do
    cp "../llvm-src/$component/LICENSE.TXT" "sysroot/licenses/$component.txt"
done
flags=(--target=wasm64-unknown-wasi --sysroot="$PWD/sysroot" -O2 -Wno-deprecated
       -ffunction-sections -fdata-sections -ffile-prefix-map="$work"=.)
for name in toupper tolower isalnum isxdigit isspace; do
    clang "${flags[@]}" -D_GNU_SOURCE -fno-builtin \
        '-Dweak_alias(old,new)=extern __typeof__(old) new __attribute__((__weak__,__alias__(#old)))' \
        -c libc-top-half/musl/src/ctype/"$name.c" -o "$name.c.o"
done
for src in dlmalloc/src/dlmalloc.c libc-bottom-half/sources/{errno,__errno_location,sbrk,abort}.c \
           cloud-errno.c libc-top-half/musl/src/string/{memcpy,memset,memmove,memcmp,memchr,strlen}.c; do
    clang "${flags[@]}" -D_GNU_SOURCE -fno-builtin -DBULK_MEMORY_THRESHOLD=32 \
        -Dmalloc_getpagesize=65536 -c "$src" -o "$(basename "$src").o"
done
# Only use the existing WebAssembly floating point barriers. All data
# types and ABI headers come from the target sysroot.
musl=libc-top-half/musl
for name in sin cos __sin __cos __rem_pio2 __rem_pio2_large scalbn floor fabs \
            exp exp_data log log_data __math_invalid __math_divzero __math_oflow __math_uflow __math_xflow; do
    clang "${flags[@]}" -D_GNU_SOURCE '-Dhidden=__attribute__((visibility("hidden")))' \
        -iquote "$musl/arch/wasm32" -iquote "$musl/src/internal" \
        -c "$musl/src/math/$name.c" -o "$name.c.o"
done
for src in ../llvm-src/libcxx/src/{new_handler,new_helpers,string,charconv,ryu/d2fixed,ryu/d2s,ryu/f2s}.cpp \
           ../llvm-src/libcxxabi/src/stdlib_new_delete.cpp "$here/traps.cpp"; do
    clang++ "${flags[@]}" -std=c++20 -fno-exceptions -fno-rtti -I../llvm-src/libcxx/src -I../llvm-src/libc \
        -I../llvm-src/libcxxabi/include -I../llvm-src/libcxxabi/src \
        -D_LIBCPP_BUILDING_LIBRARY -D_LIBCXXABI_BUILDING_LIBRARY -c "$src" -o "$(basename "$src").o"
done
llvm-ar rcs "$lib/libc.a" *.c.o
llvm-ar rcs "$lib/libc++.a" string.cpp.o new_handler.cpp.o new_helpers.cpp.o traps.cpp.o {charconv,d2fixed,d2s,f2s}.cpp.o
llvm-ar rcs "$lib/libc++abi.a" stdlib_new_delete.cpp.o
cp "$LLVM/lib/clang/22/lib/wasi/libclang_rt.builtins-wasm64.a" "$lib/"
cp "$here/packages.sha256" sysroot/
mv sysroot "$out/"
cd "$work"
patch -d llvm-src -p1 --fuzz=0 < "$here/wasm.patch"
patch -d llvm-src -p1 --fuzz=0 < "$here/derived.patch"
patch -d llvm-src -p1 --fuzz=0 < "$here/internal-io.patch"
mkdir -p host-config/flang/Config "$out/bin" "$out/modules"
echo '#define FLANG_DEFAULT_LINKER "lld"' > host-config/flang/Config/config.h
printf '%s\n' llvm-src/flang/tools/flang-driver/{driver,fc1_main}.cpp \
    llvm-src/flang/lib/Optimizer/CodeGen/{Target,TypeConverter}.cpp \
    llvm-src/flang/lib/Semantics/compute-offsets.cpp llvm-src/flang/lib/Frontend/CompilerInvocation.cpp |
    xargs -P2 -n1 bash -ec 'clang++ -std=c++17 -Ihost-config -DNDEBUG -O1 -I"$LLVM/include" \
        -fno-exceptions -fno-rtti -c "$1" -o "$(basename "$1").o"' _
clang++ -fuse-ld=lld -o "$out/bin/flang" driver.cpp.o fc1_main.cpp.o Target.cpp.o \
    TypeConverter.cpp.o compute-offsets.cpp.o CompilerInvocation.cpp.o "$LLVM"/lib/lib{flang,Flang,MIF,FIR,Fortran,CUF,HLFIR}*.a \
    -L"$LLVM/lib" -l:libclang-cpp.so.22.1 -lMLIR -lLLVM -ldl -lpthread -lquadmath
for b in 32 64; do
    triple=wasm$b-unknown-wasi
    mods="$out/include/flang/wasm$b"
    lib="$out/sysroot/lib/wasm$b-wasi"
    mkdir -p "modules$b" "$mods" "$lib"
    cp -R llvm-src/flang/module "modules$b/"
    ln -s "$PWD/llvm-src/flang/include" "modules$b/include"
    sys="$out/sysroot"
    if [[ $b == 32 ]]; then
        sys="$work/usr"
        # Explicitly link this object before libc++ when no host I/O is allowed.
        clang++ --target=wasm32-unknown-wasi --sysroot="$sys" -O2 -std=c++20 -fno-exceptions -fno-rtti -Illvm-src/libcxxabi/src -Illvm-src/libcxxabi/include -D_LIBCPP_BUILDING_LIBRARY -D_LIBCXXABI_BUILDING_LIBRARY -c "$here/traps.cpp" -o "$lib/traps.o"
        cp -RL "$sys/include/wasm32-wasi" "$out/sysroot/include/"
        cp -L "$sys/lib/wasm32-wasi"/{libc,libc++,libc++abi}.a "$lib/"
        cp "$sys/share/doc/wasi-libc/copyright" "$out/sysroot/licenses/wasi-libc.txt"
        cp "$sys/share/doc/flang-22/copyright" "$out/sysroot/licenses/llvm-debian.txt"
        sed -i 's/integer(kind=int64), private :: __address/integer(kind=4), private :: __address/g' modules32/module/__fortran_builtins.f90
        sed -i 's/c_long = c_int64_t/c_long = c_int32_t/' modules32/module/iso_c_binding.f90
        cp "$LLVM/lib/clang/22/lib/wasi/libclang_rt.builtins-wasm32.a" "$lib/"
    else
        clang --target="$triple" -ffreestanding --sysroot="$sys" -O2 -c \
            llvm-src/compiler-rt/lib/builtins/comparetf2.c -o comparetf2.c.obj
        llvm-ar rcs "$lib/libclang_rt.builtins-wasm64.a" comparetf2.c.obj
    fi
    for name in __fortran_builtins iso_c_binding __fortran_type_info; do
        "$out/bin/flang" -fc1 -triple "$triple" -cpp -fsyntax-only -module-dir "$mods" "modules$b/module/$name.f90"
    done
    clang++ --target="$triple" --sysroot="$sys" -O2 -fno-exceptions -fno-rtti -ffunction-sections \
        -std=c++20 -Illvm-src/flang/include -c llvm-src/flang-rt/lib/runtime/complex-powi.cpp -o power-rt.o
    runtime=llvm-src/flang-rt/lib/runtime
    # Keep borrowed-only links independent of malloc and free. Build the
    # owning pair separately with the upstream pointer and allocator code.
    sed '/^RT_API_ATTRS int CFI_allocate(/,/^RT_API_ATTRS int CFI_establish(/{ /^RT_API_ATTRS int CFI_establish(/!d; }' \
        "$runtime/ISO_Fortran_binding.cpp" > descriptors.cpp
    clang++ --target="$triple" --sysroot="$sys" -O2 -fno-exceptions -fno-rtti -ffunction-sections \
        -std=c++20 -Illvm-src/flang/include -Illvm-src/flang-rt/include -I"$runtime" \
        -c descriptors.cpp -o descriptors.o
    clang++ --target="$triple" --sysroot="$sys" -O2 -fno-exceptions -fno-rtti -ffunction-sections \
        -std=c++20 -Illvm-src/flang/include -Illvm-src/flang-rt/include -I"$runtime" \
        -c "$runtime/type-code.cpp" -o types.o
    wasm-ld -mwasm$b --fatal-warnings -r descriptors.o types.o -o binding.o
    llvm-nm -u binding.o > undefined.txt
    if grep -Ev ' U __(stack_pointer|indirect_function_table)$' undefined.txt; then exit 1; fi
    cp llvm-src/flang/include/flang/ISO_Fortran_binding.h "$out/sysroot/include/wasm$b-wasi/"
    # Keep the upstream descriptor traversal and mask checks, but drop all
    # unrelated entry points before code generation (including I/O paths).
    for x in sum extrema descriptor tools type-code; do
        clang++ --target="$triple" --sysroot="$sys" -fno-exceptions -fno-rtti -ffunction-sections \
            -std=c++20 -Illvm-src/flang/include -Illvm-src/flang-rt/include -I"$runtime" \
            -O0 -Xclang -disable-O0-optnone -emit-llvm -c "$runtime/$x.cpp" -o "$x.bc"
    done
    llvm-link sum.bc extrema.bc descriptor.bc tools.bc type-code.bc -o reductions.bc
    opt -passes='internalize,globaldce,default<O2>,globaldce' \
        -internalize-public-api-list=_FortranASumReal8,_FortranAMinvalReal8,_FortranAMaxvalReal8,_FortranANorm2_8 \
        reductions.bc -o selected.bc
    clang --target="$triple" -O2 -c selected.bc -o selected.o
    llvm-nm -u selected.o > undefined.txt
    if grep -Ev ' U __(stack_pointer|indirect_function_table)$' undefined.txt; then exit 1; fi
    for x in ISO_Fortran_binding allocator-registry pointer; do
        clang++ --target="$triple" --sysroot="$sys" -fno-exceptions -fno-rtti -ffunction-sections \
            -std=c++20 -Illvm-src/flang/include -Illvm-src/flang-rt/include -I"$runtime" \
            -O0 -Xclang -disable-O0-optnone -emit-llvm -c "$runtime/$x.cpp" -o "$x.bc"
    done
    llvm-link ISO_Fortran_binding.bc allocator-registry.bc pointer.bc -o alloc.bc
    opt -passes='internalize,globaldce,default<O2>,globaldce' -internalize-public-api-list=CFI_allocate,CFI_deallocate \
        alloc.bc -o allocation.bc
    clang --target="$triple" -O2 -c allocation.bc -o allocation.o
    llvm-nm -u allocation.o > undefined.txt
    if grep -Ev ' U (__stack_pointer|__indirect_function_table|malloc|free)$' undefined.txt; then exit 1; fi
    # Keep upstream assignment's work queue, overlap handling and shape checks.
    for x in assign copy derived derived-api reduction type-info work-queue stat memory allocatable matmul; do
        clang++ --target="$triple" --sysroot="$sys" -fno-exceptions -fno-rtti -ffunction-sections \
            -std=c++20 -Illvm-src/flang/include -Illvm-src/flang-rt/include -I"$runtime" \
            -O0 -Xclang -disable-O0-optnone -emit-llvm -c "$runtime/$x.cpp" -o "$x.bc"
    done
    llvm-link assign.bc copy.bc derived.bc derived-api.bc reduction.bc type-info.bc work-queue.bc stat.bc memory.bc \
        descriptor.bc tools.bc type-code.bc allocator-registry.bc allocatable.bc matmul.bc -o assignment.bc
    opt -passes='internalize,globaldce,default<O2>,globaldce' -internalize-public-api-list=_FortranAAssign,_FortranADestroy,_FortranAAny,_FortranAAllocatableSetBounds,_FortranAAllocatableAllocate,_FortranAAllocatableDeallocate,_FortranAMatmulReal8Real8 \
        assignment.bc -o assign-selected.bc
    clang --target="$triple" -O2 -c assign-selected.bc -o assign-selected.o
    llvm-nm -u assign-selected.o > undefined.txt
    if grep -Ev ' U (__stack_pointer|__indirect_function_table|malloc|free|memcpy|memmove|memset|strlen)$' undefined.txt; then exit 1; fi
    # Keep the caller-owned intrinsic separately selectable. Closure at
    # object level prevents an accidental temporary allocator dependency.
    opt -passes='internalize,globaldce,default<O2>,globaldce' \
        -internalize-public-api-list=_FortranAMatmulDirectReal8Real8 assignment.bc -o direct.bc
    clang --target="$triple" -O2 -c direct.bc -o direct.o
    llvm-nm -u direct.o > undefined.txt
    if grep -Ev ' U (__stack_pointer|__indirect_function_table|memcpy|memmove|memset)$' undefined.txt; then exit 1; fi
    source "$here/internal-io.sh"
    llvm-ar rcs "$lib/libflang_rt.a" power-rt.o binding.o selected.o allocation.o assign-selected.o internal.o transfer.o direct.o
done
source "$here/accept.sh"
