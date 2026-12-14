#!/usr/bin/env python3
"""Recover the exact iPhone repair candidate from run 49367999545.
Only the strict link step failed (deprecated -undefined error flag).
Validate all archive objects again against the original staged SDK.
"""
import hashlib
import importlib.util
import json
import pathlib
import sys
import zipfile
P=pathlib.Path
spec=importlib.util.spec_from_file_location("repair",P(__file__).with_name("repair-arrow26-bundled.py"))
repair=importlib.util.module_from_spec(spec);spec.loader.exec_module(repair)
audit=repair.audit
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def sha(data): return hashlib.sha256(data).hexdigest()
def main():
    path=P(sys.argv[1])
    require(sha(path.read_bytes())=="9cb107a9ce6c92d890d41febab6f9df699c7121814f5154f8dce297e027cb423","Wrong recovered artifact")
    name="libarrow_bundled_dependencies.a"
    original=P(".build/science/iphoneos/arrow26/lib",name).read_bytes()
    with zipfile.ZipFile(path) as z:
        require(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"Invalid ZIP")
        prefix="arrow-repair-candidate/iphoneos/"
        data=z.read(prefix+name);report=json.loads(z.read(prefix+"repair.json"))
    require(report["sdk"]=="iphoneos" and report["original_sha256"]==sha(original) and report["output_sha256"]==sha(data),"Archive provenance mismatch")
    require(sha(data)=="f143e8300cc9790ccb61136199a27caec449dd804304e016a1ee873712401806","Unexpected repaired bytes")
    before=list(audit.members(original));after=list(audit.members(data))
    good,bad=repair.inventory(original,2)
    require(len(before)==len(after) and [n for n,_ in before]==[n for n,_ in after],"Object inventory mismatch")
    for (n,a),(_,b) in zip(before,after):
        if audit.object_target(a)[1]<=0x100000:
            require(a==b,"Compatible member changed: "+n)
        else:
            require(repair.definitions(a)==repair.definitions(b),"External definitions changed: "+n)
    target=audit.audit(name,data,2)
    require(not target["errors"] and target["objects"]==155,"Deployment check failed")
    out=P("arrow-repair-candidate/iphoneos");out.mkdir(parents=True,exist_ok=False)
    (out/name).write_bytes(data)
    (out/"repair.json").write_text(json.dumps(report,indent=2)+"\n")
    (out/"target-audit.json").write_text(json.dumps({"scope":"Revalidated recovered archive","objects":155,"errors":0,"archives":[target]},indent=2)+"\n")
    print("Recovered 57 corrected and 98 unchanged iPhone objects; final link pending")
if __name__=="__main__":main()
