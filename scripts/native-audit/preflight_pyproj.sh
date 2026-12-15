#!/usr/bin/env bash
# Check the real Cython-generated call sites without a desktop PROJ library.
set -euo pipefail
root=$PWD
python3.12 -m venv .venv
source .venv/bin/activate
cat > requirements.txt <<'PINS'
cython==3.2.4 --hash=sha256:55b6c44cd30821f0b25220ceba6fe636ede48981d2a41b9bbfe3c7902ce44ea7
setuptools==80.9.0 --hash=sha256:062d34222ad13e0cc312a4c02d73f059e86a4acbfbdea8f8f76b28c99f306922
wheel==0.45.1 --hash=sha256:708e7481cc80179af0e556bbf0cc00b8444c7321e2700b8d8580231d13017248
PINS
python -m pip install --only-binary=:all: --require-hashes -r requirements.txt
curl -fsSL --proto '=https' https://files.pythonhosted.org/packages/source/p/pyproj/pyproj-3.8.0.tar.gz -o pyproj.tar.gz
echo 'efa59725bba68bf97fa808b61302df32934acdceb6a5c92a8dd0e71dc266a876  pyproj.tar.gz' | sha256sum -c -
tar xf pyproj.tar.gz
python scripts/native-audit/pyproj_consumer.py pyproj-3.8.0
export PROJ_DIR="$root/report" PROJ_LIBDIR="$root/report" PROJ_INCDIR="$root/report" PROJ_VERSION=9.6.2
cd pyproj-3.8.0
python setup.py --name
inc=$(python -c 'import sysconfig; print(sysconfig.get_path("include"))')
for f in pyproj/*.c; do
    clang -fPIC -I"$inc" -I"$PROJ_INCDIR" -c "$f" -o "$f.o"
    nm -u "$f.o" | awk '{print $NF}' > "$f.imports"
    if grep -E '^(proj|geod)_' "$f.imports"; then exit 1; fi
done
python - <<'PY'
from pathlib import Path
exports = {s[1:] for s in Path("../report/exports.txt").read_text().splitlines()}
files = sorted(Path("pyproj").glob("*.c.imports"))
if len(files) != 10:
    raise ValueError(files)
for path in files:
    symbols = {s for s in path.read_text().splitlines() if s.startswith(("shared_proj_", "shared_geod_"))}
    print(path.name, len(symbols))
    if symbols-exports or (path.stem.split(".")[0] in {"_context", "_geod", "_crs", "_transformer"} and not symbols):
        raise ValueError(path)
PY
