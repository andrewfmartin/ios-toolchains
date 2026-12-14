#!/usr/bin/env python3
"""Fetch exact validated public SDK releases and NumPy candidates, never host libraries."""
import hashlib,json,os,pathlib,posixpath,shutil,subprocess,sys,urllib.request,zipfile
root=pathlib.Path(".build/deps").resolve(); root.mkdir(parents=True,exist_ok=True)
repo="https://github.com/andrewfmartin/ios-toolchains/releases/download/"
locked={
"proj":("science-proj-49161169659-1","0e733e540fd392a93cf8c3e97008a9d618cd059d4b3e1f94a79f5a17e817b0ed"),
"netcdf":("science-netcdf-49161169659-1","93c7143a3bc3b9e3c630b56b2b328748e65b44e8704bc29dd1a27198f8819972"),
"libxslt":("science-libxslt-49158979246-1","48d1d1177f8ddbd5ec3e39f1f13e7aaec8d4137c11aac7d455f15bb9adb04229"),
"libxml2":("science-libxml2-49158979246-1","d0c34bb7d57e46f3f6e0f2df73774af23d6f563fc49d4c94a6ec50f2ed436fda"),
"hdf5":("science-hdf5-49161169659-1","1bb8c837ffaef753b3ea07c693f3575e013273f19234862084289b6b6d32fa47"),
"geos":("science-geos-49161169659-1","56e3a215ac8723b8250a2d1c14295d35d9fb2e0b9239116a822674f2c5de8540"),
"gdal":("science-gdal-49161169659-1","da5a8bd4448c640701b991f62bb051760416e832c2c00dc04f7b99f584e664c6")}
needs={"scipy":[],"nanoarrow":[],"pyarrow":[],"pandas":[],"shapely":["geos"],"pyproj":["proj"],"lxml":["libxml2","libxslt"],"h5py":["hdf5"],"netCDF4":["hdf5","netcdf"],"GDAL":["geos","proj","gdal"],"pyogrio":["geos","proj","gdal"],"cftime":[]}
pkg=sys.argv[1]
def fetch(url,sha,dest):
    subprocess.run(["curl","-fL","--retry","3",url,"-o",str(dest)],check=True)
    if hashlib.file_digest(dest.open("rb"),"sha256").hexdigest()!=sha: raise RuntimeError("Digest mismatch: "+url)
def extract(archive,dest):
    # The published SDK contains legitimate relative library symlinks.
    # Extract regular entries first; never write through an archive symlink.
    dest=pathlib.Path(dest).resolve(); dest.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        links=[]; regular=[]; seen=set()
        for i in z.infolist():
            p=pathlib.PurePosixPath(i.filename)
            if p.is_absolute() or ".." in p.parts or "\\" in i.filename or not p.parts: raise RuntimeError("Unsafe archive entry")
            if str(p) in seen: raise RuntimeError("Duplicate archive entry")
            seen.add(str(p))
            if (i.external_attr>>16)&0o170000==0o120000:
                target=z.read(i).decode("utf-8")
                normalized=posixpath.normpath(str(p.parent/target))
                if pathlib.PurePosixPath(target).is_absolute() or "\\" in target or normalized==".." or normalized.startswith("../"): raise RuntimeError("Unsafe link target")
                links.append((p,target))
            else: regular.append(i)
        for i in regular:
            q=dest/pathlib.PurePosixPath(i.filename)
            if not q.resolve().is_relative_to(dest): raise RuntimeError("Escaping regular entry")
            z.extract(i,dest)
        for p,target in links:
            q=dest/p
            if not q.parent.resolve().is_relative_to(dest) or q.exists() or q.is_symlink(): raise RuntimeError("Unsafe link placement")
            q.parent.mkdir(parents=True,exist_ok=True); q.symlink_to(target)
        for p,target in links:
            if not (dest/p).resolve(strict=True).is_relative_to(dest): raise RuntimeError("Escaping link")
for name in needs[pkg]:
    tag,sha=locked[name]; archive=root/(name+".zip")
    fetch(repo+tag+"/"+name+"-ios-arm64.zip",sha,archive)
    extract(archive,root)
    d=root/name
    for sdk in ["iphoneos","iphonesimulator"]:
        if not (d/sdk/"include").is_dir() or not (d/sdk/"lib").is_dir(): raise RuntimeError("Missing SDK slice")
    subprocess.run(["shasum","-a","256","-c","SHA256SUMS"],cwd=d,check=True)
# Exact complete NumPy artifact, separate per-target wheelhouse and include files.
archive=root/"numpy.zip"
fetch(repo+"science-numpy-49161169659-r1/numpy.zip","67fdf1879660e35630e84c9961b2c7f105667ca5140b1e048ede85f0f31e448a",archive)
extract(archive,root/"numpy-artifact")
for sdk,sha in [("iphoneos","76a59768f13bbf0a9e1f10d3df45ec51420156b3c489664acacee6acf713237a"),("iphonesimulator","d9e6ba615efd822550e1ba28b22bf18220630725cc25633a29d772725685416e")]:
    w=list((root/"numpy-artifact").rglob("*arm64_"+sdk+".whl"))
    if len(w)!=1 or hashlib.file_digest(w[0].open("rb"),"sha256").hexdigest()!=sha: raise RuntimeError("Missing or invalid NumPy wheel")
    d=root/"numpy"/sdk; d.mkdir(parents=True)
    shutil.copy2(w[0],d/w[0].name)
    extract(w[0],d/"headers")
    if not (d/"headers/numpy/_core/include/numpy/arrayobject.h").is_file(): raise RuntimeError("Missing NumPy headers")
    (d/"constraints.txt").write_text("numpy==2.5.5\n")
print("Exact SDK and NumPy artifacts staged:",pkg)
