#!/usr/bin/env python3
"""Stage the pinned official Python iOS SDK, then package the unsigned app.
Generic ARM64 iOS SDK packaging. No application-specific code or datasets.
"""
import argparse
import hashlib
import os
import stat
import fnmatch
import pathlib
import plistlib
import shutil
import subprocess
import tarfile

ROOT = pathlib.Path(__file__).resolve().parents[1]
STAGE = ROOT / ".build/python-sdk"
DIGEST = "0b397be1701f9a82169a0105fb726ec094b42cf0c8e8e53a0a23eb459481278e"
VERSION = "3.15"


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(*args):
    subprocess.run(list(map(str, args)), check=True)


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def merge_tree(source, target, root, counts):
    """Merge equal entries only. Never overwrite or follow destination links."""
    require(target.is_dir() and not target.is_symlink(), f"Unsafe destination: {target}")
    entries = {p.name.casefold(): p.name for p in target.iterdir()}
    for src in sorted(source.iterdir()):
        if fnmatch.fnmatch(src.name, "libpython*.dylib"):
            counts["aliases"] += 1
            continue
        dst = target / src.name
        key = src.name.casefold()
        require(key not in entries or entries[key] == src.name,
                f"Case-insensitive path collision: {dst}")
        entries[key] = src.name
        exists = os.path.lexists(dst)
        mode = src.lstat().st_mode
        if stat.S_ISLNK(mode):
            # Only internal standard-library links are safe to relocate.
            resolved = src.resolve(strict=True)
            require(resolved.is_relative_to(root.resolve()), f"External library symlink: {src}")
            if exists:
                require(dst.is_symlink() and os.readlink(src) == os.readlink(dst),
                        f"Conflicting library symlink: {dst}")
                counts["identical"] += 1
            else:
                dst.symlink_to(os.readlink(src))
        elif stat.S_ISDIR(mode):
            if not exists:
                dst.mkdir()
            merge_tree(src, dst, root, counts)
        elif stat.S_ISREG(mode):
            if exists:
                require(not dst.is_symlink() and dst.is_file() and
                        src.stat().st_size == dst.stat().st_size and file_hash(src) == file_hash(dst),
                        f"Conflicting duplicate library file: {dst}")
                counts["identical"] += 1
            else:
                shutil.copy2(src, dst)
                counts["copied"] += 1
        else:
            raise RuntimeError(f"Unexpected library entry type: {src}")


def check_extension_duplicates(dyn, frameworks=None):
    modules = sorted(dyn.rglob("*.so"))
    names = set()
    identifiers = set()
    for so in modules:
        relative = so.relative_to(dyn)
        module = ".".join(relative.parts[:-1] + (so.name.split(".")[0],))
        name = ("Python-" + module).casefold()
        identifier = module.replace("_", "-").casefold()
        require(name not in names and identifier not in identifiers,
                f"Duplicate Python extension identity: {module}")
        require(frameworks is None or not os.path.lexists(frameworks / ("Python-" + module + ".framework")),
                f"Existing extension framework: {module}")
        require(not os.path.lexists(so.with_suffix(".fwork")), f"Existing extension marker: {so}")
        names.add(name)
        identifiers.add(identifier)
    print("Unique Python extension frameworks:", len(names), flush=True)
    return modules


def stage(archive):
    with archive.open("rb") as f:
        require(hashlib.file_digest(f, "sha256").hexdigest() == DIGEST, "Python SDK checksum mismatch")
    if STAGE.exists():
        shutil.rmtree(STAGE)
    extracted = STAGE / "archive"
    extracted.mkdir(parents=True)
    with tarfile.open(archive, "r:gz") as f:
        f.extractall(extracted, filter="data")
    # The official distribution also ships a testbed copy of the SDK.
    # Select only the distribution root, verified in the public SDK run.
    xc = extracted / "Python.xcframework"
    require((xc / "Info.plist").is_file(), "Missing distribution Python.xcframework at archive root")
    print("Python SDK distribution:", xc, flush=True)
    print("SDK children:", sorted(x.name for x in xc.iterdir()), flush=True)
    info = plistlib.loads((xc / "Info.plist").read_bytes())
    slices = [x for x in info["AvailableLibraries"] if x["SupportedPlatform"] == "ios"
              and not x.get("SupportedPlatformVariant") and "arm64" in x["SupportedArchitectures"]]
    require(len(slices) == 1, "Expected exactly one ARM64 device slice")
    item = slices[0]
    src = xc / item["LibraryIdentifier"]
    fw = src / item["LibraryPath"]
    require(fw.name == "Python.framework" and (fw / "Headers/Python.h").is_file(), "Missing Python framework headers")
    dest = STAGE / "iphoneos"
    dest.mkdir()
    shutil.copytree(fw, dest / fw.name, symlinks=True)
    binary = dest / fw.name / "Python"
    run("xcrun", "lipo", binary, "-verify_arch", "arm64")
    # CPython distributes common and architecture-specific library trees.
    lib = dest / "lib"
    lib.mkdir()
    print("Device slice children:", sorted(x.name for x in src.iterdir()), flush=True)
    # Some distributions separate common Python source and device libraries.
    # Merge any common tree first, followed by the selected device tree only.
    trees = [x for x in (xc / "lib", src / "lib-arm64", src / "lib") if x.is_dir()]
    require(trees, "No standard library trees in the selected device SDK")
    seen = set()
    counts = {"copied": 0, "identical": 0, "aliases": 0}
    for tree in trees:
        resolved = tree.resolve()
        if resolved in seen:
            print("Skipping duplicate library tree:", tree.relative_to(xc), flush=True)
            continue
        seen.add(resolved)
        print("Staging standard library:", tree.relative_to(xc), flush=True)
        # The libpython dylib aliases point to the framework binary, already
        # staged above. Exclude them before copying, not after merging.
        merge_tree(tree, lib, xc, counts)
    print("Library merge audit:", counts, flush=True)
    for link in lib.rglob("*"):
        if link.is_symlink():
            require(link.resolve(strict=True).is_relative_to(dest.resolve()), f"Relocated link escapes SDK: {link}")
    stdlib = lib / ("python" + VERSION)
    for name in ("encodings", "sqlite3", "json", "lzma.py", "lib-dynload"):
        require((stdlib / name).exists(), "Missing Python standard-library component: " + name)
    for mod in ("_sqlite3", "_lzma", "zlib"):
        require(any((stdlib / "lib-dynload").glob(mod + ".*.so")), "Missing native module: " + mod)
    check_extension_duplicates(stdlib / "lib-dynload")
    print("Pinned Python device framework and standard library staged.")


