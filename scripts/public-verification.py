"""Dispatch only public, read-only verification jobs with known inputs."""
import concurrent.futures
import json
import os
import subprocess
from pathlib import Path

LANES = {
    # The replacement wheelhouse is preserved. Verify the immutable bytes
    # directly and leave reassembly to an explicit change of provider pins.
    "verify-preserved-wheelhouse": ["scripts/native-audit/wheelhouse_inventory.py", "scripts/native-audit/macho_inventory.py"],
    "public-proj-archive": ["scripts/native-audit/"+p for p in (
        "darwin_archive.py", "proj_provider.py", "preflight_pyproj.sh", "pyproj_consumer.py", "macho_inventory.py", "arrow_closure.py")],
    "public-storage-closure": ["scripts/native-audit/"+p for p in (
        "storage_provider.py", "storage_control.c", "darwin_archive.py", "macho_inventory.py")],
    "public-science-analysis": ["scripts/native-audit/state_parity.py", "scripts/native-audit/projection_reference.py"],
    "public-node-provider": ["scripts/node-probe/inspect_sdk.py", "scripts/native-audit/arrow_closure.py", "scripts/native-audit/macho_inventory.py"],
    "public-science-ownership": ["scripts/native-audit/science_ownership.py", "scripts/native-audit/state_ownership.py", "scripts/native-audit/macho_inventory.py", "scripts/native-audit/arrow_closure.py"],
    "public-arrow-closure": ["scripts/verify-pyarrow-ios-linkage.py", "scripts/pyarrow_link_gate.py", "scripts/native-audit/arrow_closure.py", "scripts/native-audit/macho_inventory.py"],
    "public-interchange-contract": ["scripts/native-audit/*interchange*.py", "scripts/native-audit/reconcile_sdk.py"],
    "public-sdk-reconciliation": ["scripts/native-audit/reconcile_sdk.py"],
    "public-runtime-fixtures": ["scripts/runtime-acceptance"],
    "public-provider-contracts": ["scripts/native-audit/provider_contracts.py"],
    "public-duckdb-extension-evidence": ["scripts/native-audit/duckdb_extension_evidence.py"],
    "public-pyarrow-source-gate": ["scripts/patch_pyarrow_ios.py", "scripts/verify-pyarrow-source.py", "scripts/prepare-pyarrow-ios.py", "scripts/*pyarrow_link_gate.py"],
    "public-offline-resources": ["scripts/native-audit/offline_resources.py"],
}
APPLE = {
    "public-node-simulator": ["scripts/node-probe/session.m", "scripts/node-probe/simulator.sh"],
    "public-science-simulator": ["scripts/python-session/science.c", "scripts/python-session/simulator.sh", "scripts/runtime-acceptance/science.py",
                                 "scripts/stage-python-sdk.py", "scripts/native-audit/stage_science_probe.py", "scripts/native-audit/macho_inventory.py"],
    "duckdb-strict-link": ["scripts/duckdb-link"],
    "python-session-simulator": ["scripts/python-session/probe.c", "scripts/python-session/simulator.sh", "scripts/stage-python-sdk.py"],
}


def run(*args):
    return subprocess.check_output(args, text=True).strip()


def launch(item):
    lane, paths = item
    workflow = lane + ".yml"
    repo = os.environ["GITHUB_REPOSITORY"]
    runs = json.loads(run("gh", "run", "list", "--workflow", workflow, "--repo", repo,
                          "--branch", "main", "--limit", "100",
                          "--json", "status,headSha,conclusion,url,databaseId,displayTitle"))
    for r in runs:
        if r["status"] != "completed":
            return f"Active [{lane}]({r['url']})"
    # A cancelled manual attempt cannot invalidate an earlier receipt. The
    # implementation and all immutable pins must still be identical at HEAD.
    r = next((r for r in runs if r["conclusion"] in ("success", "failure")), None)
    if r:
        changed = run("git", "diff", "--name-only", r["headSha"], "HEAD", "--",
                      ".github/workflows/" + workflow, *paths)
        if not changed:
            if lane=="public-science-simulator" and r["displayTitle"].startswith("Spatial only"):
                return f"Partial spatial run [{lane}]({r['url']}). Full acceptance requires review."
            if r["conclusion"] == "failure":
                return f"Blocked on unchanged failure [{lane}]({r['url']})"
            return f"Unchanged verified inputs [{lane}]({r['url']})"
    if os.environ.get("PLAN_ONLY") == "true":
        return f"Pending [{lane}](https://github.com/{repo}/actions/workflows/{workflow})"
    if run("gh", "api", f"repos/{repo}/commits/main", "--jq", ".sha") != os.environ["GITHUB_SHA"]:
        raise RuntimeError("main advanced during dispatch")
    run("gh", "workflow", "run", workflow, "--repo", repo, "--ref", "main")
    return f"Dispatched [{lane}](https://github.com/{repo}/actions/workflows/{workflow})"


if __name__ == "__main__":
    if os.environ["GITHUB_REPOSITORY"] != "andrewfmartin/ios-toolchains" or os.environ["GITHUB_REF"] != "refs/heads/main":
        raise SystemExit("Only public main is supported")
    if os.environ["APPLE_PROBES"] == "true":
        LANES.update(APPLE)
    failed = False
    messages = []
    with concurrent.futures.ThreadPoolExecutor(5) as pool, Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
        pending = {pool.submit(launch, item): item[0] for item in LANES.items()}
        for future in concurrent.futures.as_completed(pending):
            try:
                message = future.result()
            except Exception as error:
                message = f"{pending[future]} failed: {error}"
                failed = True
            print(message)
            messages.append(message)
        for message in sorted(messages):
            print("- " + message, file=summary)
        if report := os.getenv("VERIFICATION_REPORT"):
            Path(report).write_text(json.dumps(dict(revision=os.environ["GITHUB_SHA"],
                planOnly=os.environ.get("PLAN_ONLY") == "true", decisions=sorted(messages)), indent=2))
    raise SystemExit(int(failed))
