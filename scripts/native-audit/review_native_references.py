#!/usr/bin/env python3
"""Review every non-system native reference in a wheelhouse inventory.
Exact paths and install names are evidence, never a substitute for final dyld resolution.
"""
import argparse,json,pathlib,posixpath,collections

def review(report):
    result={}
    for target,info in report["targets"].items():
        native=info["native"]; bypath={x["path"]:x for x in native}
        names=collections.defaultdict(list)
        for x in native:
            for name in x["install_names"]: names[name].append(x["path"])
        rows=[]
        for x in native:
            for dep in x["dependencies"]:
                ref=dep["name"]
                if ref.startswith(("/usr/lib/","/System/Library/")):
                    status="system-sdk-verification-required"; exact=[]
                else:
                    exact=list(names.get(ref,[]))
                    if ref.startswith("@loader_path/"):
                        p=posixpath.normpath(posixpath.join(posixpath.dirname(x["path"]),ref[len("@loader_path/"):]))
                        exact=[p] if p in bypath else []
                    status="unique-candidate" if len(exact)==1 else "ambiguous" if exact else "missing-in-wheel-inventory"
                base=ref.rsplit("/",1)[-1]
                near=[p for p in bypath if p.rsplit("/",1)[-1].casefold()==base.casefold()]
                rows.append({"consumer":x["path"],"wheel":x["wheel"],"reference":ref,"status":status,"exact_candidates":exact,"basename_candidates":near})
        result[target]={"counts":dict(collections.Counter(x["status"] for x in rows)),"references":rows}
    return {"scope":"wheel-level second pass; missing may be supplied by app frameworks; no shipping acceptance","targets":result}

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("input",type=pathlib.Path);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
    r=review(json.loads(a.input.read_text()));a.output.write_text(json.dumps(r,indent=2)+"\n")
    for target,info in r["targets"].items():
        print(target,json.dumps(info["counts"],sort_keys=True))
        for row in info["references"]:
            if row["status"] in ("ambiguous","missing-in-wheel-inventory"): print(row["status"],row["consumer"],"->",row["reference"])
