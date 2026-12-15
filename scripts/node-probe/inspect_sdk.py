"""Inspect upstream OSS Node framework without executing downloaded code."""
import io
import json
import plistlib
import subprocess
import sys
import zipfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"native-audit"))
from macho_inventory import inspect
from arrow_closure import imports

with zipfile.ZipFile("provider.zip") as outer:
    print(outer.namelist()[:12])
    member, = [n for n in outer.namelist() if Path(n).name=="node.xcframework.zip"]
    inner = outer.read(member)
report = {}
with zipfile.ZipFile(io.BytesIO(inner)) as z:
    for path in z.namelist():
        if not path.endswith("/node.framework/node"):
            continue
        blob=z.read(path)
        info=inspect(blob)
        meta=plistlib.loads(z.read(path[:-4]+"Info.plist"))
        version, = info["build_versions"]
        platform=version["platform"]
        deps=[d["name"] for d in info["dependencies"]]
        print(path,meta["CFBundleVersion"],version,deps,info["rpaths"])
        if (platform not in (2,7) or platform in report or version["minimum"]>0x100000
            or meta["CFBundleVersion"]!="26.12.1" or info["kind"]!=6
            or info["install_names"]!=["@rpath/node.framework/node"]
            or "@rpath/ios_system.framework/ios_system" not in deps
            or any("JavaScriptCore" in d or not d.startswith(("/System/Library/Frameworks/","/usr/lib/","@rpath/ios_system.framework/ios_system")) for d in deps)):
            raise ValueError("provider identity or linkage")
        f=Path("node.bin")
        f.write_bytes(blob)
        exports=set(subprocess.check_output(["llvm-nm","--defined-only","--extern-only","--just-symbol-name",str(f)],text=True).splitlines())
        if not {"_node_ios_main","_npm_ios_main","_npx_ios_main"} <= exports:
            raise ValueError("missing command entry points")
        refs=imports(blob,deps)
        report[platform]=dict(image=info,version=meta["CFBundleVersion"],exports=sorted(exports),imports=refs)
if set(report)!={2,7}:
    raise ValueError("target inventory")
Path("provider.json").write_text(json.dumps(report,indent=2))
