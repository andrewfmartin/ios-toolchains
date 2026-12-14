#!/usr/bin/env python3
"""Replace only known incompatible members in the preserved Arrow 26 dependency archive.

No header editing: replacement objects must have been compiled for the target.
Match object names and externally defined symbols, preserve all good objects
byte-for-byte, including duplicate basenames, and verify the reconstructed archive.
"""
import argparse
import collections
import hashlib
import importlib.util
import json
import pathlib
import struct
import subprocess
import tempfile

spec=importlib.util.spec_from_file_location("audit",pathlib.Path(__file__).with_name("verify-ios-static-archives.py"))
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

def require(ok,msg):
    if not ok: raise RuntimeError(msg)

def sha(data): return hashlib.sha256(data).hexdigest()

def definitions(data):
    audit.object_target(data)
    _,_,_,_,ncmd,_,_,_=struct.unpack_from("<8I",data)
    p=32
    table=None
    for _ in range(ncmd):
        cmd,size=struct.unpack_from("<II",data,p)
        if cmd==2:
            require(size==24 and table is None,"Invalid LC_SYMTAB")
            table=struct.unpack_from("<4I",data,p+8)
        p+=size
    require(table is not None,"Missing object symbol table")
    symoff,count,stroff,strsize=table
    require(symoff+count*16<=len(data) and stroff+strsize<=len(data),"Truncated symbol table")
    strings=data[stroff:stroff+strsize];symbols=set()
    for i in range(count):
        idx,kind,sect,desc,value=struct.unpack_from("<IBBHQ",data,symoff+i*16)
        # N_STAB, N_EXT and N_TYPE; include common symbols (nonzero value).
        if kind&0xe0 or not kind&1 or (kind&0x0e)==0 and not value: continue
        require(idx<len(strings),"Invalid symbol name index")
        end=strings.find(b"\0",idx)
        require(end>=idx,"Unterminated symbol name")
        name=strings[idx:end].decode("utf-8")
        symbols.add((name,kind&0x1f,desc&0x80))
    return symbols

def inventory(data,platform):
    good=[];bad=[]
    for name,body in audit.members(data):
        target,minimum,_=audit.object_target(body)
        require(target==platform,"Unexpected platform in "+name)
        (bad if minimum>0x100000 else good).append((name,body))
    require(len(good)==98 and len(bad)==57,"Unexpected preserved dependency inventory")
    require(len({n for n,_ in bad})==57,"Ambiguous bad member names")
    return good,bad

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original",type=pathlib.Path)
    p.add_argument("--sdk",required=True,choices=["iphoneos","iphonesimulator"])
    p.add_argument("--report",required=True,type=pathlib.Path)
    p.add_argument("--output",type=pathlib.Path)
    p.add_argument("replacements",type=pathlib.Path,nargs="*")
    args=p.parse_args()
    platform=2 if args.sdk=="iphoneos" else 7
    original=args.original.read_bytes()
    good,bad=inventory(original,platform)
    report={"sdk":args.sdk,"original_sha256":sha(original),"preserved_objects":len(good),"replacement_objects":len(bad),"bad_members":[n for n,_ in bad]}
    if args.output is None:
        require(not args.replacements,"No replacement archives in plan mode")
        report["status"]="plan only; no repair"
    else:
        require(len(args.replacements)==4,"Supply exactly four dependency archives")
        require(not args.output.exists(),"Refusing to overwrite output")
        replacements={}
        for archive in args.replacements:
            for name,body in audit.members(archive.read_bytes()):
                target,minimum,_=audit.object_target(body)
                require(target==platform and minimum<=0x100000,"Wrong replacement target: "+name)
                require(name not in replacements,"Duplicate replacement member: "+name)
                replacements[name]=body
        require(set(replacements)=={n for n,_ in bad},"Replacement member set differs")
        for name,body in bad:
            require(definitions(body)==definitions(replacements[name]),"External symbol inventory changed: "+name)
        ordered=[]
        for name,body in audit.members(original):
            _,minimum,_=audit.object_target(body)
            ordered.append((name,replacements[name] if minimum>0x100000 else body))
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp);paths=[]
            for i,(name,body) in enumerate(ordered):
                require(pathlib.Path(name).name==name and name not in (".",".."),"Unsafe member name")
                folder=root/str(i);folder.mkdir();f=folder/name;f.write_bytes(body);paths.append(str(f))
            candidate=root/"candidate.a"
            # q appends rather than replacing duplicate names (xxhash.c.o).
            subprocess.run(["xcrun","--sdk",args.sdk,"ar","-q",str(candidate),*paths],check=True)
            subprocess.run(["xcrun","--sdk",args.sdk,"ranlib",str(candidate)],check=True)
            result=candidate.read_bytes()
            actual=collections.Counter((n,sha(b)) for n,b in audit.members(result))
            expected=collections.Counter((n,sha(b)) for n,b in ordered)
            require(actual==expected,"Reconstructed archive membership changed")
            require(not audit.audit(str(candidate),result,platform)["errors"],"Reconstructed archive failed target audit")
            args.output.write_bytes(result)
            report["output_sha256"]=sha(result)
        report["status"]="member and external symbol inventory passed; strict final links still required"
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.write_text(json.dumps(report,indent=2)+"\n")
    print(args.sdk,report["status"],len(good),"preserved;",len(bad),"affected")

if __name__=="__main__": main()
