#!/usr/bin/env python3
"""Candidate acquisition/build only: exact CPython 3.15.3 iOS SDK, no desktop wheels."""
import hashlib, importlib.resources, json, os, pathlib, re, shutil, subprocess, sys, tarfile, urllib.request, zipfile
from packaging.tags import ios_platforms
from packaging.utils import parse_wheel_filename
from packaging.specifiers import SpecifierSet
from packaging.version import Version
from science_wheel_deps import settings
pkg=sys.argv[1]
root=pathlib.Path.cwd()
out=root/"wheel-candidate"; out.mkdir()
work=root/".build/wheel-src"; work.mkdir(parents=True)
def get(url):
    with urllib.request.urlopen(url,timeout=90) as f: return f.read()
pinned={"scipy":"1.18.1","pyarrow":"26.0.1","numpy":"2.5.5","pandas":"3.1.2","cftime":"1.6.6.1","lxml":"6.2.1","pyproj":"3.8.0","shapely":"2.2.0","GDAL":"3.11.4","h5py":"3.16.0","netCDF4":"1.7.5.1.post1","pyogrio":"0.13.0"}
version_path="/"+pinned[pkg] if pkg in pinned else ""
data=json.loads(get(f"https://pypi.org/pypi/{pkg}{version_path}/json"))
version=data["info"]["version"]
requires=data["info"].get("requires_python")
if requires and not SpecifierSet(requires).contains("3.15.3",prereleases=True):
    raise SystemExit(f"{pkg} {version} requires {requires}; not compatible with Python 3.15.3")
targets=("arm64_iphoneos","arm64_iphonesimulator")
def compatible(filename,target):
    try: _,_,_,tags=parse_wheel_filename(filename)
    except Exception: return False
    platforms=set(ios_platforms((16,0),target))
    for t in tags:
        if t.platform=="any" and t.abi=="none" and t.interpreter in ("py3","py315","cp315"): return True
        if t.platform not in platforms: continue
        if t.interpreter=="cp315" and t.abi in ("cp315","abi3","none"): return True
        if t.abi=="abi3" and re.fullmatch(r"cp3[0-9]+",t.interpreter) and int(t.interpreter[3:])<=15: return True
    return False
def download(u,dest):
    b=get(u["url"]); digest=hashlib.sha256(b).hexdigest()
    if digest!=u["digests"]["sha256"]: raise RuntimeError("PyPI digest mismatch")
    p=dest/u["filename"]; p.write_bytes(b); return p
lock={"package":pkg,"version":version,"requires_dist":data["info"].get("requires_dist"),"source":None,"upstream_wheels":[],"target_python":"3.15.3","target_minimum_ios":"16.0","validation":"candidate only; no runtime tests"}
(out/"lock.json").write_text(json.dumps(lock,indent=2))
if pkg=="scipy" and os.environ.get("BLI_SCIPY_ENABLE_FORTRAN")=="1":
    lock["scipy_mode"]="native Fortran enabled; verified OpenBLAS LP64 original Fortran LAPACK"
need=[]
for target in targets:
    matches=[u for u in data["urls"] if not u.get("yanked") and compatible(u["filename"],target)]
    # PyArrow must be built against the explicitly staged repaired Arrow SDKs.
    # A compatible upstream wheel cannot establish that provenance.
    if matches and pkg not in ("pyarrow","pyproj") and not (pkg=="scipy" and os.environ.get("BLI_SCIPY_ENABLE_FORTRAN")=="1"):
        u=sorted(matches,key=lambda a:a["filename"])[0]
        p=out/u["filename"]
        if not p.exists(): download(u,out)
        lock["upstream_wheels"].append({"target":target,"file":u["filename"],"sha256":u["digests"]["sha256"],"url":u["url"]})
    else: need.append(target)
