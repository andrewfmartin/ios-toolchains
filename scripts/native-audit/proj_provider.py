"""Generate a single ABI-checked C facade over the preserved, hidden PROJ archive."""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
from pathlib import Path

TARGETS = {"iphoneos": "arm64-apple-ios16.0", "iphonesimulator": "arm64-apple-ios16.0-simulator"}
DATABASE = "8553ee5421a734e42c47f8e4265793ef9ac960df04d81cad56ba136de1602290"


def declarations(header, compiler):
    ast = subprocess.check_output([*compiler, "-x", "c", "-ffreestanding",
                                   "-Xclang", "-ast-dump=json", "-fsyntax-only", str(header)])
    functions = {}
    for node in json.loads(ast)["inner"]:
        if node["kind"] != "FunctionDecl" or not node["name"].startswith(("proj_", "geod_")):
            continue
        name = node["name"]
        if node.get("variadic") or name in functions or not re.fullmatch("(?:proj|geod)_[a-zA-Z0-9_]+", name):
            raise ValueError("invalid or duplicate function: "+name)
        result = node["type"]["qualType"].split("(", 1)[0].strip()
        args, values = [], []
        for arg in node.get("inner", []):
            if arg["kind"] != "ParmVarDecl":
                continue
            value = f"arg{len(args)}"
            argtype = arg["type"]["qualType"]
            if "(*)" in argtype:
                args.append(argtype.replace("(*)", "(*"+value+")"))
            else:
                args.append(argtype+" "+value)
            values.append(value)
        functions[name] = (result, ", ".join(args) or "void", ", ".join(values))
    if len(functions) != 307 or sum(n.startswith("proj_") for n in functions) != 286 or "proj_normalize_for_visualization" not in functions:
        raise ValueError("unexpected PROJ 9.6.2 public surface: "+str(len(functions)))
    return functions


def emit(folder, functions):
    # Keep the archive's hidden definitions intact. Only prefixed wrappers are
    # exported. __typeof__ makes the compiler check each definition against
    # its original prototype, including by-value coordinates and callbacks.
    public = ['#pragma once', '#include "api.h"', '#ifdef __cplusplus', 'extern "C" {', '#endif']
    implementation = ['#include "api.h"']
    remap, exports = [], []
    for name, (result, args, values) in sorted(functions.items()):
        symbol = "shared_"+name
        prototype = f'extern __typeof__({name}) {symbol} __attribute__((visibility("default")));'
        public.append(prototype)
        implementation.append(prototype)
        statement = "" if result == "void" else "return "
        implementation.append(f"{result} {symbol}({args}) {{ {statement}{name}({values}); }}")
        remap.append(f"#define {name} {symbol}")
        exports.append("_"+symbol)
    public += ["#ifdef __cplusplus", "}", "#endif", *remap]
    for path, lines in [("proj_shared.h", public), ("proj_shared.c", implementation), ("exports.txt", exports)]:
        (folder/path).write_text("\n".join(lines)+"\n")


def generate(sdk, prefix, folder, clang="clang"):
    folder.mkdir(exist_ok=True, parents=True)
    for name in ("proj.h", "proj_experimental.h", "geodesic.h"):
        shutil.copyfile(prefix/"include"/name, folder/name)
    (folder/"api.h").write_text('#include "proj.h"\n#include "geodesic.h"\n')
    compiler = [clang, "-target", TARGETS[sdk], "-I"+str(folder)]
    functions = declarations(folder/"api.h", compiler)
    emit(folder, functions)
    subprocess.run([*compiler, "-x", "c", "-std=c11", "-ffreestanding", "-fPIC", "-fvisibility=hidden",
                    "-Werror=incompatible-pointer-types", "-O2", "-c", str(folder/"proj_shared.c"),
                    "-o", str(folder/"provider.o")], check=True)
    return functions


def symbols(tool, file, options):
    result = subprocess.check_output([tool, *options, str(file)], text=True)
    return {words[-1] for line in result.splitlines() if (words := line.split()) and words[-1].startswith("_")}


