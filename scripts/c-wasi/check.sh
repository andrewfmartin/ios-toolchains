#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
out=out/c-wasi
mkdir -p "$out"
clang-18 --version > "$out/compiler.txt"
node --version > "$out/runtime.txt"
cat > "$out/main.c" <<'C'
#include <stdio.h>
#include <stdlib.h>
int main(int argc, char **argv) {
    if (argc != 3) return 64;
    long a = strtol(argv[1], 0, 10), b = strtol(argv[2], 0, 10);
    printf("Result: %ld\n", a*b);
    fprintf(stderr, "computed\n");
    return 0;
}
C
clang-18 --target=wasm32-wasi --sysroot=/usr -fuse-ld=lld-18 -Wall -Wextra -Werror "$out/main.c" -o "$out/main.wasm"
test "$(od -An -tx1 -N8 "$out/main.wasm" | tr -d ' \n')" = 0061736d01000000
for pair in '6 7' '13 19' '-9 8'; do
    read -r a b <<< "$pair"
    timeout 10s node --no-warnings scripts/c-wasi/run.mjs "$out/main.wasm" "$a" "$b" > "$out/stdout-$a.txt" 2> "$out/stderr-$a.txt"
    grep -Fx "Result: $((a*b))" "$out/stdout-$a.txt"
    grep -Fx computed "$out/stderr-$a.txt"
done
set +e
timeout 10s node --no-warnings scripts/c-wasi/run.mjs "$out/main.wasm" > "$out/invalid.stdout" 2> "$out/invalid.stderr"
status=$?
set -e
test "$status" = 64
printf 'int main( {\n' > "$out/invalid.c"
if clang-18 --target=wasm32-wasi --sysroot=/usr -fuse-ld=lld-18 "$out/invalid.c" -o "$out/invalid.wasm" > "$out/compiler-error.txt" 2>&1; then
    echo 'Invalid C unexpectedly compiled' >&2; exit 1
fi
test ! -e "$out/invalid.wasm"
sha256sum "$out/main.c" "$out/main.wasm" > "$out/SHA256SUMS"
echo 'PASS: genuine C compilation, WASI execution, stdout/stderr, exit status and compiler rejection' | tee "$out/result.txt"
