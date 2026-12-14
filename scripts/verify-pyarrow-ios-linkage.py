#!/usr/bin/env python3
"""Reject incompatible PyArrow native images and required dynamic lookup."""
import argparse, hashlib, json, pathlib, struct, subprocess, tempfile, zipfile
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
        require(len(ext)==11 and len(runtime) in (1,2,3),"Unexpected native inventory")
        require(len({hashlib.sha256(z.read(n)).hexdigest() for n in runtime})==1,"Multiple Arrow runtime payloads")
        reports=[]
        for i,n in enumerate(names):
            b=z.read(n)
            require(b[:4]==b"\xcf\xfa\xed\xfe","Not thin Mach-O: "+n)
            _,cpu,_,kind,count,cmdsize,flags,_=struct.unpack_from("<8I",b)
            require(cpu==0x100000c and kind==6 and flags&0x80,"Expected ARM64 two-level MH_DYLIB: "+n)
            pos=32;targets=[];deps=[];ids=[]
            for _ in range(count):
                cmd,size=struct.unpack_from("<II",b,pos)
                require(size>=8 and pos+size<=32+cmdsize,"Malformed load command")
                if cmd==0x32: targets.append(struct.unpack_from("<II",b,pos+8))
                if cmd in (0xc,0xd,0x80000018,0x8000001f,0x80000023,0x20):
                    off=struct.unpack_from("<I",b,pos+8)[0]
                    path=b[pos+off:pos+size].split(b"\0",1)[0].decode()
                    (ids if cmd==0xd else deps).append(path)
                pos+=size
            require(len(targets)==1 and targets[0][0]==platform and targets[0][1]<=0x100000,"Wrong build target: "+n)
            f=P(tmp)/str(i);f.write_bytes(b)
            undefined=run("xcrun","nm","-m","-u",f)
            bad=[line for line in undefined.splitlines() if "dynamically looked up" in line.lower() and "weak external" not in line.lower()]
            require(not bad,"Required dynamic lookup in "+n+": "+str(bad[:8]))
            require(len(ids)==1,"Missing dylib ID: "+n)
            exports=set(run("xcrun","nm","-gUj",f).splitlines())
            require("@rpath/Python.framework/Python" in deps,"Missing Python provider: "+n)
            if n in ext:
                require("_PyInit_"+P(n).name.split(".")[0] in exports,"Missing initializer: "+n)
                require(any("libarrow_python" in p for p in deps),"Missing Arrow runtime provider: "+n)
            reports.append({"path":n,"id":ids[0],"dependencies":deps,"export_count":len(exports),"bytes":len(b)})
        runtime_ids={x["id"] for x in reports if x["path"] in runtime}
        require(len(runtime_ids)==1,"Ambiguous runtime identity")
        for item in reports:
            for d in item["dependencies"]:
                require(d.startswith(("/usr/lib/","/System/Library/Frameworks/")) or d=="@rpath/Python.framework/Python" or d in runtime_ids,"Unexpected dependency: "+d)
        return {"wheel":wheel.name,"extensions":len(ext),"runtime_payloads":1,"runtime_aliases":len(runtime),"native_images":reports,"scope":"Binary checks, not runtime or final signing"}
def main():
    p=argparse.ArgumentParser();p.add_argument("wheels",type=P,nargs="+");p.add_argument("--report",type=P,required=True);a=p.parse_args()
    require(len(a.wheels)==2 and {w.name.rsplit("arm64_",1)[-1] for w in a.wheels}=={"iphoneos.whl","iphonesimulator.whl"},"Expected exactly one wheel per target")
    report=[inspect(w) for w in a.wheels]
    a.report.write_text(json.dumps(report,indent=2)+"\n")
    print("Passed targeted PyArrow linkage gate:",len(report),"wheel(s)")
if __name__=="__main__":main()
