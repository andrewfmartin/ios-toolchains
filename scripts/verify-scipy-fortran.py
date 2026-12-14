#!/usr/bin/env python3
"""Verify the successful original-Fortran LAPACK SciPy artifact, not restricted SciPy."""
import hashlib, io, json, pathlib, sys, zipfile
EXPECTED="aa0672f2b7f9d3fa40f21ee918bf46364a1296e429c7d0bbc23804b580eeef53"
WHEELS={
    "iphoneos":("6f9a8ef772126d538d0b5f91f40e5ca3c6e33196827c079bfb641f9a4c195779","2"),
    "iphonesimulator":("56d12ff3121600a73e8d43a032c799419e4592672f1ba8a627af0eae96468ae1","7"),
}
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def main():
    if len(sys.argv)!=3 or sys.argv[1]!="scipy-fortran": raise SystemExit("Usage: verify-scipy-fortran.py scipy-fortran ARCHIVE")
    p=pathlib.Path(sys.argv[2])
    with p.open("rb") as f: require(hashlib.file_digest(f,"sha256").hexdigest()==EXPECTED,"Wrong artifact")
    with zipfile.ZipFile(p) as z:
        names=z.namelist()
        require(len(names)==len(set(names)) and z.testzip() is None,"Invalid artifact")
        lock=json.loads(z.read("wheel-candidate/lock.json"))
        require(lock["scipy_mode"]=="native Fortran enabled; verified OpenBLAS LP64 original Fortran LAPACK" and not lock["source_build_failures"],"Wrong build mode or failures")
        require(lock["target_python"]=="3.15.3" and lock["target_minimum_ios"]=="16.0","Wrong target")
        reports=json.loads(z.read("wheel-candidate/binary-audit.json"))
        require(len(reports)==2,"Missing binary reports")
        for sdk,(digest,platform) in WHEELS.items():
            name="scipy-1.18.1-cp315-cp315-ios_16_0_arm64_"+sdk+".whl"
            data=z.read("wheel-candidate/"+name)
            require(hashlib.sha256(data).hexdigest()==digest,"Wrong wheel digest")
            report=next(x for x in reports if x["file"]==name)
            require(report["sha256"]==digest and report["targets"]==["arm64_"+sdk],"Wrong report")
            with zipfile.ZipFile(io.BytesIO(data)) as wheel:
                members=wheel.namelist()
                require(len(members)==len(set(members)) and wheel.testzip() is None,"Invalid wheel")
                for member in members:
                    path=pathlib.PurePosixPath(member)
                    require(not path.is_absolute() and ".." not in path.parts,"Unsafe wheel member")
                binaries=report["binaries"]
                require(len(binaries)==103 and {b["path"] for b in binaries}=={n for n in members if n.endswith(".so")},"Unexpected native binary inventory")
                require(all(b["platforms"]==[platform] and b["minos"]==["16.0"] for b in binaries),"Wrong binary target")
                for b in binaries:
                    lines=[line.strip().split(" (compatibility version",1)[0] for line in b["dependencies"].splitlines() if line.startswith(("\t"," "))]
                    # otool -L lists the dylib install ID before dependencies.
                    legacy_ids={
                        "scipy/sparse/_sparsetools.cpython-315-darwin.so":"scipy/sparse/sparsetools/_sparsetools.cpython-315-darwin.so",
                        "scipy/sparse/linalg/_propack.cpython-315-darwin.so":"scipy/sparse/linalg/_propack/_propack.cpython-315-darwin.so",
                    }
                    require(lines and lines[0] in (b["path"],legacy_ids.get(b["path"])),"Wrong extension install identity: "+b["path"])
                    for dep in lines[1:]:
                        require(dep in ("/usr/lib/libSystem.B.dylib","/usr/lib/libc++.1.dylib","@rpath/Python.framework/Python"),"Unexpected dependency: "+dep)
                require(any("/_fblas." in n for n in members) and any("/_flapack." in n for n in members),"Missing LAPACK bindings")
            print(sdk, len(data),"bytes;",len(binaries),"native modules verified")
if __name__=="__main__": main()
