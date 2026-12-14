#!/usr/bin/env python3
"""Stage only explicit, successful, digest-pinned Arrow repair artifacts.

Both target repairs must pass before replacing the dependency archive in a
fresh staging tree. The historical core archives and headers stay unchanged.
No release promotion occurs here.
"""
import hashlib
import importlib.util
import json
import os
import pathlib
import re
import subprocess
import tempfile
import zipfile

P=pathlib.Path
HERE=P(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("repair",HERE/"repair-arrow26-bundled.py")
repair=importlib.util.module_from_spec(spec)
spec.loader.exec_module(repair)
audit=repair.audit
ORIGINAL="34d0c5013e4fd747bbb1c92b8a6d100292ce1012561e4ddc82103095f1f2a506"
LIB="libarrow_bundled_dependencies.a"
TARGETS=(("iphoneos",2,"IOS","DEVICE"),("iphonesimulator",7,"IOSSIMULATOR","SIMULATOR"))

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def sha(data): return hashlib.sha256(data).hexdigest()
def file_sha(p):
    with p.open("rb") as f: return hashlib.file_digest(f,"sha256").hexdigest()
def gh(*args): return subprocess.check_output(["gh",*args])
def fetch_candidate(repo,sdk,tag,folder):
    aid=os.environ.get("ARROW_"+tag+"_ARTIFACT","")
    digest=os.environ.get("ARROW_"+tag+"_SHA256","").lower()
    require(re.fullmatch(r"[1-9][0-9]*",aid) and re.fullmatch(r"[0-9a-f]{64}",digest),
            "Supply successful "+sdk+" repair artifact ID and SHA-256")
    meta=json.loads(gh("api",f"repos/{repo}/actions/artifacts/{aid}"))
    require(str(meta["id"])==aid and not meta["expired"] and meta["name"]=="arrow26-repair-"+sdk,"Wrong repair artifact")
    rid=meta["workflow_run"]["id"]
    run=json.loads(gh("api",f"repos/{repo}/actions/runs/{rid}"))
    require(run["status"]=="completed" and run["conclusion"]=="success" and
            run["path"].split("@")[0]==".github/workflows/arrow26-dependency-repair.yml" and
            run["head_branch"]=="main","Repair workflow not a successful main-branch run")
    f=folder/(sdk+".zip")
    with f.open("wb") as out:
        subprocess.run(["gh","api",f"repos/{repo}/actions/artifacts/{aid}/zip"],stdout=out,check=True)
    require(file_sha(f)==digest,"Repair artifact digest mismatch")
    return f,{"artifact_id":aid,"sha256":digest,"run_id":rid,"head_sha":run["head_sha"]}

# Permanent release inputs are pinned independently of temporary artifact retention.
PRESERVED={
    "iphoneos": ("16800202714","45b04249e1287c9531858de0debe340a30a00f89fb70db95d6c316552c3ba326",49371537551,"ebf4e8b119f4e9326d1ff9a3fb0f0991fc8e16e2"),
    "iphonesimulator": ("16809450484","156bbb747664c1a0e35bf8685f5132cdc1325b28966269943dca5848c2180c1e",49384589171,"f18fdad97d9408688deba69a8dfa0c796fc8fd48"),
}

def fetch_preserved(repo,sdk,tag,folder):
    aid,digest,rid,head=PRESERVED[sdk]
    require(os.environ.get("ARROW_"+tag+"_ARTIFACT",aid)==aid and
            os.environ.get("ARROW_"+tag+"_SHA256",digest).lower()==digest,
            "Input differs from approved permanent release")
    release=f"science-arrow26-repair-{sdk}-{rid}-r1"
    asset=f"arrow26-repair-{sdk}-success-{aid}.zip"
    dest=folder/sdk
    dest.mkdir()
    for name in (asset,"SHA256SUMS","provenance.json"):
        subprocess.run(["gh","release","download",release,"--repo",repo,"--pattern",name,"--dir",str(dest)],check=True)
    f=dest/asset
    require(file_sha(f)==digest,"Permanent repair ZIP digest mismatch")
    require((dest/"SHA256SUMS").read_text()==f"{digest}  {asset}\n","Permanent checksum receipt mismatch")
    receipt=json.loads((dest/"provenance.json").read_text())
    for key,value in {"artifact_id":aid,"sha256":digest,"run_id":rid,"head_sha":head,"sdk":sdk,"original_release_sha256":ORIGINAL}.items():
        require(receipt.get(key)==value,"Permanent provenance mismatch: "+key)
    return f,receipt|{"release":release}

def validate(original,path,sdk,platform,platform_name):
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"Invalid repair ZIP")
        prefix="arrow-repair-candidate/"+sdk+"/"
        repaired=z.read(prefix+LIB)
        report=json.loads(z.read(prefix+"repair.json"))
        result=json.loads(z.read(prefix+"target-audit.json"))
        require(report["sdk"]==sdk and report["original_sha256"]==sha(original) and
                report["output_sha256"]==sha(repaired) and result["errors"]==0,"Repair evidence disagrees")
        require(z.read(prefix+"validation.txt").decode().strip()=="Strict force-loaded Arrow link succeeded. Runtime and Python binding tests pending.","Missing strict link success receipt")
        require("dynamically looked up" not in z.read(prefix+"strict-link-undefined.txt").decode().lower(),
                "Unexpected dynamic lookup in strict-link receipt")
        platform_text=z.read(prefix+"strict-link-platform.txt").decode()
        require(re.search(r"(?m)^\s*platform\s+"+platform_name+r"\s*$",platform_text) and
                re.search(r"(?m)^\s*minos\s+16\.0(?:\.0)?\s*$",platform_text),"Wrong strict link platform/minimum")
    old=list(audit.members(original)); new=list(audit.members(repaired))
    require(len(old)==len(new) and [n for n,_ in old]==[n for n,_ in new],"Archive member order or inventory changed")
    _,bad=repair.inventory(original,platform)
    for (name,before),(_,after) in zip(old,new):
        _,minimum,_=audit.object_target(before)
        if minimum<=0x100000:
            require(before==after,"Compatible member changed: "+name)
        else:
            require(repair.definitions(before)==repair.definitions(after),"Replacement external definitions changed: "+name)
    fresh=audit.audit(sdk+"/"+LIB,repaired,platform)
    require(not fresh["errors"] and len(bad)==57,"Fresh target audit failed")
    return repaired,{"output_sha256":sha(repaired),"objects":fresh["objects"],"replaced_objects":len(bad)}