(out/"lock.json").write_text(json.dumps(lock,indent=2))
if need:
    src=[u for u in data["urls"] if u["packagetype"]=="sdist" and not u.get("yanked") and u["filename"].endswith(".tar.gz")]
    if len(src)!=1: raise SystemExit("No unique source distribution available")
    if pkg=="pyarrow":
        from patch_pyarrow_ios import SOURCE_SHA256
        if src[0]["digests"]["sha256"] != SOURCE_SHA256: raise RuntimeError("Unpinned PyArrow source")
    s=src[0]; archive=download(s,work)
    lock["source"]={"url":s["url"],"sha256":s["digests"]["sha256"],"filename":s["filename"]}
    (out/"lock.json").write_text(json.dumps(lock,indent=2))
    if pkg=="pyproj" and lock["source"]["sha256"] != "efa59725bba68bf97fa808b61302df32934acdceb6a5c92a8dd0e71dc266a876":
        raise RuntimeError("unexpected pyproj sdist")
    unpack=work/"source"; unpack.mkdir()
    with tarfile.open(archive) as t: t.extractall(unpack,filter="data")
    roots=list(unpack.iterdir())
    if len(roots)!=1 or not roots[0].is_dir(): raise RuntimeError("Unexpected source archive root")
    # v4.3.5 ships a 3.15.2 SDK by default; update only its iOS tarball
    # to the exact checksum-verified 3.15.3 SDK used by the application.
    resource=importlib.resources.files("cibuildwheel").joinpath("resources/build-platforms.toml")
    text=resource.read_text()
    oldurl="https://www.python.org/ftp/python/3.15.2/python-3.15.2-iOS-XCframework.tar.gz"
    newurl="https://www.python.org/ftp/python/3.15.3/python-3.15.3-iOS-XCframework.tar.gz"
    oldsha="0f9fc7f61ceb8278a69fc7ec6089aad81789a96fa42f31cfe6d2f5f860d20a62"
    newsha="0b397be1701f9a82169a0105fb726ec094b42cf0c8e8e53a0a23eb459481278e"
    if text.count(oldurl)!=3 or text.count(oldsha)!=3: raise RuntimeError("Unexpected pinned cibuildwheel SDK manifest")
    resource.write_text(text.replace(oldurl,newurl).replace(oldsha,newsha))
    if pkg=="numpy":
        # NumPy documents the cross-file longdouble_format property.
        # Apple ARM64 iOS uses binary64 long double. Verify with the actual
        # target compiler before providing the property to Meson.
        for sdk,target in [("iphoneos","arm64-apple-ios16.0"),("iphonesimulator","arm64-apple-ios16.0-simulator")]:
            check=work/(sdk+"-ld.c")
            check.write_text('#include <float.h>\n_Static_assert(sizeof(long double)==8 && LDBL_MANT_DIG==53 && LDBL_MAX_EXP==1024,"unsupported long double ABI");\n')
            subprocess.run(["xcrun","--sdk",sdk,"clang","-target",target,"-c",str(check),"-o",str(check.with_suffix(".o"))],check=True)
        m=roots[0]/"numpy/_core/meson.build"
        source=m.read_text()
        old="longdouble_format = meson.get_external_property('longdouble_format', 'UNKNOWN')"
        assert source.count(old)==1
        source=source.replace(old,old+"\nif meson.is_cross_build() and host_machine.system() == 'darwin' and host_machine.cpu_family() == 'aarch64'\n  longdouble_format = 'IEEE_DOUBLE_LE'\nendif")
        # Cross file can identify iOS as 'ios' instead of 'darwin'.
        source=source.replace("host_machine.system() == 'darwin'","host_machine.system() in ['darwin', 'ios']")
        m.write_text(source)
        lock["local_patch"]="Verified ARM64 iOS long double ABI; avoid running target test executable"
    config=work/"cibuildwheel.toml"
    config.write_text('''[tool.cibuildwheel]
build-frontend = "build"
test-command = ""
[tool.cibuildwheel.ios]
xbuild-tools = ["cmake", "ninja", "pkg-config"]
environment = { IPHONEOS_DEPLOYMENT_TARGET = "16.0", PKG_CONFIG_PATH = "", PKG_CONFIG_LIBDIR = "/nonexistent" }
''')
    # Explicitly use separate build invocations so a simulator failure doesn't
    # hide a successful device wheel. Native dependency-specific patches are
    # not guessed; a failed build reports the actual blocker.
    failures=[]
    for target in need:
        env=os.environ.copy()
        env["CIBW_BUILD"]="cp315-ios_"+target
        env["CIBW_ARCHS_IOS"]=target
        env["CIBW_TEST_SKIP"]="*"
        if pkg=="numpy": env["CIBW_CONFIG_SETTINGS_IOS"]="setup-args=-Dblas=accelerate setup-args=-Dlapack=accelerate setup-args=-Duse-ilp64=false setup-args=-Dallow-noblas=false"
        build_src=roots[0]
        if pkg=="pyproj" and not (root/".build/deps/numpy"/target.removeprefix("arm64_")).is_dir():
            raise RuntimeError("Missing staged dependencies for canonical PROJ")
        if (root/".build/deps/numpy").exists():
            # Isolate source patches between device and simulator.
            build_src=work/target
            shutil.copytree(roots[0],build_src)
            target_settings=settings(pkg,target,build_src,env)
            lock.setdefault("target_sdk_settings",{})[target]=target_settings
        log=out/(target+"-build.log")
        with log.open("w") as f:
            result=subprocess.run([sys.executable,"-m","cibuildwheel","--platform","ios","--config-file",str(config),"--output-dir",str(out),str(build_src)],env=env,stdout=f,stderr=subprocess.STDOUT)
        print(log.read_text()[-16000:])
        if result.returncode: failures.append(target)
    lock["source_build_failures"]=failures
    if pkg=="pyarrow" and os.environ.get("BLI_CONFIGURE_ONLY")=="true":
        for wheel in out.glob("*.whl"):
            wheel.unlink()  # configuration-only backend output is never a candidate
        if failures or not all((root/"science-report"/t.removeprefix("arm64_")/"verified").exists() for t in targets):
            raise SystemExit("PyArrow generated command verification failed")
        print("Both generated command sets passed. No native compilation or execution accepted.")
        sys.exit(0)