def members(data):
    """Read the BSD extended names used in the two pinned Darwin archives."""
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("not a regular archive")
    pos = 8
    while pos < len(data):
        h = data[pos:pos+60]
        if len(h) != 60 or h[58:] != b"`\n":
            raise ValueError("invalid member header")
        size = int(h[48:58])
        offset = int(h[3:16]) if h.startswith(b"#1/") else 0
        pos += 60
        if not 0 <= offset < size or pos+size > len(data):
            raise ValueError("invalid member bounds")
        name = data[pos:pos+offset].rstrip(b"\x00") if offset else h[:16].rstrip(b" /")
        if not name.startswith(b"__.SYMDEF"):
            yield name.decode(), data[pos+offset:pos+size]
        pos += size + size % 2


def table(blob, sdk):
    import struct
    from macho_inventory import inspect
    metadata = inspect(blob)
    if not metadata or metadata["kind"] != 1:
        raise ValueError("missing relocatable object")
    version, = metadata["build_versions"]
    if version["platform"] != (2 if sdk == "iphoneos" else 7) or version["minimum"] != 0x100000:
        raise ValueError(f"unexpected build version: {version}")
    pos, tables = 32, []
    for _ in range(struct.unpack_from("<I", blob, 16)[0]):
        cmd, size = struct.unpack_from("<II", blob, pos)
        if cmd == 2:
            if size != 24:
                raise ValueError("bad symbol table")
            tables.append(struct.unpack_from("<4I", blob, pos+8))
        pos += size
    (start, count, strings, length), = tables
    if start+16*count > len(blob) or strings+length > len(blob):
        raise ValueError("out-of-bounds table")
    for i in range(count):
        offset, kind = struct.unpack_from("<IB", blob, start+i*16)
        if not kind & 1 or kind & 0xe0:
            continue
        if not 0 < offset < length:
            raise ValueError("invalid symbol offset")
        end = blob.index(0, strings+offset, strings+length)
        yield blob[strings+offset:end].decode(), kind


ARCHIVES = {
    "iphoneos": "85480f9af53604839c74ef79de3479ec7ac3a78aeb28c30246b7bfded958c9e9",
    "iphonesimulator": "843a8a2e36f7013f8f4e6caa66a1d94724c3bfd11282592d396e4aebad7f1e17",
}


def preflight(sdk, prefix, folder, clang="clang", nm=None):
    functions = generate(sdk, prefix, folder, clang)
    obj = folder/"provider.o"
    archive = prefix/"lib/libproj.a"
    database = prefix/"share/proj/proj.db"
    if hashlib.sha256(database.read_bytes()).hexdigest() != DATABASE:
        raise ValueError("unexpected offline database")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != ARCHIVES[sdk]:
        raise ValueError("unexpected archive")
    required = {"_"+s for s in functions}
    provided, private = set(), set()
    count = 0
    for member, blob in members(archive.read_bytes()):
        count += 1
        for name, kind in table(blob, sdk):
            if name in required and kind & 0xe == 0xe:
                if name in provided:
                    raise ValueError("duplicate owner for "+name)
                provided.add(name)
                if kind & 0x10:
                    private.add(name)
    result = list(table(obj.read_bytes(), sdk))
    defined = {s for s, kind in result if kind & 0x1e == 0xe}
    consumed = {s for s, kind in result if not kind & 0xe}
    if nm and provided != required.intersection(symbols(nm, archive, ["-g", "--defined-only"])):
        raise ValueError("llvm-nm disagrees with archive parser")
    exports = set((folder/"exports.txt").read_text().splitlines())
    report = dict(target=sdk, members=count, privateExtern=len(private), required=len(required), exports=len(exports), missing=sorted(required-provided),
                  unexpectedExports=sorted(defined-exports), missingExports=sorted(exports-defined),
                  unreferenced=sorted(required-consumed), database=DATABASE,
                  archive=hashlib.sha256(archive.read_bytes()).hexdigest(), runtimeAccepted=False)
    print(json.dumps(report, sort_keys=True))
    (folder/"preflight.json").write_text(json.dumps(report, indent=2))
    if required-provided or exports != defined or required-consumed:
        raise ValueError("incomplete C facade or missing archive definitions")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", choices=TARGETS)
    parser.add_argument("prefix", type=Path)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--nm")
    parser.add_argument("--clang", default="clang")
    preflight(**vars(parser.parse_args()))
