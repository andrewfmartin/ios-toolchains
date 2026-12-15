"""Stage a temporary simulator import tree. Originals remain immutable."""
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import stat
import subprocess
import tempfile
import zipfile
from macho_inventory import inspect

base = Path("scientific-python-iphonesimulator.zip")
candidate = Path("wheels.zip")
sdk = "iphonesimulator"
suffix = ".cpython-315-iphonesimulator.so"
legacy = ".cpython-315-darwin.so"
seen = set()
images = []
providers = {}
selected = set()


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def stage(wheel, archive):
    name = PurePosixPath(wheel).name
    package = name.split("-")[0].lower()
    require(package not in selected, "duplicate distribution "+package)
    selected.add(package)
    with zipfile.ZipFile(io.BytesIO(archive.read(wheel))) as z:
        print(name, flush=True)
        for entry in z.infolist():
            if entry.is_dir():
                continue
            p = PurePosixPath(entry.filename)
            require(not p.is_absolute() and ".." not in p.parts and not stat.S_ISLNK(entry.external_attr >> 16), str(p))
            if p.suffix == ".a":
                continue
            dest = str(p)
            if dest.endswith(legacy):
                dest = dest[:-len(legacy)] + suffix
            require(dest.casefold() not in seen, "collision "+dest)
            seen.add(dest.casefold())
            data = z.read(entry)
            if dest.endswith((".so",".dylib")):
                image = inspect(data)
                require(image and image["kind"] == 6 and image["flags"] & 0x80, dest+" binary type")
                ver, = image["build_versions"]
                require(ver["platform"]==7 and ver["minimum"]<=0x100000, dest+" platform")
                identity, = image["install_names"]
                require(identity not in providers, f"duplicate {identity} {dest}")
                providers[identity] = dest
                for dep in image["dependencies"]:
                    ref = dep["name"]
                    require(ref.startswith(("/System/Library/", "/usr/lib/")) or ref in
                            ("@rpath/libarrow_python.dylib","@rpath/Python.framework/Python"), dest+" "+ref)
                if dest.endswith(".so"):
                    require(dest.endswith(suffix), "unrecognized extension "+dest)
                    binary.write_bytes(data)
                    symbols = subprocess.check_output(["llvm-nm","--defined-only","--extern-only","--just-symbol-name",str(binary)],text=True)
                    require("_PyInit_"+p.name.split(".")[0] in symbols.splitlines(), dest+" missing initializer")
                images.append(dict(source=str(p), dest=dest, digest=hashlib.sha256(data).hexdigest(), metadata=image))
            out.writestr(dest, data)


with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile("site.zip","x",zipfile.ZIP_DEFLATED) as out:
    binary = Path(tmp)/"target"
    with zipfile.ZipFile(base) as original:
        for item in original.namelist():
            if item.endswith(".whl") and not PurePosixPath(item).name.startswith("pyarrow-"):
                stage(item, original)
    with zipfile.ZipFile(candidate) as replacement:
        wheel, = [p for p in replacement.namelist() if PurePosixPath(p).name.startswith("pyarrow-26.0.1-") and p.endswith("arm64_iphonesimulator.whl")]
        stage(wheel, replacement)
    require(providers.get("@rpath/libarrow_python.dylib")=="pyarrow/libarrow_python.dylib","missing runtime")
    require(len(images)==263, f"unexpected image count {len(images)}")
Path("stage.json").write_text(json.dumps(images,indent=2))
print("Staged images",len(images),"suffix mappings",sum(x["source"]!=x["dest"] for x in images))