else: failures=[]
# Audit wheels even if a sibling build failed. Architecture alone is insufficient.
report=[]
for wheel in sorted(out.glob("*.whl")):
    applicable=[t for t in targets if compatible(wheel.name,t)]
    if not applicable: raise RuntimeError(f"Rejected incompatible wheel {wheel.name}")
    record={"file":wheel.name,"sha256":hashlib.sha256(wheel.read_bytes()).hexdigest(),"targets":applicable,"binaries":[]}
    with zipfile.ZipFile(wheel) as z:
        for i in z.infolist():
            p=pathlib.PurePosixPath(i.filename)
            if p.is_absolute() or ".." in p.parts: raise RuntimeError("Unsafe wheel path")
            if p.suffix not in (".so",".dylib",".a") and ".framework" not in str(p): continue
            if i.is_dir(): continue
            tmp=work/"binary-check"; tmp.write_bytes(z.read(i))
            desc=subprocess.check_output(["file","-b",str(tmp)],text=True)
            if "Mach-O" not in desc and "archive" not in desc:
                if p.suffix in (".so",".dylib",".a"): raise RuntimeError(f"Unexpected binary type: {p}: {desc}")
                continue
            subprocess.run(["xcrun","lipo",str(tmp),"-verify_arch","arm64"],check=True)
            cmds=subprocess.check_output(["xcrun","otool","-l",str(tmp)],text=True)
            platforms=re.findall(r"(?m)^\s*platform\s+(\S+)",cmds)
            if len(applicable)!=1: raise RuntimeError("Binary found in universal pure wheel")
            expected={"arm64_iphoneos":{"2","ios"},"arm64_iphonesimulator":{"7","iossimulator","ios_simulator"}}[applicable[0]]
            if not platforms or any(x.lower() not in expected for x in platforms): raise RuntimeError(f"Wrong or unknown platform: {p} {platforms}")
            mins=re.findall(r"(?m)^\s*minos\s+([0-9.]+)",cmds)
            if not mins or any(Version(x)>Version("16.0") for x in mins): raise RuntimeError(f"Unsupported deployment minimum: {p} {mins}")
            links=subprocess.check_output(["xcrun","otool","-L",str(tmp)],text=True)
            record["binaries"].append({"path":str(p),"platforms":sorted(set(platforms)),"minos":sorted(set(mins)),"dependencies":links})
    if pkg=="pyproj":
        from pyproj_consumer import audit
        target, = applicable
        sdk = target.removeprefix("arm64_")
        audit(wheel, sdk, root/".build/deps/proj-shared"/sdk)
    if pkg in ("h5py","netCDF4") and "BLI_SHARED_STORAGE" in os.environ:
        sys.path.insert(0,str(pathlib.Path(__file__).resolve().parent/"native-audit"))
        from storage_consumer import verify_consumer
        used=set()
        with zipfile.ZipFile(wheel) as archive:
            for name in archive.namelist():
                if name.endswith((".a",".dylib")):
                    raise RuntimeError("storage provider must be external")
                if name.endswith(".so"):
                    used.update(verify_consumer(archive.read(name),[]))
        if ("_H5" if pkg=="h5py" else "_nc_") not in used:
            raise RuntimeError("storage provider not bound")
        record["storageImports"]=sorted(used)
    report.append(record)
(out/"binary-audit.json").write_text(json.dumps(report,indent=2))
(out/"lock.json").write_text(json.dumps(lock,indent=2))
covered={t for item in report for t in item["targets"]}
if covered!=set(targets): raise SystemExit(f"Missing validated wheel candidates: {set(targets)-covered}; see build logs")
print("Compatible candidate wheels for both slices; dependency resolution, framework conversion and execution are NOT verified.")
