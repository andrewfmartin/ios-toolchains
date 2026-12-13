#!/usr/bin/env python3
"""Audit and assemble exact prior iOS wheels plus compatible pure Python dependencies."""
import hashlib,json,pathlib,sys,urllib.request,zipfile,email,io,shutil
from packaging.utils import canonicalize_name,parse_wheel_filename
from packaging.tags import ios_platforms
from packaging.version import Version
from packaging.specifiers import SpecifierSet
from packaging.requirements import Requirement
from packaging.markers import default_environment
root=pathlib.Path("closure"); root.mkdir()
cache=root/"archives";cache.mkdir()
out=root/"wheelhouse";out.mkdir()
base="https://github.com/andrewfmartin/ios-toolchains/releases/download/"
r1="science-wheel-candidates-49158979246-r1"
r3="science-wheel-candidates-49168789309-r1"
r4="science-wheel-candidates-49171994939-r1"
r5="science-wheel-candidates-49177756111-r1"
r8="science-wheel-candidates-49180766779-r1"
locked=[
("numpy","science-numpy-49161169659-r1","67fdf1879660e35630e84c9961b2c7f105667ca5140b1e048ede85f0f31e448a"),
("geopandas",r1,"6602fe581d3373fe31812c7df20400716595bd8d2a6018e0023f4ab7d7d2f035"),
("Pillow",r1,"a320f8959fc8affe23cd6993e02206ae2c98b9a4f32d72f3f6fbdb592d27cff3"),
("matplotlib",r1,"f0db8329352a0254cef8f843cde38647d5f25e2f4ab92dac0f24a454919ac45f"),
("contourpy",r1,"b423d0466ced53a89ffe79dfc998fa7a1e5abc7bcb6db8ef4fa68d7db64304f8"),
("kiwisolver",r1,"f7de25fd24cdc945371d6af256a86383a1b9bbc0a1578a7bb725619f88031241"),
("lxml",r3,"7a12c69e2ea499c23e9b9f1e85b3aac17e420439b86f7b0baec6cdea67953011"),
("cftime",r3,"296b00f763e45b72cf90ad43f026183d26ff36a33cae52c4d109cfc16c694006"),
("GDAL",r4,"789ed0b9f499fc4855338b5d76641e6182c4c8bddabca4a25aa1b3697cb9dc16"),
("pyogrio",r4,"b920deea916fe11d258ef301eee25d6b9270ec4d5ade7355642fbf3f5fcfebf0"),
("pyproj",r4,"7ed88438c6c2946739d05c2457a1098b23cb09a11214fcd47c1673cac8f9d2cd"),
("h5py",r4,"a78296ee4d1aee821eae4426fd23633dee4bf462d5f071ec53f1de62a869b822"),
("netCDF4",r5,"58fc9e55ef26295719b07c99a4e4874558227745dbdb03542366afc9fd4ef8f5"),
("pandas",r8,"53c8ed0a19c3aea08b1c8f75ed2b98b1d0e28e0c05bc677185ad60cb54baf876"),
("shapely",r8,"6b5d540e13dcf1364895ce0fa2631538fbc64556bb434754a837de12e70ac23c")]
targets=("arm64_iphoneos","arm64_iphonesimulator")
def fetch(url,path,digest):
    with urllib.request.urlopen(url,timeout=120) as f,path.open("wb") as g: shutil.copyfileobj(f,g)
    if hashlib.file_digest(path.open("rb"),"sha256").hexdigest()!=digest: raise RuntimeError("Digest mismatch "+url)
def api(name,version=None):
    with urllib.request.urlopen("https://pypi.org/pypi/"+name+("/"+str(version) if version else "")+"/json",timeout=60) as f: return json.load(f)
def compatible(path,target):
    tags=parse_wheel_filename(path.name)[3]
    return any((t.platform=="any" and t.abi=="none" and t.interpreter in ("py3","py315","cp315")) or (t.platform in set(ios_platforms((16,0),target)) and (t.interpreter=="cp315" and t.abi in ("cp315","abi3","none") or t.abi=="abi3" and t.interpreter.startswith("cp3") and t.interpreter[3:].isdigit() and int(t.interpreter[3:])<=15)) for t in tags)
def inspect(path):
    name,version,_,tags=parse_wheel_filename(path.name)
    with zipfile.ZipFile(path) as z:
        for item in z.infolist():
            q=pathlib.PurePosixPath(item.filename)
            if q.is_absolute() or ".." in q.parts or "\\" in item.filename: raise RuntimeError("Unsafe wheel path")
            if all(t.platform=="any" for t in tags) and (q.suffix in (".so",".a",".dylib",".pyd",".dll") or ".framework/" in str(q)): raise RuntimeError("Native payload in pure wheel")
        m=[i for i in z.namelist() if i.endswith(".dist-info/METADATA")]
        if len(m)!=1: raise RuntimeError("Missing unique metadata: "+path.name)
        meta=email.message_from_bytes(z.read(m[0]))
    if canonicalize_name(meta["Name"])!=name or Version(meta["Version"])!=version: raise RuntimeError("Wheel metadata mismatch")
    return {"name":name,"version":str(version),"requires":meta.get_all("Requires-Dist",[]),"requires_python":meta.get("Requires-Python",""),"sha256":hashlib.file_digest(path.open("rb"),"sha256").hexdigest(),"file":path.name}
