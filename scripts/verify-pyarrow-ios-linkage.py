#!/usr/bin/env python3
"""Reject incompatible PyArrow native images and required dynamic lookup."""
import argparse, json, pathlib, subprocess, sys, tempfile, zipfile
from pyarrow_link_gate import MODULES
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent/"native-audit"))
from macho_inventory import inspect as inspect_image
from arrow_closure import imports
P=pathlib.Path
def require(ok,msg):
    if not ok: raise RuntimeError(msg)
def run(*a):
    return subprocess.check_output([str(x) for x in a],text=True,stderr=subprocess.STDOUT)
def inspect(wheel):
    platform=2 if wheel.name.endswith("arm64_iphoneos.whl") else 7 if wheel.name.endswith("arm64_iphonesimulator.whl") else None
    require(platform is not None,"Wrong wheel target")
    with zipfile.ZipFile(wheel) as z,tempfile.TemporaryDirectory() as tmp:
        require(len(z.namelist())==len(set(z.namelist())),"Duplicate ZIP entries")
        require(z.testzip() is None,"CRC failure")
        names=[n for n in z.namelist() if n.endswith((".so",".dylib"))]
        ext=[n for n in names if n.endswith(".so")]
        runtime=[n for n in names if n.endswith(".dylib")]
        sdk="iphoneos" if platform==2 else "iphonesimulator"
        require(set(ext)=={f"pyarrow/{module}.cpython-315-{sdk}.so" for module in MODULES},
                "Unexpected extension names or target ABI")
        require(runtime==["pyarrow/libarrow_python.dylib"],"Missing or duplicate Arrow provider")
        reports=[]
        for i,n in enumerate(names):
            b=z.read(n)
            image=inspect_image(b)
            require(image and image["kind"]==6 and image["flags"]&0x80,"Expected ARM64 two-level MH_DYLIB: "+n)
            target, = image["build_versions"]
            require(target["platform"]==platform and target["minimum"]==0x100000,"Wrong build target: "+n)
            require(all(r.rstrip("/")=="@loader_path" for r in image["rpaths"]),"Unexpected rpath: "+n)
            ids=image["install_names"]
            require(ids==["@rpath/"+P(n).name],"Incorrect install name: "+n)
            deps=[d["name"] for d in image["dependencies"]]
            f=P(tmp)/str(i);f.write_bytes(b)
            imports(b,deps)
            if sys.platform=="darwin":
                undefined=run("xcrun","nm","-m","-u",f)
                require("dynamically looked up" not in undefined.lower(),"Dynamic lookup in "+n)
                exports=set(run("xcrun","nm","-gUj",f).splitlines())
            elif sys.platform.startswith("linux"):
                exports=set(run("llvm-nm","--extern-only","--defined-only","--just-symbol-name",f).splitlines())
            else:
                raise RuntimeError("No supported symbol reader")
            require(deps.count("@rpath/Python.framework/Python")==1,"Missing Python provider: "+n)
            if n in ext:
                require("_PyInit_"+P(n).name.split(".")[0] in exports,"Missing initializer: "+n)
                require(deps.count("@rpath/libarrow_python.dylib")==1,"Missing Arrow runtime provider: "+n)
            reports.append({"path":n,"id":ids[0],"dependencies":deps,"export_count":len(exports),"bytes":len(b)})
        runtime_ids={x["id"] for x in reports if x["path"] in runtime}
        require(len(runtime_ids)==1,"Ambiguous runtime identity")
        for item in reports:
            for d in item["dependencies"]:
                require(d.startswith(("/usr/lib/","/System/Library/Frameworks/")) or d=="@rpath/Python.framework/Python" or d in runtime_ids,"Unexpected dependency: "+d)
        return {"wheel":wheel.name,"extensions":len(ext),"runtime_payloads":1,"runtime_aliases":0,"native_images":reports,"scope":"Binary checks, not runtime or final signing"}
def main():
    p=argparse.ArgumentParser();p.add_argument("wheels",type=P,nargs="+");p.add_argument("--report",type=P,required=True);a=p.parse_args()
    require(len(a.wheels)==2 and {w.name.rsplit("arm64_",1)[-1] for w in a.wheels}=={"iphoneos.whl","iphonesimulator.whl"},"Expected exactly one wheel per target")
    report=[inspect(w) for w in a.wheels]
    a.report.write_text(json.dumps(report,indent=2)+"\n")
    print("Passed targeted PyArrow linkage gate:",len(report),"wheel(s)")
if __name__=="__main__":main()
