#!/usr/bin/env python3
"""Audit actual wheel binaries against pinned Python and Apple SDK providers."""
import pathlib,subprocess,zipfile,io,json,re,tempfile,sys
def cmd(*a): return subprocess.check_output(a,text=True,stderr=subprocess.STDOUT)
root=pathlib.Path(sys.argv[1]); pythonroot=pathlib.Path(sys.argv[2]); out=pathlib.Path(sys.argv[3]);out.mkdir(exist_ok=True)
errors=[]; report={}
for sdk,slice_name in (("iphoneos","ios-arm64"),("iphonesimulator","ios-arm64_x86_64-simulator")):
    sdkroot=pathlib.Path(cmd("xcrun","--sdk",sdk,"--show-sdk-path").strip())
    framework=pythonroot/slice_name/"Python.framework/Python"
    entries=[]; cache={}
    def exports(path):
        if path not in cache:
            cache[path]=set(cmd("xcrun","nm","-arch","arm64","-gUj",str(path)).splitlines())
        return cache[path]
    try:
        pyexports=exports(framework)
        build=cmd("xcrun","vtool","-arch","arm64","-show-build",str(framework))
        if not re.search(r"(?m)^\s*platform\s+"+("IOS" if sdk=="iphoneos" else "IOSSIMULATOR")+r"\s*$",build): errors.append(sdk+": wrong Python platform")
        header=pythonroot/slice_name/"include/python3.15/patchlevel.h"
        if not re.search(r'(?m)^\s*#\s*define\s+PY_VERSION\s+"3\.15\.3"',header.read_text()): errors.append(sdk+": wrong Python version")
        with zipfile.ZipFile(root/("scientific-python-"+sdk+".zip")) as outer,tempfile.TemporaryDirectory() as tmp:
            binary=pathlib.Path(tmp)/"image"
            for wheel in outer.namelist():
                if not wheel.endswith(".whl"):continue
                with zipfile.ZipFile(io.BytesIO(outer.read(wheel))) as z:
                    for name in z.namelist():
                        if not name.endswith((".so",".dylib")):continue
                        binary.write_bytes(z.read(name))
                        try:
                            links=cmd("xcrun","otool","-arch","arm64","-L",str(binary))
                            undefined=cmd("xcrun","nm","-arch","arm64","-um",str(binary))
                            missing=[]; system=[]
                            for line in undefined.splitlines():
                                m=re.search(r"external\s+(\S+)\s+\(from Python\)",line)
                                if m and m.group(1) not in pyexports:missing.append(m.group(1))
                                if "dynamically looked up" in line: errors.append(sdk+":"+name+": "+line.strip())
                            for line in links.splitlines()[1:]:
                                ref=line.strip().split(" (compatibility",1)[0]
                                if ref.startswith(("/usr/lib/","/System/Library/")):
                                    p=sdkroot/ref.lstrip("/")
                                    stub=p.with_suffix(".tbd") if p.suffix==".dylib" else pathlib.Path(str(p)+".tbd")
                                    exists=p.exists() or stub.exists()
                                    system.append({"reference":ref,"sdk_path_exists":exists})
                                    if not exists:errors.append(sdk+":"+name+": SDK provider absent "+ref)
                            if missing:errors.append(sdk+":"+name+": missing Python exports "+str(missing))
                            entries.append({"wheel":wheel,"path":name,"undefined":undefined,"links":links,"missing_python_exports":missing,"system":system})
                        except Exception as e:errors.append(sdk+":"+name+": "+str(e))
        report[sdk]={"python_build":build,"python_export_count":len(pyexports),"images":entries}
    except Exception as e:errors.append(sdk+": "+str(e))
(out/"sdk-provider-audit.json").write_text(json.dumps({"targets":report,"errors":errors,"scope":"Python ordinal exports and SDK stub existence; system symbol/reexport closure and runtime imports pending"},indent=2))
print("errors",len(errors));print("\n".join(errors));sys.exit(bool(errors))
