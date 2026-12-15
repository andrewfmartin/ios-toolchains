"""Cross-check the two independently retained ownership diagnostics, never promote them."""
import hashlib
import json
import re
from pathlib import Path
from zipfile import ZipFile

PINS = {
    "iphoneos": (16898020304, "73df9eabfdcf634c5d8e3f4632ec0e93e365d1620d74942b4006fabf3afa9725"),
    "iphonesimulator": (16897600559, "04474193dd5187b1ad4812048b38cb94411d628eb52fd272c69626fba610dbb7"),
}


def extract(target):
    number, digest = PINS[target]
    file = Path(str(number)+".zip")
    if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
        raise ValueError("untrusted diagnostic")
    with ZipFile(file) as archive:
        data = json.loads(archive.read("state.json"))
        evidence = json.loads(archive.read("ownership.json"))
    if evidence["sdk"] != target or len(evidence["providers"]) != 263:
        raise ValueError("wrong slice or incomplete inventory")
    output = {}
    for family, row in data["families"].items():
        def canonical(path):
            return path.replace(target, "ios-target")
        def group(path):
            return canonical(path).split("/", 1)[0]
        groups = {}
        for path, counts in sorted(row["images"].items()):
            if path not in evidence["providers"].values():
                raise ValueError("unregistered image")
            if counts.get("code", 0):
                groups[group(path)] = groups.get(group(path), 0) + 1
        print(target, family, "code by package", groups)
        state = {}
        for symbol in row["stateAndSelectedCode"]:
            records = symbol["definitions"]
            images = sorted({canonical(d["path"]) for d in records})
            if len(images) != symbol["imageCount"]:
                raise ValueError("unexpected owner count")
            state[symbol["symbol"], symbol["storage"]] = sorted(
                (canonical(d["path"]), d["section"], d["scope"], d["weak"]) for d in records)
            if re.fullmatch(r"H5_libinit_g|H5E_ALIGNMENT_g|H5is_library_threadsafe|openblas_xerbla_lock|proj_normalize_for_visualization|GEOS_init_r", symbol["symbol"]):
                print(target, symbol["symbol"], symbol["storage"], sorted({d["scope"] for d in records}), images)
        output[family] = state
    return output


if __name__ == "__main__":
    device, sim = (extract(target) for target in PINS)
    if device.keys() != sim.keys():
        raise ValueError("different families")
    drift = {}
    for family in device:
        left, right = device[family], sim[family]
        drift[family] = [key for key in sorted(left.keys() | right.keys()) if left.get(key) != right.get(key)]
        print(family, "comparable state/code symbols", len(left), "slice differences", len(drift[family]))
    Path("drift.json").write_text(json.dumps(dict(differences=drift, runtimeAccepted=False), indent=2))
    if any(drift.values()):
        raise SystemExit("review cross-slice differences")
