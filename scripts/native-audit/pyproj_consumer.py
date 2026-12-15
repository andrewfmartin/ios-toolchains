"""Bind pyproj 3.8.0 to one shared owner of the preserved static PROJ code."""
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys
import zipfile

from arrow_closure import imports, PYTHON
from macho_inventory import inspect
from proj_provider import DATABASE, TARGETS, preflight

IDENTITY = "@rpath/libproj_shared.dylib"
PACKAGE_IMAGE = "pyproj/.lib/libproj_shared.dylib"
MODULES = {"_crs", "_context", "_transformer", "_compat", "_geod", "_network",
           "_sync", "_version", "list", "database"}


def patch_sources(src):
    def replace(name, old, new):
        path = src/name
        contents = path.read_text()
        if contents.count(old) != 1:
            raise ValueError("unexpected upstream source: "+name+" "+old)
        path.write_text(contents.replace(old, new))
    replace("pyproj/_geod.pxd", 'extern from "geodesic.h"', 'extern from "proj_shared.h"')
    replace("pyproj/proj.pxi", 'extern from "proj.h"', 'extern from "proj_shared.h"')
    replace("setup.py", 'libraries = ["proj"]', 'libraries = ["proj_shared"]')
    replace("setup.py", 'library_dirs if os.name != "nt" and sys.platform != "cygwin" else None',
            'library_dirs if os.name != "nt" and sys.platform not in ("cygwin", "ios") else None')


def link_provider(sdk, prefix, directory):
    preflight(sdk, prefix, directory, clang=subprocess.check_output(["xcrun", "--find", "clang"], text=True).strip())
    # Link only the typed facade and the original, verified archive. No static
    # PROJ archive is on the Cython consumers' library search path.
    sysroot = subprocess.check_output(["xcrun", "--sdk", sdk, "--show-sdk-path"], text=True).strip()
    lib = directory/"libproj_shared.dylib"
    subprocess.run(["xcrun", "--sdk", sdk, "clang++", "-target", TARGETS[sdk], "-isysroot", sysroot,
                    "-dynamiclib", "-Wl,-undefined,error", "-install_name", IDENTITY,
                    "-Wl,-exported_symbols_list,"+str(directory/"exports.txt"),
                    str(directory/"provider.o"), str(prefix/"lib/libproj.a"), "-lsqlite3",
                    "-o", str(lib)], check=True)
    exports = set(subprocess.check_output(["xcrun", "nm", "-gjU", str(lib)], text=True).splitlines())
    if exports != set((directory/"exports.txt").read_text().splitlines()):
        raise ValueError("shared PROJ public surface mismatch")
    return lib


def stage(src, sdk, prefix, directory):
    patch_sources(src)
    lib = link_provider(sdk, prefix, directory)
    (src/PACKAGE_IMAGE).parent.mkdir(exist_ok=True)
    shutil.copyfile(lib, src/PACKAGE_IMAGE)
    shutil.copytree(prefix/"share/proj", src/"pyproj/proj_dir/share/proj", dirs_exist_ok=True)
    framework = Path.home()/"Library/Caches/cibuildwheel/python-3.15.3-iOS-XCframework/Python.xcframework"
    framework /= "ios-arm64" if sdk == "iphoneos" else "ios-arm64_x86_64-simulator"
    return dict(PROJ_DIR=str(prefix), PROJ_VERSION="9.6.2", PROJ_LIBDIR=str(directory),
                PROJ_INCDIR=str(directory), PROJ_WHEEL="1", BLI_PYTHON_TARGET=sdk,
                BLI_PYTHON_LINK_FILE=str(directory/"python.ini"),
                LDFLAGS=f"-F{framework} -framework Python -Wl,-undefined,error")


def audit(wheel, sdk, directory):
    exports = set((directory/"exports.txt").read_text().splitlines())
    expected = (directory/"libproj_shared.dylib").read_bytes()
    consumers, seen = set(), set()
    with zipfile.ZipFile(wheel) as z:
        names = z.namelist()
        if (len(set(names)) != len(names) or [n for n in names if n.endswith(".dylib")] != [PACKAGE_IMAGE]
                or any(n.endswith(".a") for n in names) or z.read(PACKAGE_IMAGE) != expected):
            raise ValueError("unexpected or substituted PROJ owner")
        if hashlib.sha256(z.read("pyproj/proj_dir/share/proj/proj.db")).hexdigest() != DATABASE:
            raise ValueError("offline database mismatch")
        for path in [PACKAGE_IMAGE]+[n for n in names if n.endswith(".so")]:
            blob = z.read(path)
            info = inspect(blob)
            ver, = info["build_versions"]
            if info["kind"] != 6 or ver["minimum"] != 0x100000 or ver["platform"] != (2 if sdk == "iphoneos" else 7):
                raise ValueError("wrong platform or deployment "+path)
            if any(not r.startswith(("@loader_path/", "@executable_path/")) or ".." in r.split("/")
                   for r in info["rpaths"]):
                raise ValueError("unexpected search path "+path)
            deps = [d["name"] for d in info["dependencies"]]
            system = ("/usr/lib/", "/System/Library/Frameworks/")
            if len(deps) != len(set(deps)) or any(not x.startswith(system) and x not in (PYTHON, IDENTITY) for x in deps):
                raise ValueError("unexpected library "+path)
            bindings = imports(blob, deps)
            if path == PACKAGE_IMAGE:
                if info["install_names"] != [IDENTITY] or any(not d.startswith(system) for d in deps):
                    raise ValueError("invalid shared provider")
                continue
            module = Path(path).name.split(".")[0]
            if path != f"pyproj/{module}.cpython-315-{sdk}.so" or info["install_names"] != ["@rpath/"+Path(path).name]:
                raise ValueError("wrong Python ABI or install name "+path)
            if module in seen or module not in MODULES or PYTHON not in deps:
                raise ValueError("ambiguous or unlinked Python module "+path)
            seen.add(module)
            for symbol, library in bindings.items():
                if symbol.startswith(("_Py", "__Py")) and library != PYTHON:
                    raise ValueError("wrong Python ordinal "+symbol)
                if symbol.startswith(("_proj_", "_geod_")):
                    raise ValueError("direct PROJ reference "+symbol)
                if symbol.startswith(("_shared_proj_", "_shared_geod_")) or library == IDENTITY:
                    if library != IDENTITY or symbol not in exports:
                        raise ValueError("incorrect provider binding "+symbol)
                    consumers.add(module)
            from state_ownership import definitions
            if any(f == "PROJ" for f, *_ in definitions(blob)):
                raise ValueError("static PROJ duplicate "+path)
    if seen != MODULES or not {"_crs", "_transformer", "_context", "_geod"} <= consumers:
        raise ValueError("missing PROJ consumers")
    print("Strict pyproj linkage", sdk, sorted(consumers), "shared ABI", len(exports))


if __name__ == "__main__":
    patch_sources(Path(sys.argv[1]))
