# Sourced in the target loop after the descriptor and memory passes.
# The output ABI is exactly the internal scalar entry points emitted by the
# pinned driver. Keep environment defaults but never configure a host unit.
mkdir -p formatted
: > formatted/config.h
cat > formatted/defaults.cpp <<'CPP'
#include "flang-rt/runtime/environment.h"
namespace Fortran::runtime { ExecutionEnvironment executionEnvironment; }
// Keep upstream decimal assertions active without importing stdio.
extern "C" void __assert_fail(const char *,const char *,int,const char *) { __builtin_trap(); }
CPP
io_flags=(--target="$triple" --sysroot="$sys" -fno-exceptions -fno-rtti -ffunction-sections
    -std=c++20 -Illvm-src/flang/include -Illvm-src/flang-rt/include -I"$runtime" -Iformatted
    -O0 -Xclang -disable-O0-optnone -emit-llvm -c)
clang++ "${io_flags[@]}" formatted/defaults.cpp -o formatted/defaults.bc
for unit in io-api io-api-minimal io-error io-stmt format edit-output internal-unit connection \
            iostat edit-input namelist utf; do
    clang++ "${io_flags[@]}" "$runtime/$unit.cpp" -o "formatted/$unit.bc"
done
for unit in binary-to-decimal decimal-to-binary; do
    clang++ "${io_flags[@]}" "llvm-src/flang/lib/Decimal/$unit.cpp" -o "formatted/$unit.bc"
done
llvm-link formatted/*.bc descriptor.bc tools.bc type-code.bc memory.bc -o internal.bc
opt -passes='internalize,globaldce,default<O2>,globaldce' \
    -internalize-public-api-list=_FortranAioBeginInternalFormattedOutput,_FortranAioOutputInteger32,_FortranAioBeginInternalFormattedInput,_FortranAioInputInteger,_FortranAioEnableHandlers,_FortranAioEndIoStatement,_FortranAioInputReal64,_FortranAioOutputReal64 \
    internal.bc -o internal-selected.bc
clang --target="$triple" -O2 -c internal-selected.bc -o internal.o
llvm-nm -u internal.o > undefined.txt
if grep -Ev ' U (__stack_pointer|__ashlti3|__multi3|malloc|free|memchr|toupper)$' undefined.txt; then exit 1; fi

# TRANSFER is an independent intrinsic. Do not pull file-system operations
# from misc-intrinsic.cpp or add allocator dependencies to borrowed views.
clang++ "${io_flags[@]}" "$runtime/misc-intrinsic.cpp" -o misc-intrinsic.bc
llvm-link misc-intrinsic.bc allocator-registry.bc descriptor.bc memory.bc type-code.bc tools.bc -o transfer.bc
opt -passes='internalize,globaldce,default<O2>,globaldce' -internalize-public-api-list=_FortranATransfer \
    transfer.bc -o transfer-selected.bc
clang --target="$triple" -O2 -c transfer-selected.bc -o transfer.o
llvm-nm -u transfer.o > undefined.txt
if grep -Ev ' U (__stack_pointer|malloc)$' undefined.txt; then exit 1; fi
