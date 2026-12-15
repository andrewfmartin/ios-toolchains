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
Path(sys.argv[2]).write_text(json.dumps(out,indent=2))
for x in results:print(x["archive"],"core_functions matches",x["core_functions_matches"])
