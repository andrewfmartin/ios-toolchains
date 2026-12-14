#!/usr/bin/env python3
"""Extend the exact existing iOS closure with verified advanced wheels; no rebuild."""
import email, hashlib, io, json, pathlib, shutil, urllib.request, zipfile
from packaging.markers import default_environment
from packaging.requirements import Requirement
from packaging.specifiers import SpecifierSet
from packaging.tags import ios_platforms
from packaging.utils import canonicalize_name, parse_wheel_filename
from packaging.version import Version

BASE="https://github.com/andrewfmartin/ios-toolchains/releases/download/"
OLD="science-python-wheelhouse-49182271412-1"
TARGETS=("arm64_iphoneos","arm64_iphonesimulator")
INPUTS={
 "closure.json":(OLD,"073688386c1d43b73a6dad4b16990a4040c6e6913aaec4ad1a34dfaec8385b05"),
 "scientific-python-iphoneos.zip":(OLD,"d0c1f1f8643639161d33e1566581584dc40d32a518ade4e67d82abdca0fa45fd"),
 "scientific-python-iphonesimulator.zip":(OLD,"2b1b4cb914f12398203e6be467cd841d194db9663590dca26fabff7bd70d632c"),
 "scipy-fortran-success-16774773717.zip":("science-scipy-fortran-49318620921-r1","aa0672f2b7f9d3fa40f21ee918bf46364a1296e429c7d0bbc23804b580eeef53"),
 "pyarrow-success-16708749600.zip":("science-pyarrow-49194392494-r1","c5eb09bd9271e9452f83a09a2789241ad1806c076ffcb085eaf316177211a988"),
 "nanoarrow.zip":("science-nanoarrow-49183275019-r1","0356c8b80869eb05bf12e22114e7e11e8e16a1cf16e2d93fa2dbac0a38758362"),
}
ROOT=pathlib.Path("unified-closure")
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(b): return hashlib.sha256(b).hexdigest()
def fetch(name):
    tag,digest=INPUTS[name]
    p=ROOT/"inputs"/name
    with urllib.request.urlopen(BASE+tag+"/"+name,timeout=180) as f,p.open("wb") as g: shutil.copyfileobj(f,g)
    with p.open("rb") as f: require(hashlib.file_digest(f,"sha256").hexdigest()==digest,"Wrong input: "+name)
    return p
def archive(path):
    z=zipfile.ZipFile(path)
    require(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"Corrupt archive")
    return z
def inspect(name,data,target,source):
    n,v,_,tags=parse_wheel_filename(name)
    platforms=set(ios_platforms((16,0),target))
    require(any((t.platform=="any" and t.abi=="none" and t.interpreter in ("py3","py315","cp315")) or
        (t.platform in platforms and (t.interpreter=="cp315" and t.abi in ("cp315","abi3","none") or
         t.abi=="abi3" and t.interpreter.startswith("cp3") and t.interpreter[3:].isdigit() and int(t.interpreter[3:])<=15)) for t in tags),"Wrong target: "+name)
    with archive(io.BytesIO(data)) as z:
        members=z.namelist()
        for m in members:
            p=pathlib.PurePosixPath(m)
            require(not p.is_absolute() and ".." not in p.parts and "\\" not in m,"Unsafe path")
            if all(t.platform=="any" for t in tags):
                require(p.suffix not in (".so",".dylib",".a",".pyd",".dll") and ".framework/" not in m,"Native payload in pure wheel")
        meta=[m for m in members if m.endswith(".dist-info/METADATA")]
        require(len(meta)==1,"Missing unique metadata")
        m=email.message_from_bytes(z.read(meta[0]))
    require(canonicalize_name(m["Name"])==n and Version(m["Version"])==v,"Metadata identity mismatch")
    require(not m.get("Requires-Python") or SpecifierSet(m["Requires-Python"]).contains("3.15.3"),"Wrong Python version")
    return {"name":n,"version":str(v),"file":name,"sha256":sha(data),"requires":m.get_all("Requires-Dist",[]),"requires_python":m.get("Requires-Python",""),"source":source}
