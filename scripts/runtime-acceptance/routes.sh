#!/bin/sh
# Execute in actual target terminal; no desktop substitution.
set -u
out=$1
mkdir "$out" || exit 2
failed=0
check() {
 name=$1; expected=$2; shift 2
 "$@" >"$out/$name.stdout" 2>"$out/$name.stderr"
 rc=$?
 printf '%s\n' "$rc" >"$out/$name.status"
 if [ "$rc" -ne 0 ] || ! printf '%s\n' "$expected" | cmp -s - "$out/$name.stdout"; then failed=1; echo "$name FAIL"; else echo "$name PASS"; fi
}
for alias in python python3 python3.15 blipython; do
 check "$alias" '3.15.3:ios' "$alias" -c 'import platform,sys;print(platform.python_version()+":"+sys.platform)'
done
check node 42 node -e 'if(!process.versions.node)process.exit(1);console.log(42)'
check lua 42 lua -e 'print(42)'
for i in 1 2 3 4 5; do
 check "python-repeat-$i" 42 python -c 'print(42)'
 check "node-repeat-$i" 42 node -e 'console.log(42)'
done
printf '%s\n' "$failed" >"$out/complete.status"
exit "$failed"
