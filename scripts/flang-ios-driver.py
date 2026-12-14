#!/usr/bin/env python3
"""Narrow Darwin driver compatibility shim for a sibling genuine Flang binary."""
import os
import pathlib
import sys


def translate(args):
    result = []
    i = 0
    while i < len(args):
        arg = args[i]
        # Preserve already-forwarded linker arguments verbatim.
        if arg == "-Xlinker":
            if i + 1 >= len(args):
                raise ValueError("missing -Xlinker argument")
            result.extend(args[i:i+2])
            i += 2
            continue
        if arg == "-dynamiclib":
            # Flang's -shared emits a Darwin dylib on the Apple target.
            result.append("-shared")
        elif arg in ("-framework", "-weak_framework", "-F"):
            if i + 1 >= len(args):
                raise ValueError("missing argument to " + arg)
            value = args[i+1]
            if "," in value:
                raise ValueError("comma in framework argument: " + value)
            result.append("-Wl," + arg + "," + value)
            i += 1
        elif arg.startswith("-F") and len(arg) > 2:
            value = arg[2:]
            if "," in value:
                raise ValueError("comma in framework path: " + value)
            result.append("-Wl,-F," + value)
        else:
            result.append(arg)
        i += 1
    return result


def self_test():
    cases = [
        (["--version"], ["--version"]),
        (["-c", "probe.f90", "-o", "probe.o"], ["-c", "probe.f90", "-o", "probe.o"]),
        (["-dynamiclib", "-F/sdk", "-framework", "Python", "probe.o"],
         ["-shared", "-Wl,-F,/sdk", "-Wl,-framework,Python", "probe.o"]),
        (["-F", "/a b", "-weak_framework", "Accelerate"], ["-Wl,-F,/a b", "-Wl,-weak_framework,Accelerate"]),
        (["-Wl,-framework,Python", "-Xlinker", "-F", "-shared"],
         ["-Wl,-framework,Python", "-Xlinker", "-F", "-shared"]),
        (["--target=arm64-apple-ios16.0", "-L/runtime", "-lc++", "-Wl,-dead_strip_dylibs",
          "-Wl,-headerpad_max_install_names", "-dynamiclib", "libopenblas.a"],
         ["--target=arm64-apple-ios16.0", "-L/runtime", "-lc++", "-Wl,-dead_strip_dylibs",
          "-Wl,-headerpad_max_install_names", "-shared", "libopenblas.a"]),
    ]
    for original, expected in cases:
        if translate(original) != expected:
            raise RuntimeError("Unexpected translation: " + repr(original))
    for invalid in (["-framework"], ["-F"], ["-Xlinker"]):
        try:
            translate(invalid)
        except ValueError:
            continue
        raise RuntimeError("Accepted invalid argument: " + repr(invalid))
    print("Flang iOS driver argument translation tests passed")


def main():
    if sys.argv[1:] == ["--self-test"]:
        self_test()
        return
    driver = pathlib.Path(__file__).resolve().with_name("flang")
    if not driver.is_file():
        raise RuntimeError("Missing genuine sibling Flang executable: " + str(driver))
    os.execv(str(driver), [str(driver), *translate(sys.argv[1:])])


if __name__ == "__main__":
    main()
