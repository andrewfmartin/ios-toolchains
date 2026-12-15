"""Audit actual Ninja commands before compiling any PyArrow target."""
from pathlib import Path
import re
import shlex
import subprocess
import sys

MODULES = {"lib", "_compute", "_csv", "_feather", "_fs", "_json",
           "_pyarrow_cpp_tests", "_acero", "_dataset", "_parquet", "_dataset_parquet"}
ARCHIVES = {"arrow", "arrow_compute", "arrow_acero", "arrow_dataset",
            "parquet", "arrow_bundled_dependencies"}


def verify(commands, sdk, prefix, framework):
    def require(ok, reason):
        if not ok:
            raise ValueError(reason + ": " + line)

    seen = set()
    runtime = "libarrow_python.dylib"
    suffix = ".cpython-315-" + sdk + ".so"
    triple = "arm64-apple-ios16.0" + ("-simulator" if sdk == "iphonesimulator" else "")
    for line in commands.splitlines():
        if " -dynamiclib " not in line:
            continue
        args = shlex.split(line)
        name = Path(args[args.index("-o")+1]).name
        print(name, flush=True)
        require(name not in seen, "duplicate output")
        seen.add(name)
        require(not re.search(r"dynamic_lookup|-undefined|-flat_namespace| -bundle| -U |@[^ ]+\.rsp", line),
                "non-strict or opaque command")
        require("-fatal_warnings" in args, "missing fatal warnings")
        versions = re.findall(r"-m[^ ]*version-min=([^ ]+)", line)
        triples = re.findall(r"-target[ =]([^ ]+)", line)
        require((versions or triples) and all(v == "16.0" for v in versions)
                and all(t == triple for t in triples), "incorrect deployment")
        require(" -arch arm64 " in line and ("iPhoneOS" if sdk == "iphoneos" else "iPhoneSimulator") + ".platform/" in line,
                "incorrect SDK")
        require([a for a in args if a.endswith("Python.framework/Python")] ==
                [framework + "/Python.framework/Python"], "wrong Python")
        require(args[args.index("-install_name")+1] == "@rpath/" + name, "install name")
        archives = [a for a in args if a.endswith(".a")]
        if name == runtime:
            expected = {prefix + "/lib/lib" + a + ".a" for a in ARCHIVES}
            require(set(archives) == expected and len(archives) == len(expected)
                    and all("-force_load -Xlinker " + a in line for a in expected), "archive ownership")
        else:
            require(not archives and any(Path(a).name == runtime for a in args), "missing canonical runtime")
    print("Generated link outputs", sdk, sorted(seen), flush=True)
    expected = {runtime} | {m + suffix for m in MODULES}
    if seen != expected:
        raise ValueError(f"incorrect link inventory: {seen ^ expected}")


if __name__ == "__main__":
    ninja, sdk, prefix, framework, report = sys.argv[1:]
    path = Path(report)
    path.mkdir(parents=True, exist_ok=True)
    commands = subprocess.check_output([ninja, "-t", "commands", "arrow_python", *sorted(MODULES)], text=True)
    (path / "commands.txt").write_text(commands)
    verify(commands, sdk, prefix, framework)
    (path / "verified").write_text(sdk + "\n")
