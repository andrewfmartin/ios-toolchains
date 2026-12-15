"""Assemble a non-release wheelhouse candidate from two immutable inputs."""
import hashlib
import json
from pathlib import Path
import runpy
import zipfile

recipe = runpy.run_path(str(Path(__file__).with_name("extend-scientific-wheelhouse.py")))
require = recipe["require"]
inputs = Path("inputs")
output = Path("candidate")
output.mkdir()
catalog = json.loads((inputs/"closure.json").read_text())
require(catalog["python"]=="3.15.3" and catalog["minimum_ios"]=="16.0" and not catalog["missing"], "base closure")
require(set(catalog["targets"]) == set(recipe["TARGETS"]), "target identity")
with recipe["archive"](inputs/"wheels.zip") as replacement:
    for target, packages in catalog["targets"].items():
        sdk = target.removeprefix("arm64_")
        old = packages["pyarrow"]
        source, = [n for n in replacement.namelist() if Path(n).name.startswith("pyarrow-26.0.1-") and n.endswith(target+".whl")]
        wheel = replacement.read(source)
        entry = recipe["inspect"](Path(source).name, wheel, target, dict(
            run=49467624991, artifact=16846120412,
            archive_sha256="ba785f95513286f09657d05dc6a861ad8b824d033c62a2b24fd008ae7f7bc87c",
            source_revision="2741f3dcf8dd4b964e38d84bab37b4f391d4c616"))
        for key in ("name","version","requires","requires_python"):
            require(entry[key]==old[key], "changed dependency contract "+key)
        entry.update(native_binary_count=12,effective_minimum_ios="16.0",
                     packaging_note="Enforce iOS 16.0 and a single @rpath/libarrow_python.dylib per process.")
        packages["pyarrow"] = entry
        lock = "".join(f"{n}=={v['version']} --hash=sha256:{v['sha256']}\n" for n,v in sorted(packages.items()))
        base = "scientific-python-"+sdk+".zip"
        replaced = 0
        with recipe["archive"](inputs/base) as z, zipfile.ZipFile(output/base,"x") as dest:
            for path in z.namelist():
                if path.endswith(".whl"):
                    if Path(path).name == old["file"]:
                        require(recipe["sha"](z.read(path))==old["sha256"], "wrong superseded input")
                        dest.writestr(str(Path(path).with_name(entry["file"])),wheel)
                        replaced += 1
                    else:
                        dest.writestr(path,z.read(path))
                elif Path(path).name=="requirements.lock":
                    dest.writestr(path,lock)
                elif not path.endswith("/"):
                    raise ValueError("review additional metadata "+path)
        require(replaced==1,"expected one replacement")
        print(target,entry["sha256"],len(packages))
catalog["validation"]="Metadata and RECORD candidate only. Static runtime ownership and application acceptance blocked."
(output/"closure.json").write_text(json.dumps(catalog,indent=2))
with (output/"SHA256SUMS").open("w") as hashes:
    for path in sorted(output.iterdir()):
        if path.name != "SHA256SUMS":
            with path.open("rb") as data:
                print(hashlib.file_digest(data,"sha256").hexdigest(),path.name,sep="  ",file=hashes)