catalog={t:{} for t in targets}
def register(path,source):
    m=inspect(path);m["source"]=source
    if m["requires_python"] and not SpecifierSet(m["requires_python"]).contains("3.15.3"): raise RuntimeError("Incompatible Python: "+path.name)
    for t in targets:
        if not compatible(path,t): continue
        prior=catalog[t].get(m["name"])
        if prior and prior["sha256"]!=m["sha256"]: raise RuntimeError("Conflicting wheel: "+m["name"])
        catalog[t][m["name"]]=m
for name,tag,sha in locked:
    url=base+tag+"/"+name+".zip";archive=cache/(name+".zip");fetch(url,archive,sha)
    with zipfile.ZipFile(archive) as z:
        wheels=[i for i in z.namelist() if i.endswith(".whl")]
        if not wheels: raise RuntimeError("No wheels: "+name)
        for i in wheels:
            path=out/pathlib.PurePosixPath(i).name
            data=z.read(i)
            if path.exists() and path.read_bytes()!=data: raise RuntimeError("Duplicate wheel differs")
            path.write_bytes(data)
            register(path,{"release":tag,"archive_sha256":sha})
    for t in targets:
        if canonicalize_name(name) not in catalog[t]: raise RuntimeError("Missing target "+name+" "+t)
# The roots include all preserved native packages and additional practical pure-Python tools.
extra_roots=["xarray","openpyxl","sympy","networkx","requests"]
roots=[canonicalize_name(n) for n,_,_ in locked]+extra_roots
def pure_wheel(name,requirements):
    index=api(name); candidates=[]
    for version,files in index["releases"].items():
        try: v=Version(version)
        except Exception: continue
        if v.is_prerelease or not all(s.contains(v) for s in requirements):continue
        for f in files:
            if f["yanked"] or not f["filename"].endswith(".whl"):continue
            tags=parse_wheel_filename(f["filename"])[3]
            if not all(t.platform=="any" and t.abi=="none" for t in tags):continue
            if not all(compatible(pathlib.Path(f["filename"]),t) for t in targets):continue
            if f.get("requires_python") and not SpecifierSet(f["requires_python"]).contains("3.15.3"):continue
            candidates.append((v,f["filename"],f))
    if not candidates:return None
    v,_,f=max(candidates,key=lambda c:(c[0],c[1]))
    path=out/f["filename"];fetch(f["url"],path,f["digests"]["sha256"])
    register(path,{"pypi":f["url"],"sha256":f["digests"]["sha256"]})
    return path
env=default_environment();env.update(os_name="posix",sys_platform="ios",platform_system="iOS",platform_machine="arm64",python_version="3.15",python_full_version="3.15.3",implementation_name="cpython",implementation_version="3.15.3",extra="")
constraints={n:[] for n in roots};pending=list(roots);expanded=set();missing={}
while pending:
    name=pending.pop(0)
    reqs=constraints[name]
    items=[catalog[t].get(name) for t in targets]
    if not all(items):
        if any(items):missing[name]="Only one target wheel available";continue
        if not pure_wheel(name,reqs):missing[name]="No compatible universal wheel; native build or version review required";continue
        items=[catalog[t].get(name) for t in targets]
    if not all(all(s.contains(Version(i["version"])) for s in reqs) for i in items):
        missing[name]="Locked version conflicts with "+", ".join(map(str,reqs));continue
    if name in expanded:continue
    expanded.add(name)
    for raw in sorted(set(r for item in items for r in item["requires"])):
        req=Requirement(raw)
        if req.marker and not req.marker.evaluate(env):continue
        if req.url or req.extras:
            missing[name+" -> "+str(req)]="Direct URL or dependency extras require explicit review";continue
        n=canonicalize_name(req.name);constraints.setdefault(n,[]).append(req.specifier);pending.append(n)
# Recheck every constraint after discovering the full graph.
for name,reqs in constraints.items():
    for t in targets:
        item=catalog[t].get(name)
        if not item or not all(s.contains(Version(item["version"])) for s in reqs):missing.setdefault(name,"Missing or incompatible dependency for "+t)
report={"python":"3.15.3","minimum_ios":"16.0","roots":roots,"targets":catalog,"missing":missing,"validation":"Metadata closure and archived binary candidates only; no app packaging or runtime execution","optional_pending":["pyarrow","scipy","rasterio","fiona","scikit-learn"]}
(root/"closure.json").write_text(json.dumps(report,indent=2))
print(json.dumps({"roots":roots,"counts":{t:len(catalog[t]) for t in targets},"missing":missing},indent=2))
if missing:sys.exit("Dependency closure incomplete; preserve report and candidate wheels for review")
for t in targets:
    d=root/t;d.mkdir()
    for name,item in sorted(catalog[t].items()):
        shutil.copy2(out/item["file"],d/item["file"])
    (d/"requirements.lock").write_text("\n".join(name+"=="+item["version"]+" --hash=sha256:"+item["sha256"] for name,item in sorted(catalog[t].items()))+"\n")
print("Both target metadata closures complete; actual execution not verified.")
