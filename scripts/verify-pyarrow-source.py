#!/usr/bin/env python3
"""Cheap source-only PyArrow preflight; never claims a target compile."""
import argparse
import hashlib
import io
import json
import pathlib
import tarfile
import urllib.request

from patch_pyarrow_ios import patch_cmakelists, patch_module, SOURCE_SHA256

VERSION = "26.0.1"

def require(ok, message):
    if not ok:
        raise RuntimeError(message)

def validate_source(data, expected_sha):
    digest = hashlib.sha256(data).hexdigest()
    require(digest == expected_sha == SOURCE_SHA256, "PyArrow source digest mismatch")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        files = [m for m in t.getmembers() if m.isfile()]
        mains = [m for m in files if len(pathlib.PurePosixPath(m.name).parts) == 2
                 and pathlib.PurePosixPath(m.name).name == "CMakeLists.txt"]
        modules = [m for m in files if pathlib.PurePosixPath(m.name).name == "FindPython3Alt.cmake"]
        require(len(mains) == len(modules) == 1, "Unexpected PyArrow source CMake inventory")
        roots = {pathlib.PurePosixPath(m.name).parts[0] for m in mains + modules}
        require(len(roots) == 1, "CMake files do not share a source root")
        original = [t.extractfile(m).read() for m in mains + modules]
    patched = [patch_cmakelists(original[0].decode()), patch_module(original[1].decode())]
    return {"version": VERSION, "source_sha256": digest,
            "files": [{"path": m.name, "original_sha256": hashlib.sha256(o).hexdigest(),
                       "patched_sha256": hashlib.sha256(p.encode()).hexdigest()}
                      for m, o, p in zip(mains + modules, original, patched)],
            "scope": "Source anchors only; target CMake configure, linkage and runtime pending"}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--report", type=pathlib.Path, required=True)
    a = p.parse_args()
    with urllib.request.urlopen("https://pypi.org/pypi/pyarrow/" + VERSION + "/json", timeout=90) as f:
        meta = json.load(f)
    require(meta["info"]["version"] == VERSION, "Unexpected source version")
    sdists = [u for u in meta["urls"] if u["packagetype"] == "sdist" and not u.get("yanked")
              and u["filename"].endswith(".tar.gz")]
    require(len(sdists) == 1, "Expected one PyArrow source distribution")
    src = sdists[0]
    with urllib.request.urlopen(src["url"], timeout=90) as f:
        result = validate_source(f.read(), src["digests"]["sha256"])
    a.report.parent.mkdir(parents=True, exist_ok=True)
    a.report.write_text(json.dumps(result, indent=2) + "\n")
    print("PyArrow source patch anchors verified; no target compile performed")

if __name__ == "__main__":
    main()
