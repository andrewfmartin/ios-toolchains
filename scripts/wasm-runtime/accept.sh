# Sourced by build.sh after target libraries and modules are installed.
set -euo pipefail
reject() {
    local expected=$1
    shift
    if "$@" > rejection.log 2>&1; then echo 'unexpected success' >&2; exit 1; fi
    grep -Em1 "$expected" rejection.log || { head rejection.log >&2; exit 1; }
}
# Independently compare the pinned host runtime on exactly the same source.
clang -std=c11 -Wall -Wextra -Werror -c "$here/native-record.c" -o native-record.o
"$LLVM/bin/flang" -O0 "$here/formatted.f90" native-record.o -o native-record
./native-record
for b in 32 64; do
    triple=wasm$b-unknown-wasi
    lib="$out/sysroot/lib/wasm$b-wasi"
    for kind in c_long c_intptr_t c_size_t c_ptrdiff_t; do
        grep -F "::$kind=$((b/8))_4" "$out/include/flang/wasm$b/iso_c_binding.mod"
    done
    fc=("$out/bin/flang" -fc1 -triple "$triple")
    "${fc[@]}" -emit-llvm "$here/mixed.f90" -o "mixed$b.ll"
    grep -E "define .*i$b @word\(" "mixed$b.ll"
    grep -E 'call .*@llvm.ctpop.i32' "mixed$b.ll"
    "${fc[@]}" -O2 -emit-llvm "$here/reduction.f90" -o "reduction$b.ll"
    clang --target="$triple" -c "reduction$b.ll" -o "reduction$b.o"
    # Flang otherwise emits the random build directory in runtime call sites.
    echo '#line 1 "/profile/reduction.f90"' > runtime.f90
    sed 's/reduce_matrix/runtime_matrix/' "$here/reduction.f90" >> runtime.f90
    echo '#line 1 "/profile/masked.f90"' >> runtime.f90
    cat "$here/masked.f90" >> runtime.f90
    echo '#line 1 "/profile/assignment.f90"' >> runtime.f90
    cat "$here/assignment.f90" >> runtime.f90
    "${fc[@]}" -O0 -emit-obj "$here/norm.f90" -o "norm$b.o"
    reject 'undefined symbol: _FortranANorm2_8' wasm-ld -mwasm$b --no-entry --fatal-warnings \
        --export=reduce_norm "norm$b.o" "$lib/libc.a" "$lib/libclang_rt.builtins-wasm$b.a" -o invalid.wasm
    echo '#line 1 "/profile/norm.f90"' >> runtime.f90
    cat "$here/norm.f90" >> runtime.f90
    "${fc[@]}" -O0 -cpp -emit-llvm runtime.f90 -o "runtime$b.ll"
    grep -E "call .*@_FortranAAssign\(" "runtime$b.ll"
    grep -E "call .*@_FortranAMatmulReal8Real8\(" "runtime$b.ll"
    for op in SetBounds Allocate Deallocate; do
        grep -E "call .*@_FortranAAllocatable${op}\(" "runtime$b.ll"
    done
    grep -E "call .*@_FortranANorm2_8\(" "runtime$b.ll"
    for op in Sum Minval Maxval; do
        grep -E "call .*@_FortranA${op}Real8\(" "runtime$b.ll"
    done
    clang --target="$triple" -c "runtime$b.ll" -o "runtime$b.o"
    bytes=40
    if [[ $b == 64 ]]; then bytes=72; fi
    grep '^@_QFcopy_tileEXdtXtile ' "runtime$b.ll" | grep -q "}, i64 $bytes, { ptr,"
    reject 'undefined symbol: _FortranAAny' wasm-ld -mwasm$b --no-entry --fatal-warnings --export=copy_tile \
        "runtime$b.o" "$lib/libc.a" "$lib/libclang_rt.builtins-wasm$b.a" -o invalid.wasm
    grep -F 'undefined symbol: _FortranADestroy' rejection.log
    clang --target="$triple" -c "mixed$b.ll" -o "mixed$b.o"
    clang --target="$triple" -O2 --sysroot="$out/sysroot" -c "$here/bridge.c" -o "bridge$b.o"
    clang++ --target="$triple" --sysroot="$out/sysroot" -std=c++20 -O2 -fno-exceptions -fno-rtti \
        -c "$here/math.cpp" -o "math$b.o"
    reject 'undefined symbol: (sin|cos|log|exp)' wasm-ld -mwasm$b --fatal-warnings --no-entry \
        --export=cpp_math "math$b.o" -o invalid.wasm
    link=(wasm-ld -mwasm$b --fatal-warnings --no-entry --export=check --export=pass --export=powcheck --export=section --export=reduction --export=masked --export=owned --export=tile --export=assignment --export=reserve_matrix --export=product
          --export=section_norm --export=intrinsic_math --export=cpp_math "math$b.o" "bridge$b.o" "mixed$b.o" "reduction$b.o" "runtime$b.o" "$lib/libflang_rt.a" "$lib/libc.a")
    if [[ $b == 64 ]]; then
        reject 'signature mismatch: __.*tf2' "${link[@]}" "$LLVM/lib/clang/22/lib/wasi/libclang_rt.builtins-wasm64.a" -o invalid.wasm
    fi
    "${link[@]}" "$lib/libclang_rt.builtins-wasm$b.a" -o "$out/modules/mixed$b.wasm"
    echo '#line 1 "/profile/formatted.f90"' > formatted.f90
    cat "$here/formatted.f90" >> formatted.f90
    "${fc[@]}" -cpp -O0 -emit-llvm formatted.f90 -o "formatted$b.ll"
    for direction in Input Output; do
        grep -E "call .*@_FortranAioBeginInternalFormatted$direction\\(ptr [^,]+, i64 11, ptr [^,]+, i64 5," "formatted$b.ll"
    done
    for entry in Transfer ioInputReal64 ioOutputReal64; do
        grep -E "call .*@_FortranA$entry\(" "formatted$b.ll"
    done
    clang --target="$triple" -c "formatted$b.ll" -o "formatted$b.o"
    llvm-ar rcs "$lib/libflang_records.a" "formatted$b.o"
    clang --target="$triple" --sysroot="$out/sysroot" -O2 -c "$here/record.c" -o "record$b.o"
    io=(wasm-ld -mwasm$b --no-entry --fatal-warnings --export=format_number --export=parse_number
        --export=record_address --export=real_address --export=format_real --export=parse_real "record$b.o" "$lib/libflang_records.a")
    if [[ $b == 32 ]]; then io+=(--export=oversized_record); fi
    reject 'undefined symbol: _FortranAioBeginInternalFormattedOutput' "${io[@]}" -o invalid.wasm
    "${io[@]}" "$lib/libflang_rt.a" "$lib/libc.a" "$lib/libclang_rt.builtins-wasm$b.a" \
        -o "$out/modules/formatted$b.wasm"
    printf '%s\n' 'subroutine external_io() bind(C)' 'print *,42' 'end subroutine' > external.f90
    "${fc[@]}" -O0 -emit-llvm external.f90 -o external.ll
    clang --target="$triple" -c external.ll -o external.o
    reject 'undefined symbol: _FortranAioBeginExternalListOutput' wasm-ld -mwasm$b --no-entry \
        --fatal-warnings --export=external_io external.o "$lib/libflang_rt.a" "$lib/libc.a" \
        "$lib/libclang_rt.builtins-wasm$b.a" -o invalid.wasm