def main():
    repo=os.environ["GITHUB_REPOSITORY"]
    with tempfile.TemporaryDirectory() as tmp:
        folder=P(tmp)
        asset=folder/"arrow26-native-16709307668.zip"
        subprocess.run(["gh","release","download","science-arrow26-49190344902-r1","--repo",repo,"--pattern",asset.name,"--dir",str(folder)],check=True)
        require(file_sha(asset)==ORIGINAL,"Original Arrow digest mismatch")
        results={}
        with zipfile.ZipFile(asset) as z:
            for sdk,platform,pname,tag in TARGETS:
                p,receipt=fetch_preserved(repo,sdk,tag,folder)
                old=z.read("dist-science/arrow26/"+sdk+"/lib/"+LIB)
                data,details=validate(old,p,sdk,platform,pname)
                results[sdk]=(data,receipt|details)
        # Existing staging routine independently checks original manifest and scope.
        subprocess.run(["python3",str(HERE/"stage-advanced-artifact.py"),"arrow26",str(asset),"--stage"],check=True)
        root=P("dist-science/arrow26")
        for sdk,platform,_,_ in TARGETS:
            data,_=results[sdk]
            for base in (root/sdk,P(".build/science")/sdk/"arrow26"):
                (base/"lib"/LIB).write_bytes(data)
                subprocess.run(["python3",str(HERE/"verify-ios-static-archives.py"),str(base/"lib"),"--sdk",sdk,
                                "--report","science-report/"+sdk+"-repaired-archive-gate.json"],check=True)
        manifest=root/"SHA256SUMS"
        manifest.write_text("".join(file_sha(f)+"  ./"+f.relative_to(root).as_posix()+"\n" for f in sorted(root.rglob("*")) if f.is_file() and f!=manifest))
        P("science-report/arrow-repaired-inputs.json").write_text(json.dumps({
            "scope":"Repaired dependency archive only; PyArrow linkage and execution pending",
            "original_release_sha256":ORIGINAL,"targets":{sdk:receipt for sdk,(_,receipt) in results.items()}},indent=2)+"\n")
    print("Both repaired Arrow target archives verified and staged; no release promotion")

if __name__=="__main__":main()
