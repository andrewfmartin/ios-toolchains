#!/bin/bash
set -euo pipefail
root=$PWD
mkdir -p receipt
git rev-parse HEAD > receipt/recipe.sha
git -C donor rev-parse HEAD > receipt/donor.sha
shasum -a 256 scripts/node-hooks/{hooks.h,hooks.inc,heap.inc,command.py,patch.py,api.inc} > receipt/patch.sha256
export NODE_IOS_CACHE="$RUNNER_TEMP/node-$GITHUB_RUN_ID"
export NODE_IOS_XCFRAMEWORK="$root/node.xcframework"
export NODE_IOS_JOBS=6
export PATCHER="$root/scripts/node-hooks/patch.py"
python3 scripts/node-hooks/command.py donor/node/node-command.cc
curl -fsSL --retry 2 https://github.com/demrom/ios_system/releases/download/ios-system-preview-2c560334ecca/ios_system.xcframework.zip -o system.zip
echo 'bac0689c792901cbf410899162c06ab22a950b032adfb5f94b5c3ab6a661e883  system.zip' | shasum -a 256 -c -
unzip -q system.zip
export IOS_SYSTEM_XCFRAMEWORK="$root/ios_system.xcframework"
for slice in "$IOS_SYSTEM_XCFRAMEWORK"/ios-arm64*-simulator; do
  export IOS_SYSTEM_SIMULATOR_SLICE="${slice##*/}"
done
test -d "$slice"
python3 - <<'PY'
from pathlib import Path
p=Path('donor/node/build.sh')
s=p.read_text()
assert '717244a8d757672ec86aae5077fca31e50f84b094441ec51bdf397aab12c304e' in s
for anchor, replacement in [
    ('apply_patches "$source" $node_patches', 'apply_patches "$source" $node_patches\n        python3 "$PATCHER" "$source"'),
    ('-Wl,-exported_symbol,_node_ios_main', '-Wl,-exported_symbol,_node_ios_main,-exported_symbol,_node_memory_begin_v1,-exported_symbol,_node_memory_begin_v2,-exported_symbol,_node_memory_end_v1')]:
    assert s.count(anchor)==1
    s=s.replace(anchor,replacement)
p.write_text(s)
PY
for stage in node device package; do
  bash donor/node/build.sh "$stage"
  cp "$NODE_IOS_CACHE/source/config.gypi" "receipt/$stage.config"
done
cp "$NODE_IOS_CACHE/source/LICENSE" receipt/LICENSE-Node
cp donor/LICENSE receipt/LICENSE-donor
for slice in ios-arm64 ios-arm64-simulator; do
  binary="node.xcframework/$slice/node.framework/node"
  xcrun nm -gU "$binary" > "receipt/$slice.exports"
  for symbol in node_memory_begin_v1 node_memory_begin_v2 node_memory_end_v1 node_ios_main; do
    grep " T _$symbol$" "receipt/$slice.exports"
  done
  xcrun vtool -show-build "$binary" > "receipt/$slice.platform"
  platform=IOS
  if [[ $slice == *simulator ]]; then platform=IOSSIMULATOR; fi
  grep -E "platform +$platform$" "receipt/$slice.platform"
  grep -E 'minos +16\.0$' "receipt/$slice.platform"
  xcrun otool -L "$binary" > "receipt/$slice.link"
  shasum -a 256 "$binary" >> receipt/hashes
done
ditto -c -k --keepParent node.xcframework node.xcframework.zip
shasum -a 256 node.xcframework.zip >> receipt/hashes
