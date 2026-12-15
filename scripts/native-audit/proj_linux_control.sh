#!/usr/bin/env bash
# A Linux-only control. No Apple target tools, generated SDKs or application data.
set -euo pipefail
root=$PWD
shared=ON
provider=libproj.so
if [[ ${FACADE:-false} == true ]]; then
    shared=OFF
    provider=libproj_shared.so
fi
sha=7c3d4a1fa9c1d5a3941b5eaee7c8d149f5936f54
curl --proto '=https' -fsSL "https://codeload.github.com/OSGeo/PROJ/tar.gz/$sha" -o proj.tar.gz
echo '382b56c78dc97ba824f3d6766cf71939817135b90a9031418f9a8acd96ba7a8d  proj.tar.gz' | sha256sum -c -
tar xf proj.tar.gz
cmake -S "PROJ-$sha" -B host-build -G Ninja -DCMAKE_BUILD_TYPE=Release \
    '-DCMAKE_CXX_FLAGS_RELEASE=-O1 -DNDEBUG' -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DCMAKE_INSTALL_PREFIX="$root/shared" -DCMAKE_INSTALL_LIBDIR=lib -DBUILD_SHARED_LIBS="$shared" \
    -DBUILD_APPS=OFF -DBUILD_TESTING=OFF -DENABLE_CURL=OFF -DENABLE_TIFF=OFF
cmake --build host-build --target install --parallel 4
if [[ $shared == OFF ]]; then
    # Build one Linux PIC archive for this experiment. Keep the unprefixed
    # API local to the shared image as it is in the preserved Apple slices.
    PYTHONPATH=scripts/native-audit python3 - <<'GEN'
from pathlib import Path
from proj_provider import declarations, emit
folder = Path("shared/include")
(folder/"api.h").write_text('#include "proj.h"\n#include "geodesic.h"\n')
emit(folder, declarations(folder/"api.h", ["clang"]))
names = [n[1:] for n in (folder/"exports.txt").read_text().splitlines()]
Path("expected").write_text("\n".join(sorted(names))+"\n")
Path("exports.map").write_text("{ global: " + "; ".join(names) + "; local: *; };\n")
GEN
    clang -std=c11 -fPIC -O2 -fvisibility=hidden -c shared/include/proj_shared.c -o provider.o
    clang++ -shared -Wl,-z,defs -Wl,--version-script=exports.map -Wl,-soname,"$provider" \
        provider.o shared/lib/libproj.a -lsqlite3 -lm -ldl -lpthread -o "shared/lib/$provider"
    nm -D --defined-only "shared/lib/$provider" | awk '{print $NF}' | LC_ALL=C sort > exports
    diff -u expected exports
else
    nm -D --defined-only shared/lib/libproj.so > exports
    for symbol in proj_context_create proj_create_crs_to_crs proj_normalize_for_visualization proj_trans; do
        grep -E " T $symbol$" exports
    done
fi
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
export PROJ_DIR="$root/shared" PROJ_LIBDIR="$root/shared/lib"
source=./pyproj-3.8.0.tar.gz
if [[ $shared == OFF ]]; then
    tar xf "$source"
    source=./pyproj-3.8.0
    env/bin/python scripts/native-audit/pyproj_consumer.py "$source"
fi
env/bin/python -m pip install --no-build-isolation --no-cache-dir --no-deps --no-index \
    --target "$PROJ_DIR/packages" "$source"
export PYTHONPATH="$PROJ_DIR/packages"
for image in "$PROJ_DIR"/packages/pyproj/{_transformer,_context,_crs,_geod}*.so; do
    test -f "$image"
    echo "$image"
    ldd "$image" > linkage
    cat linkage
    if grep -q 'not found' linkage; then exit 1; fi
    grep -F "$provider" linkage | grep -F "=> $PROJ_DIR/lib/"
    nm --defined-only "$image" > symbols
    if grep -E ' [tT] proj_(context_create|trans|normalize_for_visualization)$' symbols; then exit 1; fi
done
EXPECTED_PROVIDER="$(realpath "shared/lib/$provider")" EXPECT_PROJ=9.6.2 \
    env/bin/python -u scripts/native-audit/projection_reference.py
