"""Verify NetCDF's complete HDF5 dependency surface in the preserved iOS archives."""
from collections import Counter
from pathlib import Path
import hashlib
import json
import re

from darwin_archive import external_symbols, members


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def inspect(sdk):
    hdf, nc = Path("hdf5") / sdk, Path("netcdf") / sdk
    headers = (hdf/"include/H5pubconf.h").read_text() + "\n" + (nc/"include/netcdf_meta.h").read_text()
    flags = dict(re.findall(r'^#define\s+(\w+)\s+(\S+)', headers, re.M))
    for name, value in {
        "H5_VERSION": '"1.14.6"', "H5_HAVE_FILTER_DEFLATE": "1",
        "NC_VERSION": '"4.9.3"', "NC_HAS_HDF5": "1", "NC_HAS_DAP2": "0",
        "NC_HAS_DAP4": "0", "NC_HAS_NCZARR": "0", "NC_HAS_BYTERANGE": "0",
        "NC_HAS_PARALLEL": "0"
    }.items():
        require(flags.get(name) == value, name)
    require("H5_HAVE_THREADSAFE" not in flags and "H5_HAVE_ROS3_VFD" not in flags, "changed HDF build")
    require(re.search(r"Threadsafety:\s+OFF", (hdf/"lib/libhdf5.settings").read_text()), "thread policy")
    owners, sizes, required, receipts = {}, {}, set(), {}
    for path in [hdf/"lib/libhdf5.a", hdf/"lib/libhdf5_hl.a", nc/"lib/libnetcdf.a"]:
        data = path.read_bytes()
        counts = Counter()
        for obj, blob in members(data):
            counts["objects"] += 1
            for name, kind, value in external_symbols(blob, sdk):
                if not name.startswith("_H5"):
                    continue
                if kind == 1 and value == 0:
                    counts["references"] += 1
                    if path.name == "libnetcdf.a":
                        required.add(name)
                    continue
                require(path.name != "libnetcdf.a", "NetCDF defines HDF5 state "+name)
                if kind == 1:  # Mach-O tentative common data, not imports.
                    require(sizes.setdefault(name, value) == value, "conflicting common sizes "+name)
                    counts["common"] += 1
                else:
                    require(kind == 15 and name not in owners, "hidden or duplicate definition "+name)
                    owners[name] = path.name
                    counts["definitions"] += 1
        receipts[path.name] = dict(sha256=hashlib.sha256(data).hexdigest(), **counts)
    print(sdk, receipts, "NetCDF HDF5 imports", len(required), "strong owners", len(owners),
          "common names", len(sizes), "missing", sorted(required-owners.keys()))
    require(len(required) == 180 and len(owners) == 3931, "unexpected ABI")
    require(required <= owners.keys(), "unresolved HDF5 storage API")
    require({"_H5is_library_threadsafe", "_H5PLset_loading_state", "_H5Dread", "_H5Fclose"} <= owners.keys(),
            "missing safety or readback APIs")
    return dict(archives=receipts, common=sizes, imports={n: owners[n] for n in sorted(required)},
                executionPolicy="serialized", runtimeAccepted=False)


if __name__ == "__main__":
    reports = {sdk: inspect(sdk) for sdk in ["iphoneos", "iphonesimulator"]}
    for key in ("imports", "common"):
        require(reports["iphoneos"][key] == reports["iphonesimulator"][key], "target drift "+key)
    Path("storage-closure.json").write_text(json.dumps(reports, sort_keys=True, indent=2))
