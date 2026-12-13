#!/usr/bin/env python3
"""Audit CPython 3.15 iOS wheels; package tested pure-Python SymPy only."""
import hashlib, json, pathlib, subprocess, sys, urllib.request, zipfile, re
from packaging.tags import Tag, parse_tag, ios_platforms
from packaging.specifiers import SpecifierSet
W,D,R=map(pathlib.Path,sys.argv[1:])
W.mkdir(parents=True,exist_ok=True); D.mkdir(parents=True,exist_ok=True); R.mkdir(parents=True,exist_ok=True)
def query(pkg,version=None):
    url=f"https://pypi.org/pypi/{pkg}"+(f"/{version}" if version else "")+"/json"
    with urllib.request.urlopen(url,timeout=30) as f: return json.load(f)
def matching(urls,target):
    platforms=set(ios_platforms((16,0),target))
    out=[]
    for u in urls:
        if not u["filename"].endswith(".whl") or u.get("yanked"): continue
        if u.get("requires_python") and not SpecifierSet(u["requires_python"]).contains("3.15.3",prereleases=True): continue
        tags=parse_tag("-".join(u["filename"][:-4].rsplit("-",3)[-3:]))
        if any((t.platform=="any" and t.abi=="none" and t.interpreter in ("py3","py315","cp315")) or
               (t.platform in platforms and ((t.interpreter=="cp315" and t.abi in ("cp315","abi3","none")) or
                (t.abi=="abi3" and re.fullmatch(r"cp3[0-9]+",t.interpreter) and int(t.interpreter[3:])<=15))) for t in tags):
            out.append({"filename":u["filename"],"sha256":u["digests"]["sha256"],"url":u["url"]})
    return out
packages=["numpy","pandas","scipy","shapely","pyproj","geopandas","pyogrio","GDAL","pyarrow","h5py","netCDF4","lxml","Pillow","matplotlib","sympy","mpmath","contourpy","kiwisolver","cftime","python-dateutil","packaging","cycler","fonttools","six","tzdata"]
report={}
for name in packages:
    try:
        data=query(name)
        report[name]={"latest":data["info"]["version"],"requires_python":data["info"].get("requires_python"),"requires_dist":data["info"].get("requires_dist"),"device":matching(data["urls"],"arm64_iphoneos"),"simulator":matching(data["urls"],"arm64_iphonesimulator")}
    except Exception as e: report[name]={"error":str(e)}
(R/"python-3.15-ios-wheel-audit.json").write_text(json.dumps(report,indent=2))
# Record exact PyPI wheel digest, then download, verify, and test on host CPython 3.15.
assert sys.version_info[:2]==(3,15),sys.version
dest=D/"sympy"; dest.mkdir(); site=dest/"site-packages"; site.mkdir()
lock=[]
for name,version in [("mpmath","1.3.0"),("sympy","1.14.0")]:
    data=query(name,version)
    matches=[u for u in data["urls"] if u["filename"].endswith("py3-none-any.whl") and not u.get("yanked")]
    if name=="mpmath" and not matches: matches=[u for u in data["urls"] if u["filename"].endswith("py2.py3-none-any.whl") and not u.get("yanked")]
    assert len(matches)==1,matches
    u=matches[0]
    with urllib.request.urlopen(u["url"],timeout=60) as f: b=f.read()
    sha=hashlib.sha256(b).hexdigest(); assert sha==u["digests"]["sha256"]
    wheel=W/u["filename"]; wheel.write_bytes(b)
    with zipfile.ZipFile(wheel) as z:
        for item in z.infolist():
            p=pathlib.PurePosixPath(item.filename)
            assert not p.is_absolute() and ".." not in p.parts and "\\" not in item.filename and p.suffix not in (".so",".dylib",".a",".pyd"),p
        z.extractall(site)
    lock.append({"name":name,"version":version,"filename":u["filename"],"sha256":sha,"url":u["url"]})
(dest/"wheel-lock.json").write_text(json.dumps(lock,indent=2))
subprocess.run([sys.executable,"-I","-c",f"import sys; sys.path.insert(0,{str(site)!r}); import sympy as s; x=s.symbols('x'); assert s.integrate(x**2,x)==x**3/3; assert s.factor(x*x-1)==(x-1)*(x+1); print(s.__version__)"],check=True)
(dest/"VALIDATION.txt").write_text("SymPy 1.14.0 and mpmath 1.3.0 pure Python wheels, exact downloaded hashes verified against PyPI metadata and recorded; symbolic host CPython 3.15 tests passed. Not yet imported on iOS. Other packages are audited only; native frameworks and transitive dependency resolution are not produced by this audit.\n")
