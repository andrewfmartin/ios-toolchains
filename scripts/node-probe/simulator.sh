#!/bin/bash
set -euo pipefail
xcodebuild -version | grep -Fx 'Xcode 26.4.1'
curl -fsSL --retry 2 https://nightly.link/demrom/a-shell/actions/artifacts/15162493605.zip -o provider.zip
curl -fsSL --retry 2 https://github.com/demrom/ios_system/releases/download/ios-system-preview-2c560334ecca/ios_system.xcframework.zip -o system.zip
echo '2767ae6daa8e78e71b07258e3603574bbcb277fef622b9b78d43f02b091dc350  provider.zip' | shasum -a 256 -c -
echo 'bac0689c792901cbf410899162c06ab22a950b032adfb5f94b5c3ab6a661e883  system.zip' | shasum -a 256 -c -
unzip -q provider.zip node.xcframework.zip
unzip -q node.xcframework.zip
unzip -q system.zip
mkdir Frameworks
cp -R node.xcframework/ios-arm64-simulator/node.framework Frameworks/
cp -R ios_system.xcframework/ios-arm64*-simulator/ios_system.framework Frameworks/
echo '{"node":["MAIN","probe_node","","file"]}' >cmd.json
plutil -convert xml1 cmd.json -o commandDictionary.plist
xcrun --sdk iphonesimulator clang -target arm64-apple-ios16.0-simulator -isysroot "$(xcrun --sdk iphonesimulator --show-sdk-path)" -fobjc-arc -FFrameworks -framework Foundation -framework node -framework ios_system -Wl,-fatal_warnings,-rpath,@executable_path/Frameworks,-exported_symbol,_probe_node scripts/node-probe/session.m -o node-probe
xcrun otool -L node-probe
sim=$(xcrun simctl list devices available -j | python3 -c 'import sys,json; print(next(d["udid"] for r,ds in json.load(sys.stdin)["devices"].items() if ".iOS-26-" in r for d in ds if d["name"].startswith("iPhone")))')
xcrun simctl boot "$sim"
xcrun simctl spawn "$sim" "$PWD/node-probe"
