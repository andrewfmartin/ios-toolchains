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
        if node["kind"] != "FunctionDecl" or not node["name"].startswith("proj_"):
            continue
        name = node["name"]
        if node.get("variadic") or name in functions or not re.fullmatch("proj_[a-zA-Z0-9_]+", name):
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
    if len(functions) != 286 or "proj_normalize_for_visualization" not in functions:
        raise ValueError("unexpected PROJ 9.6.2 public surface: "+str(len(functions)))
    return functions


def emit(folder, functions):
    # Keep the archive's hidden definitions intact. Only prefixed wrappers are
    # exported. __typeof__ makes the compiler check each definition against
    # its original prototype, including by-value coordinates and callbacks.
    public = ['#pragma once', '#include "proj.h"', '#ifdef __cplusplus', 'extern "C" {', '#endif']
    implementation = ['#include "proj.h"']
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
    src = prefix/"include/proj.h"
    shutil.copyfile(src, folder/"proj.h")
    compiler = [clang, "-target", TARGETS[sdk], "-I"+str(folder)]
    functions = declarations(folder/"proj.h", compiler)
    emit(folder, functions)
    subprocess.run([*compiler, "-x", "c", "-std=c11", "-ffreestanding", "-fPIC", "-fvisibility=hidden",
                    "-Werror=incompatible-pointer-types", "-O2", "-c", str(folder/"proj_shared.c"),
                    "-o", str(folder/"provider.o")], check=True)
    return functions


def symbols(tool, file, options):
    result = subprocess.check_output([tool, *options, str(file)], text=True)
    return {words[-1] for line in result.splitlines() if (words := line.split()) and words[-1].startswith("_")}


def preflight(sdk, prefix, folder, clang="clang", nm="llvm-nm"):
    from macho_inventory import inspect
    functions = generate(sdk, prefix, folder, clang)
    obj = folder/"provider.o"
    archive = prefix/"lib/libproj.a"
    database = prefix/"share/proj/proj.db"
    if hashlib.sha256(database.read_bytes()).hexdigest() != DATABASE:
        raise ValueError("unexpected offline database")
    metadata = inspect(obj.read_bytes())
    version, = metadata["build_versions"]
    if version["platform"] != (2 if sdk == "iphoneos" else 7) or version["minimum"] != 0x100000:
        raise ValueError("wrong bridge target")
    provided = symbols(nm, archive, ["-g", "--defined-only"])
    defined = symbols(nm, obj, ["-g", "--defined-only"])
    consumed = symbols(nm, obj, ["--undefined-only"])
    required = {"_"+s for s in functions}
    exports = set((folder/"exports.txt").read_text().splitlines())
    report = dict(target=sdk, required=len(required), exports=len(exports), missing=sorted(required-provided),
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
    parser.add_argument("output", type=Path)
    parser.add_argument("--nm", default="llvm-nm")
    parser.add_argument("--clang", default="clang")
    preflight(**vars(parser.parse_args()))
