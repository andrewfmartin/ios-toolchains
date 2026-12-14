#!/usr/bin/env python3
"""Inventory extension import names, SDK references and provider contracts."""
import argparse,collections,json,pathlib,re
def audit(report):
    result={}
    for target,data in report["targets"].items():
        suffixes=collections.Counter(); modules=collections.defaultdict(list); providers=collections.defaultdict(list); system=collections.defaultdict(list)
        for image in data["native"]:
            p=image["path"]
            if p.endswith(".so"):
                leaf=p.rsplit("/",1)[-1]
                m=re.fullmatch(r"([^.]+)(\..+)?\.so",leaf)
                if m:
                    suffix=m.group(2) or ""
                    suffixes[suffix+".so"]+=1
                    module=p.rsplit("/",1)[0].replace("/",".")+"."+m.group(1) if "/" in p else m.group(1)
                    modules[module].append(p)
            for dep in image["dependencies"]:
                ref=dep["name"]
                (system if ref.startswith(("/usr/lib/","/System/Library/")) else providers)[ref].append(p)
        result[target]={"suffix_counts":dict(suffixes),"extension_modules":dict(modules),"duplicate_module_candidates":{k:v for k,v in modules.items() if len(v)>1},"system_sdk_references":dict(system),"external_provider_contracts":dict(providers)}
    return {"scope":"Inventory only; actual CPython suffixes, SDK exports and app provider paths must be verified independently","targets":result}
if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("input",type=pathlib.Path);p.add_argument("--output",type=pathlib.Path,required=True);a=p.parse_args()
    report=audit(json.loads(a.input.read_text()))
    a.output.write_text(json.dumps(report,indent=2)+"\n")
    for target,d in report["targets"].items():
        print(target,"suffixes",json.dumps(d["suffix_counts"],sort_keys=True))
        print("unique system references",len(d["system_sdk_references"]))
        for k,v in sorted(d["external_provider_contracts"].items()): print("provider",k,len(v))
        for k,v in sorted(d["duplicate_module_candidates"].items()): print("duplicate module",k,v)
