"""Identify duplicated static implementations, including non-exported text symbols."""
from collections import defaultdict
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile
from macho_inventory import inspect
from state_ownership import Ownership
from arrow_closure import imports, PYTHON, ARROW

# Separate entry points allow a partial archive extraction to be visible.
PROBES = {
    "BLAS": ["dgemm_", "cblas_dgemm", "openblas_get_config"],
    "LAPACK": ["dgesv_", "dgetrf_"],
    "Fortran": ["_FortranAioBeginExternalListOutput", "_FortranAStopStatement"],
    "OpenMP": ["omp_get_num_threads", "__kmpc_fork_call"],
    "HDF5": ["H5open", "H5Fopen", "H5get_libversion"],
    "NetCDF": ["nc_open", "nc_inq_libvers"],
    "GDAL": ["GDALOpen", "GDALVersionInfo"],
    "PROJ": ["proj_create", "proj_context_create", "proj_trans"],
    "GEOS": ["GEOS_init_r", "GEOSversion"],
}


def images(outer, replacement, sdk):
    wheels = [p for p in outer.namelist() if p.endswith(".whl") and not Path(p).name.startswith("pyarrow-")]
    new, = [p for p in replacement.namelist() if Path(p).name.startswith("pyarrow-26.0.1-") and p.endswith("arm64_"+sdk+".whl")]
    for name in wheels + [new]:
        with zipfile.ZipFile(io.BytesIO((replacement if name==new else outer).read(name))) as wheel:
            for path in wheel.namelist():
                if path.endswith((".so",".dylib")):
                    yield path, wheel.read(path)


def audit(sdk):
    sections = Ownership()
    owners = defaultdict(list)
    providers = {}
    issues = []
    edges = defaultdict(set)
    with zipfile.ZipFile("science.zip") as outer, zipfile.ZipFile("wheels.zip") as replacement, tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp)/"image"
        for path, blob in images(outer, replacement, sdk):
            info = inspect(blob)
            version, = info["build_versions"]
            if version["platform"] != (2 if sdk=="iphoneos" else 7) or version["minimum"] > 0x100000:
                issues.append(path+" platform")
            identity, = info["install_names"]
            if identity in providers:
                issues.append(path+" duplicates "+identity)
            providers[identity] = path
            deps = [d["name"] for d in info["dependencies"]]
            for ref in deps:
                edges[ref].add(path)
                if ref not in (ARROW,PYTHON) and not ref.startswith(("/usr/lib/","/System/Library/Frameworks/")):
                    issues.append(path+" unexpected "+ref)
            bindings = {}
            try:
                bindings = imports(blob, deps)
            except ValueError as error:
                issues.append(path+" "+str(error))
            sections.add(path, blob, bindings)
            f.write_bytes(blob)
            defined = set(subprocess.check_output(["llvm-nm","--defined-only","--just-symbol-name",str(f)],text=True).splitlines())
            for family, symbols in PROBES.items():
                for symbol in symbols:
                    if "_"+symbol in defined:
                        owners[symbol].append(path)
    report = sections.report()
    Path("state.json").write_text(json.dumps(report, sort_keys=True, indent=2))
    for family, entry in report["families"].items():
        if entry["repeatedStateNames"]:
            issues.append(f"{family} repeated writable/TLS names require review")
    if len(providers)!=263 or ARROW not in providers:
        issues.append("incomplete image inventory")
    for family, symbols in PROBES.items():
        counts = {s:len(owners[s]) for s in symbols}
        print(family, counts)
        if not any(counts.values()):
            issues.append(family+" ownership unproven")
        for s,count in counts.items():
            if count>1:
                issues.append(f"{s} defined in {count} images")
    print("Images",len(providers),"Python consumers",len(edges[PYTHON]),"Arrow consumers",len(edges[ARROW]))
    print("Findings",len(issues),issues[:25])
    Path("ownership.json").write_text(json.dumps(dict(sdk=sdk, symbols=owners, providers=providers,
        consumers={k:sorted(v) for k,v in edges.items()}, issues=issues,
        scope="Static symbol samples and ordinals. Absence may reflect stripping. No runtime authorization."),indent=2))
    return bool(issues)


if __name__=="__main__":
    sys.exit(audit(sys.argv[1]))
