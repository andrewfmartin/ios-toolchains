#!/usr/bin/env python3
"""Preserve a successful, explicitly pinned Arrow repair ZIP as a prerelease.
No compilation, shipping promotion, or replacement of historical release assets.
"""
import argparse
import importlib.util
import json
import os
import pathlib
import subprocess
import tempfile
import zipfile

P = pathlib.Path
spec = importlib.util.spec_from_file_location("stage", P(__file__).with_name("stage-arrow26-repairs.py"))
stage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sdk", choices=("iphoneos", "iphonesimulator"))
    args = parser.parse_args()
    repo = os.environ["GITHUB_REPOSITORY"]
    sdk, platform, platform_name, env_tag = next(t for t in stage.TARGETS if t[0] == args.sdk)
    with tempfile.TemporaryDirectory() as tmp:
        folder = P(tmp)
        candidate, receipt = stage.fetch_candidate(repo, sdk, env_tag, folder)
        jobs = json.loads(stage.gh("api", f"repos/{repo}/actions/runs/{receipt['run_id']}/jobs"))
        stage.require({j["name"]: j["conclusion"] for j in jobs["jobs"]} == {"preflight": "success", "repair": "success"},
                      "Both repair jobs must be successful")
        original = folder / "arrow26-native-16709307668.zip"
        subprocess.run(["gh", "release", "download", "science-arrow26-49190344902-r1", "--repo", repo,
                        "--pattern", original.name, "--dir", str(folder)], check=True)
        stage.require(stage.file_sha(original) == stage.ORIGINAL, "Original Arrow digest mismatch")
        with zipfile.ZipFile(original) as z:
            old = z.read("dist-science/arrow26/" + sdk + "/lib/" + stage.LIB)
        _, details = stage.validate(old, candidate, sdk, platform, platform_name)
        asset = folder / f"arrow26-repair-{sdk}-success-{receipt['artifact_id']}.zip"
        candidate.rename(asset)
        digest = stage.file_sha(asset)
        stage.require(digest == receipt["sha256"], "Candidate changed after verification")
        sums = folder / "SHA256SUMS"
        sums.write_text(f"{digest}  {asset.name}\n")
        provenance = folder / "provenance.json"
        provenance.write_text(json.dumps({"scope": "Native strict linkage only; no PyArrow or runtime acceptance",
                                          "original_release_sha256": stage.ORIGINAL, "sdk": sdk,
                                          **receipt, **details}, indent=2) + "\n")
        tag = f"science-arrow26-repair-{sdk}-{receipt['run_id']}-r1"
        existing = subprocess.run(["gh", "release", "view", tag, "--repo", repo],
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if existing.returncode != 0:
            subprocess.run(["gh", "release", "create", tag, str(asset), str(sums), str(provenance),
                            "--repo", repo, "--target", receipt["head_sha"], "--prerelease",
                            "--title", f"Arrow 26 {sdk} strict-link repair evidence",
                            "--notes", f"Exact artifact {receipt['artifact_id']} from successful run {receipt['run_id']}. "
                                       "Native strict link only; PyArrow, app packaging, and runtime tests pending."], check=True)
        # Never overwrite an existing release. Verify remote bytes after creation or reuse.
        check = folder / "remote"
        check.mkdir()
        for expected in (asset, sums, provenance):
            subprocess.run(["gh", "release", "download", tag, "--repo", repo,
                            "--pattern", expected.name, "--dir", str(check)], check=True)
            stage.require(stage.file_sha(check / expected.name) == stage.file_sha(expected),
                          "Existing/published asset differs: " + expected.name)
        print(f"Verified preserved release {tag}: {asset.name} {digest}")


if __name__ == "__main__":
    main()