def main():
    ROOT.mkdir();(ROOT/"inputs").mkdir()
    paths={n:fetch(n) for n in INPUTS}
    old=json.loads(paths["closure.json"].read_text())
    require(old["python"]=="3.15.3" and old["minimum_ios"]=="16.0" and not old["missing"],"Invalid base closure")
    catalog={}
    for target in TARGETS:
        sdk=target.removeprefix("arm64_");out=ROOT/target;out.mkdir()
        c={};catalog[target]=c
        with archive(paths["scientific-python-"+sdk+".zip"]) as z:
            for member in z.namelist():
                if not member.endswith(".whl"): continue
                name=pathlib.PurePosixPath(member).name;data=z.read(member)
                item=inspect(name,data,target,{"base_release":OLD})
                prev=old["targets"][target][item["name"]]
                require(prev["sha256"]==item["sha256"] and prev["file"]==name,"Base wheel changed: "+name)
                require(item["name"] not in c,"Duplicate distribution")
                c[item["name"]]=item;(out/name).write_bytes(data)
        require(set(c)==set(old["targets"][target]),"Incomplete base wheelhouse")
        for package,asset in (("scipy","scipy-fortran-success-16774773717.zip"),("pyarrow","pyarrow-success-16708749600.zip"),("nanoarrow","nanoarrow.zip")):
            with archive(paths[asset]) as z:
                candidates=[m for m in z.namelist() if m.endswith(".whl") and m.endswith(target+".whl") and canonicalize_name(parse_wheel_filename(pathlib.PurePosixPath(m).name)[0])==package]
                require(len(candidates)==1,"Missing unique advanced wheel: "+package+" "+target)
                name=pathlib.PurePosixPath(candidates[0]).name;data=z.read(candidates[0])
                item=inspect(name,data,target,{"release":INPUTS[asset][0],"archive_sha256":INPUTS[asset][1]})
                require(package not in c,"Conflicting advanced distribution")
                report=json.loads(z.read("wheel-candidate/binary-audit.json"))
                matches=[x for x in report if x["file"]==name and x["targets"]==[target]]
                require(len(matches)==1 and matches[0]["sha256"]==item["sha256"] and matches[0]["binaries"],"Missing native audit")
                platform="2" if sdk=="iphoneos" else "7"
                for b in matches[0]["binaries"]:
                    require(all(str(x).lower() in (platform,"ios" if sdk=="iphoneos" else "iossimulator","ios_simulator" if sdk=="iphonesimulator" else "ios") for x in b["platforms"]) and b["minos"] and all(Version(x)<=Version("16.0") for x in b["minos"]),"Wrong binary platform or deployment")
                item["native_binary_count"]=len(matches[0]["binaries"])
                item["effective_minimum_ios"]="16.0"
                if package=="pyarrow": item["packaging_note"]="Original upstream wheel tag says iOS 13; actual audited Mach-O minimum iOS 16. Enforce 16.0. Requires vendored Arrow dylib packaging."
                c[package]=item;(out/name).write_bytes(data)
        (out/"requirements.lock").write_text("".join(n+"=="+v["version"]+" --hash=sha256:"+v["sha256"]+"\n" for n,v in sorted(c.items())))
    env=default_environment();env.update(os_name="posix",sys_platform="ios",platform_system="iOS",platform_machine="arm64",python_version="3.15",python_full_version="3.15.3",implementation_name="cpython",implementation_version="3.15.3",extra="")
    missing={}
    for target,c in catalog.items():
        for n,v in c.items():
            for raw in v["requires"]:
                req=Requirement(raw)
                if req.marker and not req.marker.evaluate(env):continue
                dep=canonicalize_name(req.name)
                if req.url or req.extras or dep not in c or not req.specifier.contains(Version(c[dep]["version"])):
                    missing[target+":"+n+":"+str(req)]="Dependency needs review"
    require(set(catalog[TARGETS[0]])==set(catalog[TARGETS[1]]),"Target package sets differ")
    for name in catalog[TARGETS[0]]:
        require(catalog[TARGETS[0]][name]["version"]==catalog[TARGETS[1]][name]["version"],"Target versions differ")
    report={"python":"3.15.3","minimum_ios":"16.0","targets":catalog,"missing":missing,"validation":"Pinned wheelhouse and mandatory metadata closure only. No app integration or runtime execution.","optional_pending":["rasterio","fiona","scikit-learn"]}
    (ROOT/"closure.json").write_text(json.dumps(report,indent=2))
    require(not missing,"Dependency closure incomplete: "+str(missing))
    print("Unified wheelhouse:",{t:len(c) for t,c in catalog.items()})
if __name__=="__main__": main()