def package(app):
    staged = STAGE / "iphoneos"
    fw = staged / "Python.framework"
    require(fw.is_dir(), "Stage the pinned SDK first")
    require((app / "Info.plist").is_file(), "Missing app")
    frameworks = app / "Frameworks"
    frameworks.mkdir(exist_ok=True)
    require(not (frameworks / fw.name).exists(), "Python framework already exists")
    shutil.copytree(fw, frameworks / fw.name, symlinks=True)
    headers = frameworks / fw.name / "Headers"
    if headers.is_symlink():
        headers.unlink()
    elif headers.exists():
        shutil.rmtree(headers)
    modules = frameworks / fw.name / "Modules"
    if modules.is_symlink():
        modules.unlink()
    elif modules.exists():
        shutil.rmtree(modules)
    lib = app / "python/lib"
    require(not lib.exists(), "Python standard library already exists")
    shutil.copytree(staged / "lib", lib, symlinks=True)
    stdlib = lib / ("python" + VERSION)
    dyn = stdlib / "lib-dynload"
    app_id = plistlib.loads((app / "Info.plist").read_bytes())["CFBundleIdentifier"]
    # AppleFrameworkLoader resolves .fwork relative to the app bundle.
    modules = check_extension_duplicates(dyn, frameworks)
    for so in modules:
        relative = so.relative_to(dyn)
        module = ".".join(relative.parts[:-1] + (so.name.split(".")[0],))
        name = "Python-" + module
        folder = frameworks / (name + ".framework")
        require(not folder.exists(), "Duplicate module framework: " + name)
        folder.mkdir()
        executable = folder / name
        shutil.move(so, executable)
        run("xcrun", "lipo", executable, "-verify_arch", "arm64")
        info = {"CFBundleExecutable": name, "CFBundleIdentifier": app_id + ".python." + module.replace("_", "-"),
                "CFBundleName": name, "CFBundlePackageType": "FMWK", "CFBundleVersion": "1",
                "CFBundleShortVersionString": VERSION, "CFBundleSupportedPlatforms": ["iPhoneOS"]}
        (folder / "Info.plist").write_bytes(plistlib.dumps(info))
        marker = so.with_suffix(".fwork")
        marker.write_text(str(executable.relative_to(app)) + "\n", encoding="utf-8")
        (folder / (name + ".origin")).write_text(str(marker.relative_to(app)) + "\n", encoding="utf-8")
        privacy = so.parent / (so.name.split(".")[0] + ".xcprivacy")
        if privacy.is_file():
            shutil.move(privacy, folder / "PrivacyInfo.xcprivacy")
    for mod in ("_sqlite3", "_lzma", "zlib"):
        markers = list(dyn.glob(mod + ".*.fwork"))
        require(len(markers) == 1, "Missing framework marker: " + mod)
        require((app / markers[0].read_text().strip()).is_file(), "Broken marker: " + mod)
    require(not list(dyn.rglob("*.so")), "Unconverted Python modules")
    # Do not sign: the existing workflow produces an unsigned IPA for personal signing.
    # Report actual linkage for inspection, without claiming runtime execution.
    for name in ("Python.framework/Python", "Python-_sqlite3.framework/Python-_sqlite3",
                 "Python-_lzma.framework/Python-_lzma", "Python-zlib.framework/Python-zlib"):
        run("xcrun", "otool", "-L", frameworks / name)
    print("Python packaged; extension markers and ARM64 slices checked. Runtime test still required.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("stage").add_argument("archive", type=pathlib.Path)
    sub.add_parser("package").add_argument("app", type=pathlib.Path)
    args = parser.parse_args()
    if args.command == "stage":
        stage(args.archive.resolve())
    else:
        package(args.app.resolve())
