#!/usr/bin/env python3
"""Verify exact compiler checkpoint and safely restore its regular files."""
import argparse
import hashlib
import io
import pathlib
import tarfile
import zipfile

OUTER = "972a232b927b8dd1b2f476fa4adf972e29ab6336947ee798da8f47a0a3825f3b"
INNER = "09c281ae7940ce6d3e368e4c4d5d75ddd61967f1e42d19c9dd89322445ea82a2"
COMPILER = "a49e36db896e4deaacc0dbdb14cf44be6977c7b0a43bf8e0d75439681855bfe2"
ROOT = "fortran-host-compiler/"
FILES = {"bin/flang", "LICENSE.TXT", "flang-version.txt", "host-compiler-dependencies.txt", "SOURCE.txt", "SHA256SUMS"}

def sha(b):
    return hashlib.sha256(b).hexdigest()

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("archive", type=pathlib.Path)
    ap.add_argument("--stage", action="store_true")
    a = ap.parse_args()
    with a.archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != OUTER:
            raise RuntimeError("Outer checkpoint checksum mismatch")
    with zipfile.ZipFile(a.archive) as z:
        if sorted(z.namelist()) != ["fortran-host-compiler.tar.gz", "fortran-host-compiler.tar.gz.sha256"] or z.testzip():
            raise RuntimeError("Unexpected checkpoint ZIP contents")
        if z.read("fortran-host-compiler.tar.gz.sha256").decode().split() != [INNER, "fortran-host-compiler.tar.gz"]:
            raise RuntimeError("Inner manifest mismatch")
        data = z.read("fortran-host-compiler.tar.gz")
    if sha(data) != INNER:
        raise RuntimeError("Inner checkpoint checksum mismatch")
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as t:
        members = t.getmembers()
        names = {m.name for m in members if m.isfile()}
        if len({m.name for m in members}) != len(members) or names != {ROOT+n for n in FILES} or any(not m.isfile() and not (m.isdir() and m.name in ("fortran-host-compiler", "fortran-host-compiler/bin")) for m in members):
            raise RuntimeError("Unexpected tar entries")
        sums = {}
        for line in t.extractfile(ROOT+"SHA256SUMS").read().decode().splitlines():
            h,n = line.split()
            if n in sums:
                raise RuntimeError("Duplicate checksum")
            sums[n] = h
        if set(sums) != FILES-{"SHA256SUMS"} or sums["bin/flang"] != COMPILER:
            raise RuntimeError("Unexpected compiler manifest")
        for n,h in sums.items():
            if sha(t.extractfile(ROOT+n).read()) != h:
                raise RuntimeError("Checkpoint member checksum mismatch: "+n)
        if a.stage:
            root = pathlib.Path("fortran-host-compiler")
            root.mkdir(exist_ok=False)
            for n in sorted(FILES):
                dest = root/n
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(t.extractfile(ROOT+n).read())
                dest.chmod(0o755 if n=="bin/flang" else 0o644)
    print("Verified exact checkpoint, inner archive and all five member checksums")

if __name__ == "__main__":
    main()
