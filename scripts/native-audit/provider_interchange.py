"""Validate a version-one provider graph. Metadata only, never authorization."""
import argparse, hashlib, json, os, re, stat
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
def decode(data):
    def unique(items):
        result = dict(items)
        if len(items) != len(result):
            raise ValueError("duplicate object key")
        return result
    return json.loads(data, object_pairs_hook=unique)


def verify_inventory(data, *, expected_digest, repository, revision, target, root, maximum):
    """Expected values must come from a separately trusted record."""
    if hashlib.sha256(data).hexdigest() != expected_digest:
        raise ValueError("untrusted envelope")
    doc = decode(data)
    order = validate(doc)
    if (doc["sourceRepository"],doc["sourceRevision"],doc["target"]) != (repository,revision,target):
        raise ValueError("wrong provenance")
    providers = {p["id"]:p for p in doc["providers"]}
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC
    directory = os.open(root, flags | os.O_DIRECTORY)
    try:
        for provider in order:
            key = providers[provider]["artifactSHA256"]
            fd = os.open(key, flags | os.O_NONBLOCK, dir_fd=directory)
            with os.fdopen(fd,"rb") as stream:
                before = os.fstat(fd)
                if not stat.S_ISREG(before.st_mode) or not 0 < before.st_size <= maximum:
                    raise ValueError("invalid artifact type or size")
                digest = hashlib.sha256()
                remaining = before.st_size
                while remaining:
                    chunk = stream.read(min(remaining,1 << 20))
                    if not chunk:
                        raise ValueError("truncated artifact")
                    digest.update(chunk)
                    remaining -= len(chunk)
                after = os.stat(key,dir_fd=directory,follow_symlinks=False)
                if (stream.read(1) or digest.hexdigest()!=key or not os.path.samestat(before,after)
                        or before.st_ctime_ns != after.st_ctime_ns):
                    raise ValueError("changed or corrupt artifact")
    finally:
        os.close(directory)
    return order


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path)
    for name in ("expected_digest","repository","revision","target","root"):
        parser.add_argument("--"+name.replace("_","-"))
    parser.add_argument("--maximum",type=int)
    args = vars(parser.parse_args())
    with args.pop("manifest").open("rb") as source:
        data = source.read(4194305)
    if len(data)>4194304:
        parser.error("manifest too large")
    verify = any(x is not None for x in args.values())
    if verify and not all(args.values()):
        parser.error("all trust inputs are required together")
    order = verify_inventory(data,**args) if verify else validate(decode(data))
    print(json.dumps({"dependencyOrder":order,"artifactsVerified":verify,"authorization":False}))
