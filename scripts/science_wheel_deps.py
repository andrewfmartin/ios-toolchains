#!/usr/bin/env python3
"""Target SDK settings for isolated iOS builds. No host NumPy import substitutes."""
import os,pathlib,shlex,subprocess,sys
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
        g=prefix("proj"); vals.update(PROJ_DIR=str(g),PROJ_VERSION="9.6.2",LDFLAGS="-lc++ -lsqlite3")
        # Embed actual offline CRS data using the upstream package-data path.
        internal=src/"pyproj/proj_dir/share/proj"; internal.mkdir(parents=True,exist_ok=True)
        import shutil
        shutil.copytree(g/"share/proj",internal,dirs_exist_ok=True)
        vals["PROJ_WHEEL"]="1"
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
            h=prefix("hdf5")
            vals.update(HDF5_DIR=str(h),HDF5_VERSION="1.14.6",LDFLAGS=f"-L{h}/lib -lz -lm")
            vals["CFLAGS"]+=f" -I{h}/include"
            if pkg=="netCDF4":
                nc=prefix("netcdf"); vals.update(NETCDF4_DIR=str(nc),NETCDF4_INCDIR=str(nc/"include"),NETCDF4_LIBDIR=str(nc/"lib"),USE_NCCONFIG="0")
                vals["LDFLAGS"]+=f" -L{nc}/lib -lhdf5_hl -lhdf5"
        if pkg in ("GDAL","pyogrio"):
            g=prefix("gdal"); pr=prefix("proj"); ge=prefix("geos")
            flags=f"-L{g}/lib -lgdal -L{pr}/lib -lproj -L{ge}/lib -lgeos_c -lgeos -lc++ -lsqlite3 -lz -liconv"
            f=d/("gdal-config-"+sdk)
            f.write_text("#!/bin/sh\ncase \"$1\" in\n --version) echo 3.11.4;;\n --cflags) echo '-I"+str(g/"include")+"';;\n --libs|--dep-libs) echo '"+flags+"';;\n --prefix) echo '"+str(g)+"';;\n *) exit 2;;\nesac\n")
            f.chmod(0o755)
            vals.update(GDAL_CONFIG=str(f),GDAL_VERSION="3.11.4",LDFLAGS=flags)
    env["CIBW_ENVIRONMENT_IOS"]=" ".join(k+"="+shlex.quote(v) for k,v in vals.items())
    return vals
