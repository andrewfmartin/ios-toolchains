"""Link-only aliases for the single storage image. Never ship the alias directory."""
import hashlib
import pathlib
import shutil
import tempfile
from arrow_closure import imports
from macho_inventory import inspect
from state_ownership import definitions

IDENTITY = "@rpath/libstorage.dylib"
PINS = {
    "iphoneos": "94f4afb7f51704a3ed300f2126a402133dfa132be923ed81ee43bc651d921233",
    "iphonesimulator": "47a43e82fd5a57ace1c5d5b29b654d6f4cfe63c7a998eb87dbb53957d8922d19",
}

def validate(blob, sdk):
    if hashlib.sha256(blob).hexdigest() != PINS[sdk]:
        raise ValueError("wrong shared storage receipt")
    info = inspect(blob)
    version, = info["build_versions"]
    if (info["kind"] != 6 or info["install_names"] != [IDENTITY] or
        version["platform"] != (2 if sdk == "iphoneos" else 7) or version["minimum"] != 0x100000 or
        any(not d["name"].startswith(("/usr/lib/", "/System/Library/Frameworks/")) for d in info["dependencies"])):
        raise ValueError("storage image closure mismatch")

def stage(artifact, sdk, deps):
    blob = (pathlib.Path(artifact)/"out"/sdk/"libstorage.dylib").read_bytes()
    validate(blob, sdk)
    # Unique per build. Never mutate either source SDK or use its archive directory.
    root = pathlib.Path(tempfile.mkdtemp(prefix="storage-",dir=deps))
    (root/"lib").mkdir()
    for name in ("hdf5","netcdf"):
        shutil.copytree(deps/name/sdk/"include",root/name/"include")
    image = root/"lib"/"libstorage.dylib"
    image.write_bytes(blob)
    for name in ("hdf5","hdf5_hl","netcdf"):
        (root/"lib"/("lib"+name+".dylib")).hardlink_to(image)
    for name in ("hdf5","netcdf"):
        (root/name/"lib").symlink_to("../lib",target_is_directory=True)
    return root

def verify_consumer(blob, required):
    info = inspect(blob)
    deps = [d["name"] for d in info["dependencies"]]
    if any(family in ("HDF5","NetCDF") for family,*_ in definitions(blob)):
        raise ValueError("embedded storage definitions")
    used = set()
    for symbol, library in imports(blob,deps).items():
        for prefix in ("_H5","_nc_"):
            if symbol.startswith(prefix):
                if library != IDENTITY:
                    raise ValueError("storage ordinal mismatch "+symbol)
                used.add(prefix)
    if not set(required) <= used:
        raise ValueError("missing direct storage import")
    return used
