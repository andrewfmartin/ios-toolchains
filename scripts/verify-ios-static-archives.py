#!/usr/bin/env python3
"""Fail closed on wrong Mach-O object targets in an iOS SDK, without Xcode."""
import argparse
import json
import pathlib
import struct
import sys
import zipfile
import collections

def members(data):
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("Not a regular archive")
    p=8
    names=None
    while p<len(data):
        if p+60>len(data) or data[p+58:p+60]!=b"\x60\n":
            raise ValueError("Malformed archive header")
        raw=data[p:p+16].decode("ascii").strip()
        size=int(data[p+48:p+58].decode("ascii").strip())
        if size<0 or p+60+size>len(data):
            raise ValueError("Malformed archive size")
        body=data[p+60:p+60+size]
        p+=60+size+(size%2)
        if raw.startswith("#1/"):
            length=int(raw[3:])
            if not 0<=length<=len(body): raise ValueError("Bad extended member name")
            name=body[:length].rstrip(b"\0").decode("utf-8")
            body=body[length:]
        elif raw=="//":
            names=body;continue
        elif raw in ("/","/SYM64/"):
            continue
        elif raw.startswith("/") and raw[1:].isdigit():
            if names is None: raise ValueError("Missing name table")
            name=names[int(raw[1:]):].split(b"/\n",1)[0].decode("utf-8")
        else: name=raw.rstrip("/")
        if name.startswith("__.SYMDEF"): continue
        yield name,body
    if p!=len(data): raise ValueError("Invalid archive padding")

def object_target(data):
    if len(data)<32 or data[:4]!=b"\xcf\xfa\xed\xfe": raise ValueError("Not thin 64-bit little-endian Mach-O")
    _,cpu,sub,kind,ncmd,cmdbytes,_,_=struct.unpack_from("<8I",data)
    if cpu!=0x100000c or kind!=1: raise ValueError("Not ARM64 MH_OBJECT")
    if 32+cmdbytes>len(data): raise ValueError("Truncated commands")
    p=32; targets=[]
    for _ in range(ncmd):
        if p+8>32+cmdbytes: raise ValueError("Truncated command")
        cmd,size=struct.unpack_from("<II",data,p)
        if size<8 or p+size>32+cmdbytes: raise ValueError("Invalid command length")
        if cmd==0x32:
            if size<24: raise ValueError("Invalid LC_BUILD_VERSION")
            platform,minimum,sdk=struct.unpack_from("<III",data,p+8)
            targets.append((platform,minimum,sdk))
        p+=size
    if p!=32+cmdbytes or len(targets)!=1: raise ValueError("Missing or ambiguous build target")
    return targets[0]

def audit(name,data,platform):
    counts=collections.Counter();bad=[];n=0
    for member,body in members(data):
        n+=1
        try:
            target,minimum,sdk=object_target(body)
            counts[(target,minimum,sdk)]+=1
            if target!=platform or minimum>0x100000:
                raise ValueError("Wrong platform or deployment: %s/%s.%s.%s"%(target,minimum>>16,(minimum>>8)&255,minimum&255))
        except (ValueError,struct.error) as exc:
            bad.append({"member":member,"reason":str(exc)})
    if not n: bad.append({"reason":"No objects"})
    return {"archive":name,"objects":n,"groups":[{"platform":k[0],"minimum":hex(k[1]),"sdk":hex(k[2]),"count":v} for k,v in sorted(counts.items())],"errors":bad}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("input",type=pathlib.Path)
    p.add_argument("--prefix",default="dist-science/arrow26/")
    p.add_argument("--sdk",choices=["iphoneos","iphonesimulator"])
    p.add_argument("--report",type=pathlib.Path,required=True)
    a=p.parse_args()
    reports=[]
    targets={"iphoneos":2,"iphonesimulator":7}
    if a.input.is_dir():
        if not a.sdk: p.error("--sdk required for directory input")
        archives=sorted(a.input.rglob("*.a"))
        if not archives: raise RuntimeError("No static archives")
        for f in archives: reports.append(audit(str(f),f.read_bytes(),targets[a.sdk]))
    else:
        with zipfile.ZipFile(a.input) as z:
            if len(z.namelist())!=len(set(z.namelist())): raise RuntimeError("Duplicate archive paths")
            for sdk,platform in targets.items():
                if a.sdk and a.sdk!=sdk:continue
                names=[n for n in z.namelist() if n.startswith(a.prefix+sdk+"/lib/") and n.endswith(".a")]
                if not names: raise RuntimeError("Missing archives: "+sdk)
                for n in sorted(names): reports.append(audit(n,z.read(n),platform))
    result={"scope":"Static archive object platform and deployment, not API availability or final linkage","archives":reports,"objects":sum(x["objects"] for x in reports),"errors":sum(len(x["errors"]) for x in reports)}
    a.report.parent.mkdir(parents=True,exist_ok=True)
    a.report.write_text(json.dumps(result,indent=2)+"\n")
    print("Objects:",result["objects"],"deployment/format errors:",result["errors"])
    for x in reports:
        if x["errors"]: print(x["archive"],len(x["errors"]),"errors")
    return 1 if result["errors"] else 0
if __name__=="__main__": sys.exit(main())
