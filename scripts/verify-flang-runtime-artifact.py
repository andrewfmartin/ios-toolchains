#!/usr/bin/env python3
"""Verify exact successful Flang runtime and separate execution evidence."""
import argparse
import hashlib
import pathlib
import zipfile

DIGESTS = {
    "flang-runtime": "c205b0dcaa02868ac3b86a9842fab531218ba9677937b64167c03afebdbf758f",
    "flang-simulator": "249644befb9a86ce51b4972e5233fad647fe006be07a0a90b07b4fb985b13a35",
}

def verify_manifest(z, prefix, exclusions):
    manifest = {}
    for line in z.read(prefix+"SHA256SUMS").decode().splitlines():
        h, name = line.split(maxsplit=1)
        rel = name.removeprefix("./")
        path = pathlib.PurePosixPath(rel)
        if path.is_absolute() or ".." in path.parts or rel in manifest:
            raise RuntimeError("Invalid manifest path")
        manifest[rel] = h
    actual = {n[len(prefix):] for n in z.namelist() if n.startswith(prefix) and not n.endswith("/")}
    if actual != set(manifest) | exclusions:
        raise RuntimeError("Manifest coverage mismatch: "+prefix)
    for rel,h in manifest.items():
        if hashlib.sha256(z.read(prefix+rel)).hexdigest()!=h:
            raise RuntimeError("Member digest mismatch: "+prefix+rel)
    print(prefix or "SDK root", len(manifest), "verified manifest entries")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("kind",choices=DIGESTS)
    p.add_argument("archive",type=pathlib.Path)
    a=p.parse_args()
    with a.archive.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=DIGESTS[a.kind]:
            raise RuntimeError("Artifact digest mismatch")
    with zipfile.ZipFile(a.archive) as z:
        if len(z.namelist())!=len(set(z.namelist())) or z.testzip() is not None:
            raise RuntimeError("Invalid archive")
        if a.kind=="flang-runtime":
            verify_manifest(z,"",{"SHA256SUMS","iphoneos/SHA256SUMS","iphonesimulator/SHA256SUMS","reports/build.log"})
            for sdk in ("iphoneos","iphonesimulator"):
                verify_manifest(z,sdk+"/",{"SHA256SUMS"})
                rel=z.read(sdk+"/runtime-relative-path.txt").decode().strip()
                if rel!="lib/clang/22/lib/ios/libflang_rt.runtime.a":
                    raise RuntimeError("Unexpected runtime path")
                if not z.read(sdk+"/"+rel).startswith(b"!<arch>\n"):
                    raise RuntimeError("Invalid runtime archive")
                if "compiled and linked successfully" not in z.read("reports/"+sdk+"-validated.txt").decode():
                    raise RuntimeError("Missing target validation")
            if "Fortran result=54.000 status=0" not in z.read("reports/host-fixture.txt").decode():
                raise RuntimeError("Host numerical fixture missing")
        else:
            handled=z.read("handled-command.txt").decode()
            if not all(x in handled for x in ("Synchronous CMDSTAT= -1","Asynchronous CMDSTAT= -1","Fortran result=54.000 status=0","Fortran command capability status=0")):
                raise RuntimeError("Missing successful simulator results")
            rc=int(z.read("unhandled-exit-status.txt").decode())
            if rc in (0,99) or "External command execution is not supported on iOS." not in z.read("unhandled-command.txt").decode():
                raise RuntimeError("Unexpected unhandled failure behavior")
            print("Simulator numerical and handled/unhandled failure evidence verified; exit status",rc)

if __name__=="__main__":
    main()
