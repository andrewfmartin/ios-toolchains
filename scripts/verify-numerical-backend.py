#!/usr/bin/env python3
"""Verify pinned successful numerical artifacts and stage only OpenBLAS."""
import argparse, hashlib, pathlib, re, zipfile
DATA = {
  "openblas-fortran-device": [
    "iphoneos",
    "openblas",
    "664e95f4fedfb086f5e748c8f8ac0fdf907090b25c26be43cbd060801c9d4dcf"
  ],
  "openblas-fortran-sim": [
    "iphonesimulator",
    "openblas",
    "b28bff5e4a9b6ca55d07a36c367d4bbbad843bcbd9896ff1ea0a43d6c1441f36"
  ],
  "reference-lapack-device": [
    "iphoneos",
    "reference",
    "0b49f61a5f33740c689979977da84beae1f0476ee00ebc824075e76ba00714f6"
  ],
  "accelerate-device": [
    "iphoneos",
    "accelerate",
    "6de91e20e4929cca8f06702bc7b6994e74c0a96776727e1d78727acd7efb7c50"
  ],
  "accelerate-sim": [
    "iphonesimulator",
    "accelerate",
    "46b7ee428dd7fbec925a27649be3d4b9086fa3aa697c7a651069aa26cc7836a1"
  ]
}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("kind",choices=DATA)
    p.add_argument("archive",type=pathlib.Path)
    p.add_argument("--stage",action="store_true")
    a=p.parse_args()
    sdk,backend,digest=DATA[a.kind]
    with a.archive.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=digest: raise RuntimeError("Artifact digest mismatch")
    prefix=f"openblas-fortran-sdk/{sdk}/" if backend=="openblas" else f"backend-sdk/{backend}/{sdk}/"
    reports=f"openblas-fortran-report/{sdk}/" if backend=="openblas" else f"backend-report/{backend}/{sdk}/"
    with zipfile.ZipFile(a.archive) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or z.testzip() is not None: raise RuntimeError("Invalid archive")
        manifest={}
        for line in z.read(prefix+"SHA256SUMS").decode().splitlines():
            h,name=line.split(maxsplit=1)
            rel=name.removeprefix("./")
            path=pathlib.PurePosixPath(rel)
            if path.is_absolute() or ".." in path.parts or rel in manifest: raise RuntimeError("Unsafe manifest path")
            manifest[rel]=h
        actual={n[len(prefix):] for n in names if n.startswith(prefix) and not n.endswith("/")}
        if actual!=set(manifest)|{"SHA256SUMS"}: raise RuntimeError("Manifest coverage mismatch")
        for rel,h in manifest.items():
            if hashlib.sha256(z.read(prefix+rel)).hexdigest()!=h: raise RuntimeError("Member digest mismatch: "+rel)
        platform="IOS" if sdk=="iphoneos" else "IOSSIMULATOR"
        if not re.search(r"(?m)^\s*platform\s+"+platform+r"\s*$",z.read(reports+"target-link.txt").decode()):
            raise RuntimeError("Incorrect target platform")
        if sdk=="iphonesimulator" and "DGESV DSYEV DGESVD ZGESV DGEMM numerical fixtures passed" not in z.read(reports+"simulator-execution.txt").decode():
            raise RuntimeError("Missing simulator evidence")
        if backend=="openblas":
            for rel in ("lib/libopenblas.a","include/openblas/cblas.h","include/openblas/lapack.h","include/openblas/openblas_config.h"):
                if rel not in manifest: raise RuntimeError("Missing SDK member "+rel)
            if z.read(prefix+"source-revision.txt").decode().strip()!="e0166008be8e466242aa76b2ff75ce3f0fbf574a": raise RuntimeError("Wrong revision")
            if not z.read(prefix+"lib/libopenblas.a").startswith(b"!<arch>\n"): raise RuntimeError("Invalid library")
        if a.stage:
            if backend!="openblas": raise RuntimeError("Only OpenBLAS stages into SciPy")
            dest=pathlib.Path(".build/science",sdk,"openblas")
            if dest.exists(): raise RuntimeError("Refusing to overwrite SDK")
            for rel in sorted(actual):
                out=dest/rel
                out.parent.mkdir(parents=True,exist_ok=True)
                out.write_bytes(z.read(prefix+rel))
        print("Verified",a.kind,len(manifest),"SDK files; platform",platform)
if __name__=="__main__": main()
