#!/usr/bin/env bash
set -euo pipefail
sw_vers
test "$(uname -m)" = arm64
xcodebuild -version | tee toolchain
grep -Fx 'Xcode 26.4.1' toolchain
grep -Fx 'Build version 17E202' toolchain
for sdk in iphoneos iphonesimulator; do
  test "$(xcrun --sdk "$sdk" --show-sdk-version)" = 26.4
  xcrun --sdk "$sdk" --show-sdk-build-version
done
xcrun simctl list runtimes
for n in hdf5 netcdf; do
  gh release download "science-$n-49161169659-1" --pattern "$n-ios-arm64.zip" --output "$n.zip"
done
shasum -a 256 -c - <<'PINS'
1bb8c837ffaef753b3ea07c693f3575e013273f19234862084289b6b6d32fa47  hdf5.zip
93c7143a3bc3b9e3c630b56b2b328748e65b44e8704bc29dd1a27198f8819972  netcdf.zip
PINS
for n in hdf5 netcdf; do
  unzip -q "$n.zip"
  (cd "$n" && shasum -a 256 -c SHA256SUMS)
done
python3 scripts/native-audit/storage_provider.py
for sdk in iphoneos iphonesimulator; do
  target=arm64-apple-ios16.0
  if [[ $sdk == iphonesimulator ]]; then target+=-simulator; fi
  cc=(xcrun --sdk "$sdk" clang -target "$target" -isysroot "$(xcrun --sdk "$sdk" --show-sdk-path)" -Wl,-undefined,error)
  dir=out/$sdk
  mkdir -p "$dir"
  "${cc[@]}" -dynamiclib -Wl,-install_name,@rpath/libstorage.dylib \
    -Wl,-force_load,netcdf/$sdk/lib/libnetcdf.a -Wl,-force_load,hdf5/$sdk/lib/libhdf5_hl.a \
    -Wl,-force_load,hdf5/$sdk/lib/libhdf5.a -lz -lm -o "$dir/libstorage.dylib"
  xcrun nm -gjU "$dir/libstorage.dylib" > "$dir/exports"
  for name in _H5open _H5Fclose _H5Dread _H5PLset_loading_state _nc_create _nc_open; do
    test "$(grep -Fxc "$name" "$dir/exports")" = 1
  done
  "${cc[@]}" -Ihdf5/$sdk/include -Inetcdf/$sdk/include scripts/native-audit/storage_control.c \
    -L"$dir" -lstorage -Wl,-rpath,@executable_path -o "$dir/check"
  xcrun otool -L "$dir/check"
  shasum -a 256 "$dir/libstorage.dylib"
done
id=$(xcrun simctl create StorageCheck com.apple.CoreSimulator.SimDeviceType.iPhone-16 com.apple.CoreSimulator.SimRuntime.iOS-26-4)
trap 'xcrun simctl delete "$id"' EXIT
xcrun simctl bootstatus "$id" -b
SIMCTL_CHILD_HDF5_PLUGIN_PRELOAD=:: xcrun simctl spawn "$id" "$PWD/out/iphonesimulator/check"
