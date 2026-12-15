"""Compare each historical Darwin lookup with the new wheel's library ordinal and exports."""
import collections
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
import zipfile

from macho_inventory import inspect

ARROW = "@rpath/libarrow_python.dylib"
PYTHON = "@rpath/Python.framework/Python"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def imports(blob, dependencies):
    # LC_SYMTAB, nlist_64. For two-level undefined external references,
    # n_desc's high byte selects a 1-based LC_LOAD_* library ordinal.
    _, _, _, _, count, _, flags, _ = struct.unpack_from("<8I", blob)
    require(flags & 0x80, "flat namespace")
    pos = 32
    tables = []
    for _ in range(count):
        cmd, size = struct.unpack_from("<II", blob, pos)
        if cmd == 2:
            require(size == 24, "bad LC_SYMTAB")
            tables.append(struct.unpack_from("<4I", blob, pos+8))
        pos += size
    require(len(tables) == 1, "missing or duplicate symbol table")
    start, number, strings, length = tables[0]
    require(start+16*number <= len(blob) and strings+length <= len(blob), "bad table bounds")
    result = {}
    for i in range(number):
        offset, kind, _, desc, _ = struct.unpack_from("<IBBHQ", blob, start+16*i)
        if kind & 0xe0 or (kind & 0x0f) != 1:
            continue
        require(0 < offset < length, "symbol string offset")
        end = blob.index(0, strings+offset, strings+length)
        name = blob[strings+offset:end].decode()
        ordinal = desc >> 8
        require(0 < ordinal <= len(dependencies) and ordinal < 254, "unbound reference "+name)
        require(name not in result, "ambiguous import "+name)
        result[name] = dependencies[ordinal-1]
    return result


def audit(wheel, sdk, historical):
    with zipfile.ZipFile(io.BytesIO(wheel)) as z:
        paths = [p for p in z.namelist() if p.endswith((".so", ".dylib"))]
        require(len(set(paths)) == len(paths) == 12, "unexpected image count")
        require([p for p in paths if p.endswith(".dylib")] == ["pyarrow/libarrow_python.dylib"], "provider count")
        with tempfile.TemporaryDirectory() as tmp:
            runtime = Path(tmp)/"libarrow_python.dylib"
            runtime.write_bytes(z.read("pyarrow/libarrow_python.dylib"))
            trie = subprocess.check_output(["llvm-objdump", "--macho", "--exports-trie", str(runtime)], text=True)
            exports = set(re.findall(r"(?m)^\s*0x[0-9a-fA-F]+\s+(\S+)", trie))
        require(exports, "empty export trie")
        bound = {}
        for path in paths:
            blob = z.read(path)
            image = inspect(blob)
            require(image["kind"] == 6 and image["install_names"] == ["@rpath/"+Path(path).name], path+" identity")
            versions = image["build_versions"]
            require(len(versions)==1 and versions[0]["platform"] == (2 if sdk=="iphoneos" else 7)
                    and versions[0]["minimum"] == 0x100000, path+" platform")
            require(all(r.rstrip("/") == "@loader_path" for r in image["rpaths"]), path+" rpath")
            deps = [d["name"] for d in image["dependencies"]]
            require(deps.count(PYTHON)==1, path+" Python")
            require(all(d in (PYTHON, ARROW) or d.startswith(("/usr/lib/", "/System/Library/Frameworks/"))
                        for d in deps), path+" provider")
            if path.endswith(".so"):
                require(path.endswith(".cpython-315-"+sdk+".so") and deps.count(ARROW)==1, path+" ABI")
            refs = imports(blob, deps)
            for symbol, provider in refs.items():
                if provider == ARROW:
                    require(symbol in exports, path+" missing export "+symbol)
            bound[path] = refs
        rows = []
        for line in historical:
            target, path, detail = line.split(":",2)
            if target != sdk:
                continue
            require(path in bound, "missing replacement "+path)
            symbol = re.search(r"external (\S+) \(dynamically looked up\)", detail).group(1)
            provider = bound[path].get(symbol)
            rows.append(dict(image=path, symbol=symbol, provider=provider,
                             exported=symbol in exports))
        require(len(rows)==209, "historical cardinality")
        return dict(wheelSHA256=hashlib.sha256(wheel).hexdigest(), exports=len(exports),
                    historical=rows, imports=bound)


if __name__ == "__main__":
    history = json.loads(Path(sys.argv[1]).read_text())["errors"]
    require(len(history)==418, "historical inventory")
    report = {}
    with zipfile.ZipFile(sys.argv[2]) as archive:
        for sdk in ("iphoneos","iphonesimulator"):
            wheel, = [p for p in archive.namelist() if p.endswith("arm64_"+sdk+".whl") and Path(p).name.startswith("pyarrow-26.0.1-")]
            report[sdk] = audit(archive.read(wheel),sdk,history)
            print(sdk, report[sdk]["exports"], collections.Counter(x["provider"] for x in report[sdk]["historical"]))
            Path("arrow-closure.json").write_text(json.dumps(report, indent=2))
    for result in report.values():
        require(all(x["provider"] == ARROW and x["exported"] for x in result["historical"]),
                "historical symbols still need review")
