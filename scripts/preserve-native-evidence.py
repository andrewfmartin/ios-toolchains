#!/usr/bin/env python3
"""Preserve exact successful Actions evidence, never authorize a release."""
import hashlib,json,os,pathlib,subprocess,tempfile,zipfile
ROOT=pathlib.Path(__file__).resolve().parents[1]
REPO="andrewfmartin/ios-toolchains"
def gh(*args,**kwargs):
    return subprocess.run(["gh",*args],check=True,**kwargs)
def api(path):
    return json.loads(gh("api",path,capture_output=True).stdout)
def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def main():
    require(os.environ.get("GITHUB_REPOSITORY")==REPO and os.environ.get("GITHUB_REF")=="refs/heads/main","public main only")
    for pin in json.loads((ROOT/"docs/preservation-pins.json").read_text()):
        run=api(f"repos/{REPO}/actions/runs/{pin['id']}")
        require(run["conclusion"]=="success" and run["head_sha"]==pin["revision"],"run mismatch")
        tag=f"native-evidence-{pin['id']}-r1"
        with tempfile.TemporaryDirectory() as tmp:
            root=pathlib.Path(tmp); assets=[]
            existing=subprocess.run(["gh","release","view",tag,"--repo",REPO],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode==0
            for a in pin["artifacts"]:
                p=root/f"{a['name']}-{a['id']}.zip"
                if existing:
                    gh("release","download",tag,"--repo",REPO,"--pattern",p.name,"--dir",str(root))
                else:
                    meta=api(f"repos/{REPO}/actions/artifacts/{a['id']}")
                    require(meta["digest"]==a["digest"] and meta["workflow_run"]["id"]==pin["id"] and not meta["expired"],"artifact metadata mismatch")
                    with p.open("wb") as out:gh("api",f"repos/{REPO}/actions/artifacts/{a['id']}/zip",stdout=out)
                require(digest(p)==a["digest"].removeprefix("sha256:"),"artifact digest mismatch")
                with zipfile.ZipFile(p) as z:
                    require(len(z.namelist())==len(set(z.namelist())) and z.testzip() is None,"ZIP integrity failure")
                assets.append(p)
            sums=root/"SHA256SUMS";sums.write_text("".join(f"{digest(p)}  {p.name}\n" for p in assets))
            receipt=root/"provenance.json";receipt.write_text(json.dumps({"scope":"Evidence preservation only; no runtime or release authorization",**pin},indent=2)+"\n")
            assets.extend([sums,receipt])
            if not existing:
                gh("release","create",tag,*map(str,assets),"--repo",REPO,"--target","main","--prerelease","--title",f"Native evidence {pin['id']}","--notes","Immutable candidate evidence only. Not an application release.")
            remote=root/"remote";remote.mkdir()
            for p in assets:
                gh("release","download",tag,"--repo",REPO,"--pattern",p.name,"--dir",str(remote))
                require(digest(remote/p.name)==digest(p),"remote mismatch")
            print("Verified",tag,flush=True)
if __name__=="__main__":main()
