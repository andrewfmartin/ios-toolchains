"""Summarize retained archive definitions, not proof of registration."""
import json,re,sys
from pathlib import Path
root=Path(sys.argv[1]); results=[]
for p in sorted(root.rglob("archive-*.defined")):
    lines=p.read_text(errors="replace").splitlines()
    matches=[x for x in lines if re.search(r"core.?functions|extensionloader|loadextension",x,re.I)]
    results.append({"archive":p.with_suffix(".path").read_text().strip(),"definitions":len(lines),"extension_matches":matches,"core_functions_matches":sum(bool(re.search(r"core.?functions",x,re.I)) for x in matches)})
if len(results)<3:raise SystemExit("incomplete archive evidence")
out={"scope":"defined-symbol inventory only; registration and runtime not proven","archives":results}
for x in results:print(x["archive"],"core_functions matches",x["core_functions_matches"])

# Distinguish extension entry points from catalog hints and loader infrastructure.
for archive in results:
    symbols = [s for s in archive["extension_matches"] if re.search("core.?functions", s, re.I)]
    for symbol in symbols:
        print(symbol[:512])
    archive["load_methods"] = [s for s in symbols if re.search("CoreFunctionsExtension[0-9]*Load|core_functions_init", s)]
    print(archive["archive"], "load method candidates", len(archive["load_methods"]))
Path(sys.argv[2]).write_text(json.dumps(out, indent=2))
