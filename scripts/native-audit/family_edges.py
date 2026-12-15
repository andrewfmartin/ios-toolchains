"""Read every two-level binding in a retained wheelhouse; never infer safety from absence."""
import collections, io, json, re, sys, zipfile
from pathlib import Path
from arrow_closure import imports, PYTHON, ARROW
from state_ownership import CLASSIFY, definitions
from macho_inventory import inspect

NUMERIC = re.compile(r"^(?:cblas_|[sdcz](?:gem[mv]|gesv|gesdd|gels|trsm|getr[fs]|potrf|axpy|dot|syrk|scal|nrm2|copy)_|LAPACKE_)")
ACCELERATE = "/System/Library/Frameworks/Accelerate.framework/Accelerate"

def family(name):
    match = CLASSIFY.match(name)
    return match.lastgroup if match else ("OpenBLAS" if NUMERIC.match(name) else None)

def scan(archive, sdk):
    rows={}
    issues=set()
    ownership=collections.defaultdict(set)
    imports_by_family=collections.defaultdict(collections.Counter)
    providers={}
    with zipfile.ZipFile(archive) as outer:
        for wheel in sorted(x for x in outer.namelist() if x.endswith(".whl")):
            with zipfile.ZipFile(io.BytesIO(outer.read(wheel))) as inner:
                for path in inner.namelist():
                    if not path.endswith((".so",".dylib")): continue
                    data=inner.read(path)
                    info=inspect(data)
                    identity,=info["install_names"]
                    version,=info["build_versions"]
                    if identity in providers or path in rows or version["platform"]!=(2 if sdk=="iphoneos" else 7):
                        raise ValueError(path)
                    providers[identity]=path
                    deps=[x["name"] for x in info["dependencies"]]
                    counts=collections.Counter()
                    for group,symbol,storage,*_ in definitions(data):
                        if storage in ("writable","threadLocal","code"):
                            ownership[group].add(path)
                            counts[group+"."+storage]+=1
                    receipt=collections.Counter()
                    for symbol,owner in imports(data,deps).items():
                        group=family(symbol.removeprefix("_"))
                        if not group: continue
                        imports_by_family[group][owner]+=1
                        receipt[group+" "+owner]+=1
                        if group=="OpenBLAS" and path.startswith("numpy/") and owner!=ACCELERATE:
                            issues.add(path+" NumPy backend "+owner)
                        if group=="OpenBLAS" and path.startswith("scipy/") and owner==ACCELERATE:
                            issues.add(path+" SciPy backend "+owner)
                    rows[path]=dict(definitions=counts,bindings=receipt,loads=deps)
    for path,record in rows.items():
        for dep in record["loads"]:
            if dep!=PYTHON and dep not in providers and not dep.startswith(("/System/Library/Frameworks/","/usr/lib/")):
                issues.add(path+" missing "+dep)
    for key,owners in ownership.items():
        if len(owners)>1: issues.add(key+" definitions in "+str(len(owners))+" images")
    if not rows or ARROW not in providers: raise ValueError("incomplete closure")
    return dict(sdk=sdk,images=rows,imports=imports_by_family,owners={k:sorted(v) for k,v in ownership.items()},
                issues=sorted(issues),runtimeAccepted=False)

if __name__=="__main__":
    for sdk in ("iphoneos","iphonesimulator"):
        result=scan(Path(sys.argv[1])/("scientific-python-"+sdk+".zip"),sdk)
        print(sdk,len(result["images"]),result["imports"],result["issues"][:8])
        Path(sys.argv[2],sdk+".json").write_text(json.dumps(result,indent=1,sort_keys=True))
