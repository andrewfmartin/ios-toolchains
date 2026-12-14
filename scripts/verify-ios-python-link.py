#!/usr/bin/env python3
"""Run inside the cibuildwheel iOS cross environment; prove target Python linkage."""
import os,pathlib,re,subprocess,sys,sysconfig,tempfile
def output(*args): return subprocess.check_output(args,text=True)
def run(*args): subprocess.run(args,check=True)
sdk=os.environ["BLI_PYTHON_TARGET"]
assert sdk in ("iphoneos","iphonesimulator")
# The cross venv reports the macOS interpreter's patch version even
# though its sysconfig/platform are redirected to the iOS SDK.
if sys.platform!="ios" or sys.version_info[:2]!=(3,15):
    raise RuntimeError("Expected CPython 3.15 iOS cross environment: "+repr((sys.platform,sys.version)))
print("Host interpreter executing cross build:",sys.version)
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
# Check the target's actual version macros, not the host runtime.
patchlevel=(header/"patchlevel.h").read_text()
for name,value in (("PY_MAJOR_VERSION","3"),("PY_MINOR_VERSION","15"),("PY_MICRO_VERSION","3")):
    if not re.search(r"(?m)^\s*#\s*define\s+"+name+r"\s+"+value+r"\b",patchlevel):
        raise RuntimeError("Wrong target Python version macro: "+name)
if not re.search(r'(?m)^\s*#\s*define\s+PY_VERSION\s+"3\.15\.3"',patchlevel):
    raise RuntimeError("Expected release Python 3.15.3 target headers")
print("Verified target CPython 3.15.3 headers:",header)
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
config="[built-in options]\n"+"".join(k+" = "+repr(flags)+"\n" for k in ("c_link_args","cpp_link_args"))
if "BLI_SCIPY_PKG_CONFIG" in os.environ:
    pc=os.environ["BLI_SCIPY_PKG_CONFIG"]
    inc=os.environ["BLI_NUMPY_INCLUDE"]
    for name in ("numpy","pybind11","openblas"):
        run(pc,"--exists",name)
        print(name,"target pkg-config:",output(pc,"--cflags","--libs",name).strip())
    if "-I"+inc not in output(pc,"--cflags","numpy").split():
        raise RuntimeError("pkg-config did not resolve audited target NumPy headers")
    if "BLI_FLANG" in os.environ:
        import shlex
        driver=os.environ["BLI_FLANG"]
        mod=os.environ["BLI_FLANG_MODULES"]
        runtime=os.environ["BLI_FLANG_RUNTIME"]
        fargs=["--target="+target,"-isysroot",sysroot,"-I"+mod,"-fintrinsic-modules-path",mod]
        flibs=["-L"+str(pathlib.Path(runtime).parent),"-lc++"]
        fframework=["-Wl,-F,"+str(slice_dir),"-Wl,-framework,Python"]
        # Meson Fortran sanity checks on cross builds omit fortran_link_args.
        # Make the target runtime search path and C++ runtime part of the
        # compiler command, rather than relying on per-target linker options.
        fc=[driver]+fargs+flibs
        with tempfile.TemporaryDirectory() as tmp:
            d=pathlib.Path(tmp)
            src=d/"sanity_check_for_fortran.f90"
            exe=d/"sanity_check_for_fortran_cross.exe"
            src.write_text("program main\n  print *, 'Fortran executable link verified'\nend program main\n")
            run(*fc,"-o",str(exe),str(src))
            build=output("xcrun","vtool","-show-build",str(exe))
            if not re.search(r"(?m)^\s*platform\s+"+expected+r"\s*$",build):
                raise RuntimeError("Wrong Fortran sanity executable platform: "+build)
            print("Meson-equivalent Fortran executable link verified:",build)
        with tempfile.TemporaryDirectory() as tmp:
            d=pathlib.Path(tmp)
            f=d/"probe.f90"; o=d/"probe.o"; c=d/"entry.c"; co=d/"entry.o"; so=d/"probe.dylib"
            f.write_text("""subroutine probe(x) bind(C)
use iso_c_binding
real(c_double), intent(out)::x
real(c_double), allocatable::a(:)
real(c_double)::b(1)
integer::ipiv(1),info
allocate(a(1)); a=2d0; b=4d0
call dgesv(1,1,a,1,ipiv,b,1,info)
x=b(1)
deallocate(a)
end subroutine
""")
            c.write_text('#include <Python.h>\nextern void probe(double*);\nPyObject *answer(void){double x;probe(&x);return PyFloat_FromDouble(x);}\n')
            run(driver,*fargs,"-c",str(f),"-o",str(o))
            run("xcrun","--sdk",sdk,"clang","-target",target,"-isysroot",sysroot,"-I"+str(header),"-c",str(c),"-o",str(co))
            blas=shlex.split(output(pc,"--libs","openblas"))
            run("xcrun","--sdk",sdk,"clang++","-target",target,"-isysroot",sysroot,"-dynamiclib",str(co),str(o),*blas,runtime,*flags,"-Wl,-undefined,error","-o",str(so))
            print("Fortran/OpenBLAS/Python target link verified:",output("xcrun","otool","-L",str(so)))
            fso=d/"flang-probe.dylib"
            # Reproduce the precise Darwin flags emitted by Meson for _fblas.
            # The adapter must link the real mixed-language dylib, not just
            # pass a version check or a plain Fortran executable.
            run(*fc,"-Wl,-dead_strip_dylibs","-Wl,-headerpad_max_install_names","-dynamiclib",str(co),str(o),*blas,*flags,"-Wl,-undefined,error","-o",str(fso))
            fbuild=output("xcrun","vtool","-show-build",str(fso))
            if not re.search(r"(?m)^\s*platform\s+"+expected+r"\s*$",fbuild):
                raise RuntimeError("Wrong adapter-linked platform: "+fbuild)
            if "DYLIB" not in output("xcrun","otool","-hv",str(fso)):
                raise RuntimeError("Adapter did not produce a Mach-O dylib")
            linked=output("xcrun","otool","-L",str(fso))
            if "Python.framework/Python" not in linked:
                raise RuntimeError("Flang-linked module missing Python framework")
            print("Direct Flang target link verified:",linked)
        config="[built-in options]\n"+"".join(k+" = "+repr(flags+[runtime,"-lc++"])+"\n" for k in ("c_link_args","cpp_link_args"))+"fortran_args = "+repr(fargs)+"\nfortran_link_args = "+repr(fframework)+"\n"
        config+="[binaries]\nfortran = "+repr(fc)+"\npkg-config = "+repr(pc)+"\n[properties]\nnumpy-include-dir = "+repr(inc)+"\n"
    else:
        config+="[binaries]\npkg-config = "+repr(pc)+"\n[properties]\nnumpy-include-dir = "+repr(inc)+"\n"
    print("SciPy native machine file:",pathlib.Path(os.environ["BLI_SCIPY_NATIVE_FILE"]).read_text())
machine.write_text(config)
print("Verified CPython link flags:",machine.read_text())
