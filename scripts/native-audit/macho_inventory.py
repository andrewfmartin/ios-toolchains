#!/usr/bin/env python3
"""Offline inventory of thin little-endian ARM64 Mach-O images; fail closed on unsupported Mach-O formats."""
import argparse
import json
import pathlib
import struct
import sys

def inspect(data):
    if len(data)<4: return None
    magic=data[:4]
    if magic in (b'\xca\xfe\xba\xbe',b'\xbe\xba\xfe\xca',b'\xca\xfe\xba\xbf',b'\xbf\xba\xfe\xca',b'\xfe\xed\xfa\xce',b'\xce\xfa\xed\xfe',b'\xfe\xed\xfa\xcf'):
        raise ValueError("unsupported Mach-O format; inspect slices separately")
    if magic!=b'\xcf\xfa\xed\xfe': return None
    if len(data)<32: raise ValueError("truncated header")
    _,cpu,sub,kind,ncmd,size,flags,_=struct.unpack_from("<8I",data)
    if cpu!=0x100000c: raise ValueError("not ARM64")
    end=32+size
    if end>len(data): raise ValueError("truncated load commands")
    result={"kind":kind,"cpu_subtype":sub,"flags":flags,"build_versions":[],"dependencies":[],"rpaths":[],"install_names":[],"signed":False}
    pos=32
    for _ in range(ncmd):
        if pos+8>end: raise ValueError("truncated command")
        cmd,n=struct.unpack_from("<II",data,pos)
        if n<8 or n%8 or pos+n>end: raise ValueError("invalid command size")
        def string(minimum):
            if n<minimum: raise ValueError("short string command")
            off=struct.unpack_from("<I",data,pos+8)[0]
            if not minimum<=off<n: raise ValueError("invalid string offset")
            raw=data[pos+off:pos+n]
            if b'\0' not in raw: raise ValueError("unterminated string")
            return raw.split(b'\0',1)[0].decode("utf-8")
        if cmd==0x32:
            if n<24: raise ValueError("short build version")
            platform,minimum,sdk,tools=struct.unpack_from("<4I",data,pos+8)
            if 24+8*tools>n: raise ValueError("truncated build tools")
            result["build_versions"].append({"platform":platform,"minimum":minimum,"sdk":sdk})
        elif cmd in (0xc,0x80000018,0x8000001f,0x20,0x80000023):
            result["dependencies"].append({"command":hex(cmd),"name":string(24)})
        elif cmd==0xd: result["install_names"].append(string(24))
        elif cmd==0x8000001c: result["rpaths"].append(string(12))
        elif cmd==0x1d:
            if n<16: raise ValueError("short signature command")
            off,length=struct.unpack_from("<II",data,pos+8)
            if not length or off+length>len(data): raise ValueError("invalid signature range")
            result["signed"]=True
        pos+=n
    if pos!=end: raise ValueError("load command size mismatch")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=pathlib.Path)
    p.add_argument("--platform",type=int,required=True,choices=(1,2,7))
    p.add_argument("--output",type=pathlib.Path,required=True)
    a=p.parse_args()
    images=[];errors=[];archives=[]
    if not a.root.is_dir(): p.error("root must be a directory")
    for path in sorted(a.root.rglob("*")):
        if path.is_symlink() or not path.is_file(): continue
        name=str(path.relative_to(a.root))
        try:
            with path.open("rb") as f: magic=f.read(8)
            if magic==b"!<arch>\n": archives.append(name);continue
            if magic[:4] not in (b'\xcf\xfa\xed\xfe',b'\xca\xfe\xba\xbe',b'\xbe\xba\xfe\xca',b'\xca\xfe\xba\xbf',b'\xbf\xba\xfe\xca',b'\xfe\xed\xfa\xce',b'\xce\xfa\xed\xfe',b'\xfe\xed\xfa\xcf'): continue
            info=inspect(path.read_bytes())
            images.append({"path":name,**info})
            if len(info["build_versions"])!=1 or info["build_versions"][0]["platform"]!=a.platform: errors.append(name+": missing or wrong platform")
            for dep in info["dependencies"]:
                if not dep["name"].startswith(("/usr/lib/","/System/Library/","@rpath/","@loader_path/","@executable_path/")): errors.append(name+": unexpected dependency "+dep["name"])
        except (ValueError,OSError,struct.error) as e: errors.append(name+": "+str(e))
    if not images: errors.append("no supported Mach-O images")
    a.output.write_text(json.dumps({"scope":"inventory only; no dependency resolution, symbol or signature validation","images":images,"uninspected_archives":archives,"errors":errors},indent=2)+"\n")
    return bool(errors)
if __name__=="__main__": sys.exit(main())
