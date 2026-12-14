#!/usr/bin/env python3
"""Validate exact advanced build artifacts, optionally stage the native Arrow SDK."""
import argparse
import hashlib
import json
import pathlib
import shutil
import zipfile

INPUTS = {
    "scipy": ("ce1ebea84f6181035721ac422c676a363bcca7b375ef86afd33a4e2355856083", "openblas"),
    "arrow26": ("34d0c5013e4fd747bbb1c92b8a6d100292ce1012561e4ddc82103095f1f2a506", "arrow26"),
    "pyarrow": ("c5eb09bd9271e9452f83a09a2789241ad1806c076ffcb085eaf316177211a988", "arrow26"),
}
TARGETS = ("iphoneos", "iphonesimulator")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind", choices=INPUTS)
    p.add_argument("archive", type=pathlib.Path)
    p.add_argument("--stage", action="store_true")
    a=p.parse_args()
    expected, native=INPUTS[a.kind]
    if a.stage and a.kind!="arrow26":
        raise RuntimeError("Only Arrow SDK staging is supported")
    with a.archive.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest()!=expected:
            raise RuntimeError("Artifact SHA-256 mismatch")
    prefix="dist-science/"+native+"/"
    with zipfile.ZipFile(a.archive) as z:
        names=z.namelist()
        if len(names)!=len(set(names)) or z.testzip() is not None:
            raise RuntimeError("Invalid artifact archive")
        manifest={}
        for line in z.read(prefix+"SHA256SUMS").decode().splitlines():
            h,name=line.split(maxsplit=1)
            rel=name.removeprefix("./")
            path=pathlib.PurePosixPath(rel)
            if path.is_absolute() or ".." in path.parts or rel in manifest:
                raise RuntimeError("Invalid manifest path: "+rel)
            manifest[rel]=h
        actual={n[len(prefix):] for n in names if n.startswith(prefix) and not n.endswith("/")}
        if actual!=set(manifest)|{"SHA256SUMS"}:
            raise RuntimeError("Manifest coverage mismatch")
        for rel,h in manifest.items():
            if hashlib.sha256(z.read(prefix+rel)).hexdigest()!=h:
                raise RuntimeError("Native member checksum mismatch: "+rel)
        print("Verified", len(manifest), "native SDK manifest entries")
        report=json.loads(z.read("wheel-candidate/binary-audit.json"))
        wheels={n for n in names if n.startswith("wheel-candidate/") and n.endswith(".whl")}
        if a.kind in ("scipy","pyarrow"):
            wheel_prefix = "scipy-1.18.1-cp315-cp315-ios_16_0_arm64_" if a.kind=="scipy" else "pyarrow-26.0.1-cp315-cp315-ios_13_0_arm64_"
            expected_wheels={"wheel-candidate/"+wheel_prefix+sdk+".whl" for sdk in TARGETS}
            if wheels!=expected_wheels or len(report)!=2:
                raise RuntimeError("Missing expected SciPy wheels or reports")
            for sdk in TARGETS:
                item=next(x for x in report if x["targets"]==["arm64_"+sdk])
                name="wheel-candidate/"+item["file"]
                if name not in wheels or hashlib.sha256(z.read(name)).hexdigest()!=item["sha256"] or not item["binaries"]:
                    raise RuntimeError("Invalid SciPy binary report")
                if a.kind=="pyarrow":
                    platform = "2" if sdk=="iphoneos" else "7"
                    if len(item["binaries"])!=14 or any(b["platforms"]!=[platform] or b["minos"]!=["16.0"] for b in item["binaries"]):
                        raise RuntimeError("Unexpected PyArrow binary platform or deployment target")
                print(sdk, len(item["binaries"]), "audited native binaries; wheel digest verified")
        else:
            if wheels or report:
                raise RuntimeError("Unexpected wheel in native-only Arrow artifact")
            for sdk,platform in zip(TARGETS,("IOS","IOSSIMULATOR")):
                for rel in ("include/arrow/api.h","lib/cmake/Arrow/ArrowConfig.cmake", "lib/libarrow.a","lib/libarrow_compute.a","lib/libarrow_dataset.a","lib/libarrow_acero.a","lib/libparquet.a","lib/libarrow_bundled_dependencies.a"):
                    if sdk+"/"+rel not in manifest:
                        raise RuntimeError("Missing Arrow member: "+sdk+"/"+rel)
                fixture=z.read("science-report/"+sdk+"-arrow26.txt").decode()
                if "platform "+platform not in fixture or "minos 16.0" not in fixture:
                    raise RuntimeError("Incorrect target fixture report")
            if a.stage:
                root=pathlib.Path("dist-science/arrow26")
                if root.exists() or any(pathlib.Path(".build/science",sdk,"arrow26").exists() for sdk in TARGETS):
                    raise RuntimeError("Refusing to overwrite staged SDK")
                for rel in sorted(actual):
                    out=root/rel
                    out.parent.mkdir(parents=True,exist_ok=True)
                    out.write_bytes(z.read(prefix+rel))
                for sdk in TARGETS:
                    shutil.copytree(root/sdk,pathlib.Path(".build/science",sdk,"arrow26"))
                    report_path=pathlib.Path("science-report",sdk+"-arrow26.txt")
                    report_path.parent.mkdir(parents=True,exist_ok=True)
                    report_path.write_bytes(z.read(str(report_path)))
                print("Staged verified Arrow SDK for both targets without rebuilding")

if __name__=="__main__":
    main()
