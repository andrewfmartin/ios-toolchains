#!/usr/bin/env python3
"""Validate and stage only the native OpenBLAS SDK from the failed SciPy run."""
import argparse
import hashlib
import pathlib
import shutil
import zipfile

EXPECTED = "1e829944d03a523d899fd300570c5c8952e54cf3542ea5e4c45a9da134513449"
PREFIX = "dist-science/openblas/"
TARGETS = ("iphoneos", "iphonesimulator")

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=pathlib.Path)
    p.add_argument("--stage", action="store_true")
    a = p.parse_args()
    if digest(a.archive) != EXPECTED:
        raise RuntimeError("OpenBLAS artifact checksum mismatch")
    with zipfile.ZipFile(a.archive) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or z.testzip() is not None:
            raise RuntimeError("Invalid artifact archive")
        manifest = {}
        for line in z.read(PREFIX+"SHA256SUMS").decode().splitlines():
            h, name = line.split(maxsplit=1)
            rel = name.removeprefix("./")
            path = pathlib.PurePosixPath(rel)
            if path.is_absolute() or ".." in path.parts or rel in manifest:
                raise RuntimeError("Unsafe or duplicate manifest path")
            manifest[rel] = h
        actual = {n[len(PREFIX):] for n in names if n.startswith(PREFIX) and not n.endswith("/")}
        if actual != set(manifest) | {"SHA256SUMS"}:
            raise RuntimeError("OpenBLAS manifest coverage mismatch")
        for rel, h in manifest.items():
            if hashlib.sha256(z.read(PREFIX+rel)).hexdigest() != h:
                raise RuntimeError("OpenBLAS member checksum mismatch: "+rel)
        for sdk in TARGETS:
            for name in ("lib/libopenblas.a", "include/openblas/cblas.h", "include/openblas/lapack.h", "include/openblas/openblas_config.h"):
                if sdk+"/"+name not in manifest:
                    raise RuntimeError("Missing SDK file: "+sdk+"/"+name)
        print("Verified original artifact and", len(manifest), "OpenBLAS manifest entries")
        if a.stage:
            root = pathlib.Path("dist-science/openblas")
            if root.exists() or any(pathlib.Path(".build/science",sdk,"openblas").exists() for sdk in TARGETS):
                raise RuntimeError("Refusing to overwrite existing OpenBLAS SDK")
            for rel in sorted(actual):
                out = root/rel
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(z.read(PREFIX+rel))
            for sdk in TARGETS:
                shutil.copytree(root/sdk, pathlib.Path(".build/science",sdk,"openblas"))
            for sdk in TARGETS:
                name = sdk+"-openblas.txt"
                dest = pathlib.Path("science-report", name)
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read("science-report/"+name))
            print("Staged both verified target SDKs, not SciPy wheels")

if __name__ == "__main__":
    main()
