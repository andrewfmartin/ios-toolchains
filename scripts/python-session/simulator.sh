#!/usr/bin/env bash
set -euo pipefail
mkdir report
exec > >(tee report/probe.log) 2>&1
xcodebuild -version | grep -Fx 'Xcode 26.4.1'
curl -fsSL https://www.python.org/ftp/python/3.15.3/python-3.15.3-iOS-XCframework.tar.gz -o sdk.tgz
echo '0b397be1701f9a82169a0105fb726ec094b42cf0c8e8e53a0a23eb459481278e  sdk.tgz' | shasum -a 256 -c -
tar xzf sdk.tgz
sdk="$PWD/Python.xcframework/ios-arm64_x86_64-simulator"
python3 - "$sdk" <<'END'
import runpy, sys
from pathlib import Path
merge = runpy.run_path("scripts/stage-python-sdk.py")["merge_tree"]
sdk = Path(sys.argv[1])
lib = Path("home/lib")
lib.mkdir(parents=True)
seen = set()
stats = dict(copied=0, identical=0, aliases=0)
for tree in [sdk.parent/"lib",sdk/"lib-arm64",sdk/"lib"]:
    if tree.is_dir() and tree.resolve() not in seen:
        print("Merging",tree)
        seen.add(tree.resolve())
        merge(tree,lib,sdk.parent,stats)
stdlib = lib/"python3.15"
print(stats, list((stdlib/"lib-dynload").glob("math.*")))
if not (stdlib/"encodings/__init__.py").is_file() or not (stdlib/"lib-dynload/math.cpython-315-iphonesimulator.so").is_file():
    raise SystemExit("Incomplete simulator stdlib")
END
source=probe
frameworks=()
if [[ ${1:-} == science ]]; then
  source=science
  frameworks=(-Wl,-needed_framework,UIKit)
  unzip -q site.zip -d home/lib/python3.15/site-packages
fi
xcrun --sdk iphonesimulator clang -target arm64-apple-ios16.0-simulator -isysroot "$(xcrun --sdk iphonesimulator --show-sdk-path)" -F"$sdk" -framework Python ${frameworks[@]+"${frameworks[@]}"} -Wl,-fatal_warnings,-rpath,"$sdk" "scripts/python-session/$source.c" -o probe
xcrun otool -L probe
xcrun vtool -show-build probe
sim=$(xcrun simctl list devices available -j | python3 -c 'import sys,json; print(next(d["udid"] for r,ds in json.load(sys.stdin)["devices"].items() if ".iOS-26-" in r for d in ds if d["name"].startswith("iPhone")))')
xcrun simctl boot "$sim"
if [[ $source == science ]]; then
  failed=0
  lanes=(arrow numeric storage geo)
  if [[ ${GEO_ONLY:-false} == true ]]; then lanes=(geo); fi
  for lane in "${lanes[@]}"; do
    echo "Testing $lane"
    if ! xcrun simctl spawn "$sim" "$PWD/probe" "$PWD/home" "$PWD/scripts/runtime-acceptance/science.py" "$lane" 2>&1 | tee "report/$lane.log"; then failed=1; fi
    grep -Fx "PASS $lane 1" "report/$lane.log" || failed=1
  done
  exit "$failed"
fi
xcrun simctl spawn "$sim" "$PWD/probe" "$PWD/home"
