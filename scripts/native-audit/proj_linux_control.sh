#!/usr/bin/env bash
# A Linux-only control. No Apple target tools, generated SDKs or application data.
set -euo pipefail
root=$PWD
sha=7c3d4a1fa9c1d5a3941b5eaee7c8d149f5936f54
curl --proto '=https' -fsSL "https://codeload.github.com/OSGeo/PROJ/tar.gz/$sha" -o proj.tar.gz
echo '382b56c78dc97ba824f3d6766cf71939817135b90a9031418f9a8acd96ba7a8d  proj.tar.gz' | sha256sum -c -
tar xf proj.tar.gz
cmake -S "PROJ-$sha" -B host-build -G Ninja -DCMAKE_BUILD_TYPE=Release \
    '-DCMAKE_CXX_FLAGS_RELEASE=-O1 -DNDEBUG' -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DCMAKE_INSTALL_PREFIX="$root/static" -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS=OFF \
    -DBUILD_APPS=OFF -DBUILD_TESTING=OFF -DENABLE_CURL=OFF -DENABLE_TIFF=OFF
cmake --build host-build --target install --parallel 4
test -s static/lib/libproj.a
mkdir -p shared/lib
ln -s "$root/static/include" shared/include
g++ -shared -Wl,-z,defs,-soname,libproj.so -o shared/lib/libproj.so \
    -Wl,--whole-archive static/lib/libproj.a -Wl,--no-whole-archive -lsqlite3 -lm -lpthread -ldl
python3.12 -m venv env
cat > requirements.txt <<'PINS'
cython==3.2.4 --hash=sha256:55b6c44cd30821f0b25220ceba6fe636ede48981d2a41b9bbfe3c7902ce44ea7
setuptools==80.9.0 --hash=sha256:062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922
wheel==0.45.1 --hash=sha256:708e7481cc80179af0e556bbf0cc00b8444c7321e2700b8d8580231d13017248
certifi==2025.8.3 --hash=sha256:f6c12493cfb1b06ba2ff328595af9350c65d6644968e5d3a2ffd78699af217a5
PINS
env/bin/python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
curl -fsSL --proto '=https' https://files.pythonhosted.org/packages/source/p/pyproj/pyproj-3.8.0.tar.gz -o pyproj-3.8.0.tar.gz
echo 'efa59725bba68bf97fa808b61302df32934acdceb6a5c92a8dd0e71dc266a876  pyproj-3.8.0.tar.gz' | sha256sum -c -
export PROJ_VERSION=9.6.2 PROJ_NETWORK=OFF CFLAGS="-O0 -g0"
export LDFLAGS="-Wl,--no-as-needed -lsqlite3 -lstdc++ -lm -ldl -lpthread -Wl,--as-needed -Wl,-z,now"
control() (
    mode=$1
    export PROJ_DIR="$root/$mode" PROJ_LIBDIR="$root/$mode/lib"
    env/bin/python -m pip install --no-build-isolation --no-cache-dir --no-deps --no-index \
        --target "$root/$mode/packages" ./pyproj-3.8.0.tar.gz
    export PYTHONPATH="$root/$mode/packages"
    for image in "$PROJ_DIR"/packages/pyproj/{_transformer,_context,_crs}*.so; do
        test -f "$image"
        ldd "$image" > "$mode.linkage"
        cat "$mode.linkage"
        if grep -q 'not found' "$mode.linkage"; then exit 1; fi
        if [[ "$mode" = shared ]]; then
            grep -F "libproj.so => $root/shared/lib/libproj.so " "$mode.linkage"
        elif grep -Fq libproj "$mode.linkage"; then exit 1
        else
            nm --defined-only "$image" > "$mode.symbols"
            grep -E ' [tT] proj_context_create$' "$mode.symbols"
        fi
    done
    echo "Host linkage $mode"
    EXPECT_PROJ=9.6.2 env/bin/python -u scripts/native-audit/projection_reference.py
)
control static > static.log 2>&1 & one=$!
control shared > shared.log 2>&1 & two=$!
status=0
wait "$one" || status=1
wait "$two" || status=1
tail -n 32 static.log shared.log
exit "$status"
