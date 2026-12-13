#!/usr/bin/env python3
"""Run inside the cibuildwheel iOS cross environment; prove target Python linkage."""
import os,pathlib,re,subprocess,sys,sysconfig,tempfile
def output(*args): return subprocess.check_output(args,text=True)
def run(*args): subprocess.run(args,check=True)
sdk=os.environ["BLI_PYTHON_TARGET"]
assert sdk in ("iphoneos","iphonesimulator")
assert sys.platform=="ios" and sys.version_info[:3]==(3,15,3), (sys.platform,sys.version)
target="arm64-apple-ios16.0"+("-simulator" if sdk=="iphonesimulator" else "")
slice_name="ios-arm64" if sdk=="iphoneos" else "ios-arm64_x86_64-simulator"
# Cibuildwheel's SDK manifest is checksum-pinned to the 3.15.3 upstream
# XCFramework by build-ios-wheel-candidate.py. Never use macOS Python.framework.
root=pathlib.Path.home()/"Library/Caches/cibuildwheel/python-3.15.3-iOS-XCframework/Python.xcframework"
slice_dir=root/slice_name
framework=slice_dir/"Python.framework/Python"
header=slice_dir/"include/python3.15"
if not framework.is_file() or not (header/"Python.h").is_file():
    raise RuntimeError("Expected pinned framework or Python.h not found: "+str(slice_dir))
run("xcrun","lipo",str(framework),"-verify_arch","arm64")
build=output("xcrun","vtool","-arch","arm64","-show-build",str(framework))
expected="IOS" if sdk=="iphoneos" else "IOSSIMULATOR"
if not re.search(r"(?m)^\s*platform\s+"+expected+r"\s*$",build):
    raise RuntimeError("Wrong CPython platform:\n"+build)
sysroot=output("xcrun","--sdk",sdk,"--show-sdk-path").strip()
flags=["-F"+str(slice_dir),"-framework","Python"]
with tempfile.TemporaryDirectory() as tmp:
    d=pathlib.Path(tmp)
    for language,compiler,suffix in (("C","clang",".c"),("C++","clang++",".cc")):
        src=d/("probe"+suffix); lib=d/("probe-"+compiler+".dylib")
        src.write_text('#include <Python.h>\nPyObject *answer(void) { return PyLong_FromLong(42); }\n')
        run("xcrun","--sdk",sdk,compiler,"-target",target,"-isysroot",sysroot,"-I"+str(header),"-dynamiclib",str(src),*flags,"-Wl,-undefined,error","-o",str(lib))
        linked=output("xcrun","otool","-L",str(lib))
        if "Python.framework/Python" not in linked:
            raise RuntimeError("Expected CPython framework linkage:\n"+linked)
        print(language,"target link verified:",linked)
# Explicit host-machine linker options, independent of Meson's native tools.
# The generated meson-python file supplies [binaries] and [host_machine].
machine=pathlib.Path(os.environ["BLI_PYTHON_LINK_FILE"])
machine.write_text("[built-in options]\n"+"".join(k+" = "+repr(flags)+"\n" for k in ("c_link_args","cpp_link_args")))
print("Verified CPython link flags:",machine.read_text())
