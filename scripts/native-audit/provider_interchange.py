"""Validate a version-one provider graph. Metadata only, never authorization."""
import json, re, sys
from pathlib import Path
def validate(doc):
    def require(ok, msg):
        if not ok: raise ValueError(msg)
    def fields(value, required, optional=()):
        require(isinstance(value,dict) and set(required)<=set(value)<=set(required)|set(optional),
                "missing or unexpected fields")
    def string(value):
        return isinstance(value,str) and bool(value.strip())
    fields(doc, ("schemaVersion","sourceRepository","sourceRevision","target","providers"))
    require(type(doc["schemaVersion"]) is int and doc["schemaVersion"] == 1, "schema")
    require(isinstance(doc["providers"],list) and doc["providers"], "empty provider set")
    require(all(string(doc[k]) for k in ("sourceRepository","sourceRevision","target")), "provenance")
    require(bool(doc["sourceRepository"].strip()), "repository")
    require(bool(re.fullmatch("[0-9a-f]{40}",doc["sourceRevision"])), "revision")
    target=doc["target"]; require(bool(target), "target")
    providers={}; commands={}
    for p in doc["providers"]:
        fields(p, ("id","version","abi","target","artifactSHA256","dependencies","commands",
                   "operations","resources","executionPolicy"), ("interruption","dependencyRequirements"))
        require(all(string(p[k]) for k in ("id","version","abi","artifactSHA256")), "identity")
        for key in ("dependencyRequirements","interruption"):
            require(isinstance(p.get(key, {}),dict), key)
        for pin in p.get("dependencyRequirements",{}).values():
            fields(pin, ("version","abi","artifactSHA256"))
        i=p["id"]
        require(i and i not in providers, "duplicate or empty provider")
        require(p["target"]==target and p["version"] and p["abi"], "identity")
        require(bool(re.fullmatch("[0-9a-f]{64}",p["artifactSHA256"])), "digest")
        require(p["executionPolicy"] in ("serialized","sessionSerialized","concurrent"), "policy")
        for key in ("dependencies","commands","operations","resources"):
            require(isinstance(p[key],list) and all(isinstance(x,str) and x for x in p[key]), key)
            require(len(set(p[key]))==len(p[key]), "duplicate "+key)
        require(set(p.get("dependencyRequirements") or {})==set(p["dependencies"]), "exact dependency requirements mandatory")
        require(set(p.get("interruption") or {})==set(p["operations"]), "interruption contract mandatory")
        for c in (p.get("interruption") or {}).values():
            fields(c, ("policy","recovery","cleanupRequirements"))
            require(c["policy"] in ("nativeInterrupt","cooperativeCheckpoint","operationBoundary","nonInterruptible"), "interrupt policy")
            require(c["recovery"] in ("verifyAndReuse","recreateWorker","quarantine"), "recovery")
            require(isinstance(c["cleanupRequirements"],list) and all(isinstance(x,str) for x in c["cleanupRequirements"]), "cleanup")
        for c in p["commands"]:
            require(c not in commands,"ambiguous command"); commands[c]=i
        providers[i]=p
    visiting=set(); done=set(); order=[]
    def visit(i):
        require(i in providers,"missing dependency "+i)
        require(i not in visiting,"cycle "+i)
        if i in done:return
        visiting.add(i); p=providers[i]
        for d in sorted(p["dependencies"]):
            visit(d)
            for k in ("version","abi","artifactSHA256"):
                require(p["dependencyRequirements"][d][k]==providers[d][k],"dependency mismatch "+d)
        visiting.remove(i);done.add(i);order.append(i)
    for i in sorted(providers):visit(i)
    return order
if __name__=="__main__":
    print(json.dumps({"dependencyOrder":validate(json.loads(Path(sys.argv[1]).read_text())),"authorization":False}))