done
reject 'wasm32|wasm64' wasm-ld -mwasm64 --no-entry --fatal-warnings bridge32.o mixed64.o -o invalid.wasm
flags=(--target=wasm64-unknown-wasi --sysroot="$out/sysroot" -ffreestanding)
reject 'only supports wasm32' clang "${flags[@]}" -include wasi/api.h -fsyntax-only -x c /dev/null
for b in 32 64; do
    lib="$out/sysroot/lib/wasm$b-wasi"
    extra=()
    if [[ $b == 32 ]]; then extra=("$lib/traps.o"); fi
    clang++ --target=wasm$b-unknown-wasi --sysroot="$out/sysroot" -ffreestanding -fno-exceptions \
        -fno-rtti -std=c++20 -O2 -c "$here/containers.cpp" -o "containers$b.o"
    cpp=(wasm-ld -mwasm$b --fatal-warnings --no-entry --export=transform --export=append --export=reserve
         --export=matrix_input --export=matrix_text --export=matrix_decimal "containers$b.o" "${extra[@]}" -L"$lib"
         -lflang_rt -lc++ -lc++abi -lc "$lib/libclang_rt.builtins-wasm$b.a")
    reject 'undefined symbol: .*to_chars\(' wasm-ld -mwasm$b --fatal-warnings --no-entry \
        --export=matrix_decimal "containers$b.o" "runtime$b.o" -L"$lib" -lflang_rt -lc -o invalid.wasm
    reject 'undefined symbol: runtime_matrix' "${cpp[@]}" -o invalid.wasm
    "${cpp[@]}" "runtime$b.o" -o "$out/modules/containers$b.wasm"
done
python3 "$here/execute.py" "$out/modules"
(cd "$out"; find bin include sysroot modules -type f -print0 | LC_ALL=C sort -z | xargs -0 sha256sum > SHA256SUMS)
