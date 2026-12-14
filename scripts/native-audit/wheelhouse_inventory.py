#!/usr/bin/env python3
"""Read-only wheelhouse inventory and RECORD / exact path audit."""
import argparse,base64,csv,hashlib,io,json,pathlib,zipfile,collections,email,re
from packaging.utils import parse_wheel_filename,canonicalize_name
from packaging.version import Version
from packaging.tags import parse_tag
from macho_inventory import inspect

def digest(data): return hashlib.sha256(data).hexdigest()
def audit(root):
    closure=json.loads((root/"closure.json").read_text())
    errors=[];reports={}
    for sdk in ("iphoneos","iphonesimulator"):
        target="arm64_"+sdk; catalog=closure["targets"][target]
        files={}; native=[]; imports=set(); seen=set()
        def error(where,msg): errors.append({"target":target,"source":where,"error":msg})
        with zipfile.ZipFile(root/("scientific-python-"+sdk+".zip")) as outer:
            if len(outer.namelist())!=len(set(outer.namelist())): error(target,"duplicate outer ZIP entries")
            for member in outer.namelist():
                if not member.endswith(".whl"): continue
                name=pathlib.PurePosixPath(member).name
                try:
                    dist,version,_,tags=parse_wheel_filename(name)
                    data=outer.read(member)
                    if dist in seen: raise ValueError("duplicate distribution")
                    seen.add(dist)
                    expected=catalog[dist]
                    if expected["file"]!=name or expected["sha256"]!=digest(data): raise ValueError("closure identity/hash mismatch")
                    with zipfile.ZipFile(io.BytesIO(data)) as z:
                        names=[x.filename for x in z.infolist() if not x.is_dir()]
                        if len(z.namelist())!=len(set(z.namelist())): raise ValueError("duplicate ZIP entries")
                        if any(p.startswith("/") or "\\" in p or ".." in pathlib.PurePosixPath(p).parts for p in names): raise ValueError("unsafe path")
                        meta=[p for p in names if p.endswith(".dist-info/METADATA")]
                        if len(meta)!=1: raise ValueError("missing unique METADATA")
                        prefix=meta[0].rsplit("/",1)[0]
                        m=email.message_from_bytes(z.read(meta[0]))
                        if canonicalize_name(m["Name"])!=dist or Version(m["Version"])!=version: raise ValueError("metadata identity mismatch")
                        wm=email.message_from_bytes(z.read(prefix+"/WHEEL"))
                        declared=set().union(*(parse_tag(t) for t in wm.get_all("Tag",[])))
                        if declared!=tags: error(name,"WHEEL tags differ from filename")
                        record=prefix+"/RECORD"; rows={}
                        for row in csv.reader(io.StringIO(z.read(record).decode("utf-8"))):
                            if len(row)!=3 or row[0] in rows: raise ValueError("malformed or duplicate RECORD row")
                            rows[row[0]]=row[1:]
                        for p in sorted(set(rows)-set(names)): error(name,"RECORD references missing file: "+p)
                        for p in names:
                            if p in (record,record+".jws",record+".p7s"): continue
                            b=z.read(p)
                            if p not in rows: error(name,"unrecorded file: "+p)
                            else:
                                h,size=rows[p]; algo,sep,value=h.partition("=")
                                if algo not in ("sha256","sha384","sha512") or not sep or base64.urlsafe_b64encode(hashlib.new(algo,b).digest()).decode().rstrip("=")!=value or size!=str(len(b)): error(name,"RECORD hash/size mismatch: "+p)
                            parts=p.split("/")
                            if parts[0].endswith(".dist-info"): continue
                            if parts[0].endswith(".data"):
                                if len(parts)<3 or parts[1] not in ("purelib","platlib"): continue
                                parts=parts[2:]
                            installed="/".join(parts)
                            if installed in files: error(name,"installed path collision: "+installed+" with "+files[installed])
                            files[installed]=name
                            if installed.endswith(".py") or installed.endswith(".so"): imports.add(installed)
                            try: info=inspect(b)
                            except ValueError as e:
                                if installed.endswith((".so",".dylib")) or ".framework/" in installed: error(name,installed+": "+str(e))
                                continue
                            if info:
                                if len(info["build_versions"])!=1 or info["build_versions"][0]["platform"]!=(2 if sdk=="iphoneos" else 7): error(name,"wrong Mach-O platform: "+installed)
                                native.append({"wheel":name,"path":installed,**info})
                except (ValueError,KeyError,OSError,zipfile.BadZipFile) as e: error(name,str(e))
        if seen!=set(catalog): error(target,"distribution inventory mismatch: "+str(sorted(set(catalog)^seen)))
        folded=collections.defaultdict(list)
        for p in files: folded[p.casefold()].append(p)
        for paths in folded.values():
            if len(paths)>1: error(target,"case-fold collision: "+str(paths))
        candidates=[]
        for image in native:
            for dep in image["dependencies"]:
                ref=dep["name"]
                if ref.startswith(("/usr/lib/","/System/Library/")): continue
                basename=ref.rsplit("/",1)[-1]
                exact=[x["path"] for x in native if x["path"].rsplit("/",1)[-1]==basename]
                near=[x["path"] for x in native if x["path"].rsplit("/",1)[-1].casefold()==basename.casefold()]
                candidates.append({"consumer":image["path"],"reference":ref,"exact_basename_candidates":exact,"casefold_candidates":near,"status":"requires final app layout resolution"})
        reports[target]={"distributions":sorted(seen),"installed_files":files,"import_file_candidates":sorted(imports),"native":native,"native_reference_candidates":candidates}
    return {"scope":"wheel inventory and RECORD; native basename candidates are not dyld resolution; external providers and dynamic imports not validated","targets":reports,"errors":errors}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("root",type=pathlib.Path);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
    report=audit(a.root);a.output.write_text(json.dumps(report,indent=2)+"\n");print("Inventory errors:",len(report["errors"]));raise SystemExit(bool(report["errors"]))
