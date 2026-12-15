#!/usr/bin/env bash
set -euo pipefail
mkdir report
exec > >(tee report/probe.log) 2>&1
xcodebuild -version | grep -Fx 'Xcode 26.4.1'
curl -fsSL https://www.python.org/ftp/python/3.15.3/python-3.15.3-iOS-XCframework.tar.gz -o sdk.tgz
echo '0b397be1701f9a82169a0105fb726ec094b42cf0c8e8e53a0a23eb459481278e  sdk.tgz' | shasum -a 256 -c -
tar xzf sdk.tgz
sdk="$PWD/Python.xcframework/ios-arm64_x86_64-simulator"
for d in Python.xcframework/lib "$sdk/lib-arm64" "$sdk/lib"; do
  if [[ -d "$d/python3.15" ]]; then ls "$d/python3.15/lib-dynload" || true; fi
done
xcrun --sdk iphonesimulator clang -target arm64-apple-ios16.0-simulator -isysroot "$(xcrun --sdk iphonesimulator --show-sdk-path)" -F"$sdk" -framework Python -Wl,-fatal_warnings,-rpath,"$sdk" scripts/python-session/probe.c -o probe
xcrun otool -L probe
xcrun vtool -show-build probe
sim=$(xcrun simctl list devices available -j | python3 -c 'import sys,json; print(next(d["udid"] for r,ds in json.load(sys.stdin)["devices"].items() if ".iOS-26-" in r for d in ds if d["name"].startswith("iPhone")))')
xcrun simctl boot "$sim"
xcrun simctl spawn "$sim" "$PWD/probe" "$sdk"
