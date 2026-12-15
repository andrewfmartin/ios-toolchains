#!/usr/bin/env python3
"""Target SDK settings with separate macOS build-only packages where required."""
import os,pathlib,shlex,subprocess,sys,tomllib,json,re
def settings(pkg,target,src,env):
    sdk=target.removeprefix("arm64_")
    d=pathlib.Path(".build/deps").resolve()
    n=d/"numpy"/sdk
    if not n.exists(): return
    inc=n/"headers/numpy/_core/include"
    vals={"IPHONEOS_DEPLOYMENT_TARGET":"16.0","PIP_FIND_LINKS":str(n),"PIP_CONSTRAINT":str(n/"constraints.txt"),"PIP_BUILD_CONSTRAINT":str(n/"constraints.txt"),"BLI_NUMPY_INCLUDE":str(inc),"PKG_CONFIG_PATH":"","PKG_CONFIG_LIBDIR":"/nonexistent"}
    def prefix(name): return d/name/sdk
    def patch(path,old,new):
        f=src/path; s=f.read_text()
        if s.count(old)!=1: raise RuntimeError("Expected source patch not found: "+str(path))
        f.write_text(s.replace(old,new))
    def config(name,version,cflags,libs):
        f=d/(name+"-"+sdk)
        f.write_text("#!/bin/sh\nfor arg in \"$@\"; do\n case \"$arg\" in\n --version) echo "+shlex.quote(version)+";;\n --cflags) echo "+shlex.quote(cflags)+";;\n --libs) echo "+shlex.quote(libs)+";;\n --prefix) echo "+shlex.quote(str(prefix("libxml2" if name=="xml2-config" else "libxslt")))+";;\n *) exit 2;;\n esac\n done\n")
        f.chmod(0o755)
        return str(f)
    if pkg=="pandas":
        # MacTypes.h declares nil as a macro. Rename the internal field and uses.
        header=src/"pandas/_libs/include/pandas/skiplist.h"
        text=header.read_text(); assert "node_t *nil" in text
        header.write_text(re.sub(r"\bnil\b","pandas_skiplist_nil",text))
        f=src/"pandas/meson.build"; s=f.read_text()
        start=s.index("incdir_numpy = run_command("); end=s.index("inc_np = include_directories",start)
        f.write_text(s[:start]+"incdir_numpy = run_command(py, ['-c', 'import os; print(os.environ[\"BLI_NUMPY_INCLUDE\"])'], check: true).stdout().strip()\n\n"+s[end:])
    elif pkg=="shapely":
        g=prefix("geos")
        f=src/"meson.build"; s=f.read_text()
        start=s.index("geos_dep = dependency('',"); end=s.index("# avoid accidental use",start)
        s=s[:start]+"geos_prefix = run_command(py, ['-c', 'import os; print(os.environ[\"BLI_GEOS_PREFIX\"])'], check: true).stdout().strip()\ngeos_dep = declare_dependency(include_directories: include_directories(geos_prefix / 'include'), link_args: [geos_prefix / 'lib/libgeos_c.a', geos_prefix / 'lib/libgeos.a', '-lc++'])\n\n"+s[end:]
        start=s.index("numpy_version = run_command("); end=s.index("add_project_arguments('-DNPY_NO_DEPRECATED_API",start)
        s=s[:start]+"numpy_incdir = run_command(py, ['-c', 'import os; print(os.environ[\"BLI_NUMPY_INCLUDE\"])'], check: true).stdout().strip()\nnumpy_dep = declare_dependency(include_directories: include_directories(numpy_incdir), version: '2.5.5')\n\n"+s[end:]
        f.write_text(s); vals["BLI_GEOS_PREFIX"]=str(g)
    elif pkg=="pyproj":
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent/"native-audit"))
        from pyproj_consumer import stage
        vals.update(stage(src, sdk, prefix("proj"), d/"proj-shared"/sdk))
        check=pathlib.Path(__file__).resolve().with_name("verify-ios-python-link.py")
        env["CIBW_BEFORE_BUILD_IOS"]="python "+shlex.quote(str(check))
    elif pkg=="lxml":
        x=prefix("libxml2"); t=prefix("libxslt")
        vals["XML2_CONFIG"]=config("xml2-config","2.14.6",f"-I{x}/include/libxml2",f"-L{x}/lib -lxml2 -liconv -lm")
        vals["XSLT_CONFIG"]=config("xslt-config","1.1.43",f"-I{t}/include -I{x}/include/libxml2",f"-L{t}/lib -L{x}/lib -lxslt -lexslt -lxml2 -liconv -lm")
        vals["CFLAGS"]=f"-I{x}/include/libxml2 -I{t}/include"
        vals["LDFLAGS"]=f"-L{t}/lib -L{x}/lib -liconv -lm"
    elif pkg in ("h5py","netCDF4","GDAL","pyogrio","cftime"):
        # Use explicit C header path and SDK locations. Some setup scripts
        # still import NumPy at build time; do not claim success until audited.
        vals["CFLAGS"]="-I"+str(inc)
        if pkg in ("h5py","netCDF4"):
            storage = env.get("BLI_SHARED_STORAGE")
            if storage is not None:
                if not storage or not pathlib.Path(storage).is_absolute():
                    raise ValueError("absolute pinned storage evidence directory required")
                sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent/"native-audit"))
                from storage_consumer import stage as stage_storage
                storage = stage_storage(storage,sdk,d)
            h=storage/"hdf5" if storage else prefix("hdf5")
            vals.update(HDF5_DIR=str(h),HDF5_VERSION="1.14.6",LDFLAGS=f"-L{h}/lib -lz -lm")
            vals["CFLAGS"]+=f" -I{h}/include"
            if pkg=="netCDF4":
                nc=storage/"netcdf" if storage else prefix("netcdf")
                vals.update(NETCDF4_DIR=str(nc),NETCDF4_INCDIR=str(nc/"include"),NETCDF4_LIBDIR=str(nc/"lib"),USE_NCCONFIG="0")
                vals["LDFLAGS"]+=f" -L{nc}/lib -lhdf5_hl -lhdf5"
        if pkg in ("GDAL","pyogrio"):
            g=prefix("gdal"); pr=prefix("proj"); ge=prefix("geos")
            flags=f"-L{g}/lib -lgdal -L{pr}/lib -lproj -L{ge}/lib -lgeos_c -lgeos -lc++ -lsqlite3 -lz -liconv"
            f=d/("gdal-config-"+sdk)
            f.write_text("#!/bin/sh\ncase \"$1\" in\n --version) echo 3.11.4;;\n --cflags) echo '-I"+str(g/"include")+"';;\n --libs|--dep-libs) echo '"+flags+"';;\n --prefix) echo '"+str(g)+"';;\n *) exit 2;;\nesac\n")
            f.chmod(0o755)
            vals.update(GDAL_CONFIG=str(f),GDAL_VERSION="3.11.4",LDFLAGS=flags)
    if pkg in ("scipy","nanoarrow","pyarrow","pandas","shapely","h5py","netCDF4","GDAL","pyogrio","cftime"):
        # These setup scripts import NumPy during builds.  Do not try to import
        # iOS extension binaries into the host interpreter. Install the declared
        # build requirements with genuine macOS Python, keep them out of the
        # target wheel, and point NumPy.get_include at the audited iOS headers.
        host=d/"host-build-only"
        if not host.exists():
            host.mkdir()
            req=tomllib.loads((src/"pyproject.toml").read_text())["build-system"]["requires"]
            subprocess.run([sys.executable,"-m","pip","install","--target",str(host),*req,"numpy==2.5.5","build","wheel"],check=True)
            init=host/"numpy/__init__.py"
            if not init.exists(): raise RuntimeError("Missing macOS build NumPy")
            with init.open("a") as f:
                f.write("\n# Build-only override: use target headers, not macOS headers.\nimport os as _bli_os\n_bli_host_include=get_include\ndef get_include():\n    return _bli_os.environ.get('BLI_NUMPY_INCLUDE') or _bli_host_include()\n")
            with (d/"host-build-deps.json").open("w") as f:
                subprocess.run([sys.executable,"-m","pip","list","--path",str(host),"--format=json"],stdout=f,check=True)
        for key in ("PIP_FIND_LINKS","PIP_CONSTRAINT","PIP_BUILD_CONSTRAINT"): vals.pop(key,None)
        vals["PYTHONPATH"]=str(host)
        if pkg in ("scipy","nanoarrow","pandas","shapely"):
            # All generators must execute on macOS, while clang targets iOS.
            # A real executable launcher also lets Ninja re-invoke Meson
            # for internal commands; a python -c launcher loses argv[0].
            toolbin=d/("meson-tools-"+sdk); toolbin.mkdir(exist_ok=True)
            tools={
                "meson":("mesonbuild.mesonmain","main"),
                "cython":("Cython.Compiler.Main","setuptools_main"),
                "cythonize":("Cython.Build.Cythonize","main"),
            }
            for name,(module,entry) in tools.items():
                launcher=toolbin/name
                launcher.write_text("#!"+sys.executable+"\nimport sys\nsys.path.insert(0,"+repr(str(host))+")\nfrom "+module+" import "+entry+"\nraise SystemExit("+entry+"())\n")
                launcher.chmod(0o755)
            if pkg=="scipy":
                for name,module,entry in (("f2py","numpy.f2py.f2py2e","main"),("numpy-config","numpy._configtool","main")):
                    launcher=toolbin/name
                    launcher.write_text("#!"+sys.executable+"\nimport sys\nsys.path.insert(0,"+repr(str(host))+")\nfrom "+module+" import "+entry+"\nraise SystemExit("+entry+"())\n")
                    launcher.chmod(0o755)
            alias=toolbin/"cython3"
            if not alias.exists(): alias.symlink_to(toolbin/"cython")
            subprocess.run([str(toolbin/"meson"),"--version"],check=True)
            subprocess.run([str(toolbin/"cython"),"-V"],check=True)
            vals["MESON"]=str(toolbin/"meson")
            vals["CYTHON"]=str(toolbin/"cython")
            # Meson-python's generated iOS cross file selects the compiler,
            # but does not supply the CPython framework linker arguments.
            # A second machine file adds those arguments to both C and C++.
            linkfile=d/("python-link-"+sdk+".ini")
            vals["BLI_PYTHON_LINK_FILE"]=str(linkfile)
            vals["BLI_PYTHON_TARGET"]=sdk
            env["CIBW_CONFIG_SETTINGS_IOS"]="setup-args=--cross-file="+str(linkfile)
            env["PATH"]=str(toolbin)+os.pathsep+env["PATH"]
            env["CIBW_XBUILD_TOOLS_IOS"]="cmake ninja pkg-config meson cython cython3 cythonize"
            if pkg=="scipy":
                # Use the selected verified OpenBLAS SDK, not the newer Accelerate
                # ABI whose minimum iOS version may exceed 16.
                blas=pathlib.Path(".build/science").resolve()/sdk/"openblas"
                lib=blas/"lib/libopenblas.a"
                if not lib.is_file(): raise RuntimeError("Missing target OpenBLAS")
                pc=d/("scipy-pc-"+sdk);pc.mkdir(exist_ok=True)
                pybind=host/"pybind11/include"
                if not (pybind/"pybind11/pybind11.h").is_file(): raise RuntimeError("Missing pybind11 headers")
                blaslibs=str(lib)+" -lm"
                if env.get("BLI_SCIPY_ENABLE_FORTRAN")=="1":
                    froot=pathlib.Path("fortran-sdk",sdk).resolve()
                    fruntime=froot/(froot/"runtime-relative-path.txt").read_text().strip()
                    if not fruntime.is_file(): raise RuntimeError("Missing target Flang runtime")
                    blaslibs+=" "+str(fruntime)+" -lc++"
                for name,ver,flags,libs in (
                    ("numpy","2.5.5","-I"+str(inc),""),
                    ("pybind11","3.0","-I"+str(pybind),""),
                    ("openblas","0.3.34","-I"+str(blas/"include/openblas")+" -I"+str(blas/"include"),blaslibs)):
                    if name=="pybind11":
                        ver=subprocess.check_output([sys.executable,"-c","import sys; sys.path.insert(0,"+repr(str(host))+"); import pybind11; print(pybind11.__version__)"],text=True).strip()
                    (pc/(name+".pc")).write_text("Name: "+name+"\nDescription: verified build input\nVersion: "+ver+"\nCflags: "+flags+"\nLibs: "+libs+"\n")
                vals["PKG_CONFIG_LIBDIR"]=str(pc)
                # Explicitly separate macOS generators from iOS target tools.
                from shutil import which
                pkgconf=which("pkg-config")
                if not pkgconf: raise RuntimeError("Missing macOS pkg-config executable")
                pkgconf=str(pathlib.Path(pkgconf).resolve())
                pc_tool=toolbin/"target-pkg-config"
                pc_tool.write_text("#!/bin/sh\nexec env -u PKG_CONFIG_SYSROOT_DIR PKG_CONFIG_PATH='' PKG_CONFIG_LIBDIR="+shlex.quote(str(pc))+" "+shlex.quote(pkgconf)+' "$@"\n')
                pc_tool.chmod(0o755)
                for name,version in (("numpy","2.5.5"),("openblas","0.3.34")):
                    actual=subprocess.check_output([str(pc_tool),"--modversion",name],text=True).strip()
                    if actual!=version: raise RuntimeError("Wrong target pkg-config version: "+name+" "+actual)
                subprocess.run([str(pc_tool),"--exists","pybind11"],check=True)
                macsdk=subprocess.check_output(["xcrun","--sdk","macosx","--show-sdk-path"],text=True).strip()
                native=d/("scipy-native-"+sdk+".ini")
                commands={}
                for lang,compiler,suffix,body in (("c","clang",".c","int main(void){return 0;}"),("cpp","clang++",".cc","#include <iostream>\nint main(){std::cout << 42;return 0;}")):
                    binary=subprocess.check_output(["xcrun","--sdk","macosx","--find",compiler],text=True).strip()
                    command=[binary,"-target","arm64-apple-macos","-isysroot",macsdk]
                    probe=toolbin/("native-probe"+suffix)
                    exe=toolbin/("native-probe-"+lang)
                    probe.write_text(body)
                    subprocess.run(command+[str(probe),"-o",str(exe)],check=True)
                    subprocess.run([str(exe)],check=True)
                    commands[lang]=command
                native.write_text("[binaries]\n"+"".join(k+" = "+repr(v)+"\n" for k,v in commands.items())+"[built-in options]\nc_args = []\ncpp_args = []\nc_link_args = []\ncpp_link_args = []\n")
                vals["BLI_SCIPY_PKG_CONFIG"]=str(pc_tool)
                vals["BLI_SCIPY_NATIVE_FILE"]=str(native)
                env["CIBW_CONFIG_SETTINGS_IOS"]+=" setup-args=--native-file="+str(native)
                env["CIBW_XBUILD_TOOLS_IOS"]+=" f2py numpy-config"
                full=env.get("BLI_SCIPY_ENABLE_FORTRAN")=="1"
                if full:
                    # Use the verified LP64 OpenBLAS SDK with Fortran LAPACK.
                    # SciPy's own Fortran sources are independently enabled.
                    import shutil
                    root=pathlib.Path("fortran-sdk",sdk).resolve()
                    runtime=root/(root/"runtime-relative-path.txt").read_text().strip()
                    mod=root/"include/flang"
                    driverroot=d/("flang-"+sdk)
                    driver=driverroot/"bin/flang"
                    driver.parent.mkdir(parents=True)
                    (driverroot/"include").mkdir()
                    shutil.copy2(pathlib.Path("fortran-host-compiler/bin/flang"),driver)
                    (driverroot/"include/flang").symlink_to(mod)
                    libdir=driverroot/"lib/clang/22/lib/ios"
                    libdir.mkdir(parents=True)
                    (libdir/"libflang_rt.runtime.a").symlink_to(runtime)
                    # The Darwin Flang driver also searches its adjacent lib/
                    # directory directly. Expose the identical target archive
                    # there, without introducing any macOS runtime.
                    (driverroot/"lib/libflang_rt.runtime.a").symlink_to(runtime)
                    if not runtime.is_file() or not (mod/"iso_c_binding.mod").is_file():
                        raise RuntimeError("Incomplete target Fortran SDK")
                    # Keep Flang itself intact; use a sibling adapter with the
                    # real host interpreter, not the target Python executable.
                    shim_source=pathlib.Path(__file__).resolve().with_name("flang-ios-driver.py")
                    shim=driver.parent/"flang-ios"
                    shim.write_text("#!"+sys.executable+"\n"+shim_source.read_text().split("\n",1)[1])
                    shim.chmod(0o755)
                    subprocess.run([str(shim),"--self-test"],check=True)
                    subprocess.run([str(shim),"--version"],check=True)
                    vals.update(BLI_FLANG=str(shim),BLI_FLANG_MODULES=str(mod),BLI_FLANG_RUNTIME=str(runtime))
                env["CIBW_CONFIG_SETTINGS_IOS"]+=" setup-args=-D_without-fortran="+("false" if full else "true")+" setup-args=-Dblas=openblas setup-args=-Dlapack=openblas setup-args=-Duse-ilp64=false setup-args=-Duse-pythran=false"
        if pkg=="pyarrow":
            # Match the 26.0.1 source to the native build in this same job.
            p=pathlib.Path(".build/science").resolve()/sdk/"arrow26"
            if not (p/"lib/libarrow.a").is_file(): raise RuntimeError("Missing target Arrow 26")
            vals.update(BLI_PYTHON_TARGET=sdk,BLI_ARROW_PREFIX=str(p),BLI_ARROW_TOOLCHAIN=str(d/("arrow-"+sdk+".cmake")),PYARROW_BUNDLE_ARROW_CPP="OFF",PYARROW_WITH_DATASET="ON",PYARROW_WITH_PARQUET="ON",PYARROW_WITH_COMPUTE="ON",PYARROW_WITH_ACERO="ON",PYARROW_WITH_FLIGHT="OFF",PYARROW_WITH_S3="OFF",PYARROW_WITH_GCS="OFF",PYARROW_WITH_AZURE="OFF",CMAKE_BUILD_PARALLEL_LEVEL="4")
            vals["CMAKE_ARGS"]="-DCMAKE_TOOLCHAIN_FILE="+vals["BLI_ARROW_TOOLCHAIN"]
            # Generate strict dylib extensions linked to a single Arrow runtime.
            configure=env.get("BLI_CONFIGURE_ONLY","false")
            vals.update(BLI_CONFIGURE_ONLY=configure, CMAKE_GENERATOR="Ninja",
                        BLI_GATE=str(pathlib.Path(__file__).resolve().with_name("pyarrow_link_gate.py")),
                        BLI_REPORT=str(pathlib.Path("science-report").resolve()/sdk))
            if configure=="true":
                vals.update(SKBUILD_BUILD_TARGETS="verify_ios_links", SKBUILD_INSTALL_COMPONENTS="verify_ios_links")
            from patch_pyarrow_ios import patch_source
            patch_source(src)


        env["CIBW_BUILD_FRONTEND"]="build; args: --no-isolation"
        env["CIBW_BEFORE_BUILD_IOS"]="python -c "+shlex.quote("import numpy,os; assert numpy.get_include()==os.environ['BLI_NUMPY_INCLUDE']; print('Verified host NumPy with target headers:', numpy.get_include())")
        if pkg in ("scipy","nanoarrow","pandas","shapely"):
            # Verify the exact executable from inside the cross environment
            # before invoking the PEP 517 backend.
            env["CIBW_BEFORE_BUILD_IOS"]+=" && python -c "+shlex.quote("import os,subprocess,shutil,tempfile,pathlib; subprocess.run([os.environ['MESON'],'--version'],check=True); subprocess.run(['cython','-V'],check=True); subprocess.run(['ninja','--version'],check=True); assert shutil.which('cythonize'); tmp=tempfile.TemporaryDirectory(); p=pathlib.Path(tmp.name)/'probe.pyx'; p.write_text('def answer(): return 42\\n'); subprocess.run(['cython','-3',str(p)],check=True); assert p.with_suffix('.c').stat().st_size>0; print('Host code generators verified inside iOS cross environment')")
        if pkg in ("scipy","nanoarrow","pandas","shapely"):
            preflight=pathlib.Path(__file__).resolve().with_name("verify-ios-python-link.py")
            env["CIBW_BEFORE_BUILD_IOS"]+=" && python "+shlex.quote(str(preflight))
        if pkg=="pyarrow":
            preflight=pathlib.Path(__file__).resolve().with_name("prepare-pyarrow-ios.py")
            env["CIBW_BEFORE_BUILD_IOS"]+=" && python "+shlex.quote(str(preflight))
        if pkg=="h5py":
            vals.update(HDF5_MPI="OFF",H5PY_ROS3="0",H5PY_DIRECT_VFD="0")
            patch("setup_build.py", "if os.name != 'nt':\n            settings['runtime_library_dirs']", "if os.name != 'nt' and sys.platform != 'ios':\n            settings['runtime_library_dirs']")
        if pkg=="netCDF4":
            patch("setup.py", "runtime_library_dirs=runtime_lib_dirs,", "runtime_library_dirs=[] if sys.platform == 'ios' else runtime_lib_dirs,")
            # C99 external inline definitions need an out-of-line definition
            # if the compiler does not inline the call. These private wrappers
            # can instead be static inline; preserve their upstream bodies.
            for helper in ("pfnc_inq_varndims","pfnc_inq_vardimid"):
                patch("external/nc_complex/include/nc_complex/nc_complex.h",
                      "NC_COMPLEX_EXPORT inline int "+helper+"(",
                      "static inline int "+helper+"(")
        if pkg in ("GDAL","pyogrio"):
            # Provide config by name as well as GDAL_CONFIG (some backends
            # hardcode gdal-config). cibuildwheel only admits nominated tools.
            wrapper=d/("tools-"+sdk);wrapper.mkdir(exist_ok=True)
            import shutil
            shutil.copy2(vals["GDAL_CONFIG"],wrapper/"gdal-config")
            env["PATH"]=str(wrapper)+os.pathsep+env["PATH"]
            env["CIBW_XBUILD_TOOLS_IOS"]="cmake ninja pkg-config gdal-config"
    env["CIBW_ENVIRONMENT_IOS"]=" ".join(k+"="+shlex.quote(v) for k,v in vals.items())
    return vals
