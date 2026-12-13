#!/usr/bin/env python3
"""Recheck pinned runtime archives; use the real exported embedding APIs."""
import hashlib, json, os, pathlib, plistlib, shutil, subprocess, sys, urllib.request
W,D,R = map(pathlib.Path,sys.argv[1:])
for p in (W,D,R): p.mkdir(parents=True,exist_ok=True)
def run(*args, **kw): subprocess.run([str(x) for x in args],check=True,**kw)
def fetch(url, sha, out):
    run("curl","--proto","=https","--proto-redir","=https","-fL","--retry","2",url,"-o",out)
    with out.open("rb") as f: actual=hashlib.file_digest(f,"sha256").hexdigest()
    if actual!=sha: raise RuntimeError(f"Checksum mismatch: {out}")
def verify(name, root_name, url, sha, source, host):
    work=W/name; work.mkdir()
    z=work/"upstream.zip"
    fetch(url,sha,z)
    run("ditto","-x","-k",z,work/"unpacked")
    matches=list((work/"unpacked").rglob(root_name+".xcframework"))
    if len(matches)!=1: raise ValueError(matches)
    root=matches[0]
    src=work/"smoke.cc"; src.write_text(source)
    entries=plistlib.loads((root/"Info.plist").read_bytes())["AvailableLibraries"]
    slices=[("iphoneos","ios",None,"arm64-apple-ios16.0"),("iphonesimulator","ios","simulator","arm64-apple-ios16.0-simulator")]
    if host: slices.insert(0,("macosx","macos",None,"arm64-apple-macos"))
    for sdk,platform,variant,target in slices:
        found=[x for x in entries if x["SupportedPlatform"]==platform and x.get("SupportedPlatformVariant")==variant and "arm64" in x["SupportedArchitectures"]]
        if len(found)!=1: raise ValueError((sdk,found))
        entry=found[0]; folder=root/entry["LibraryIdentifier"]; lib=folder/entry["LibraryPath"]
        if lib.suffix==".framework":
            info=plistlib.loads((lib/"Info.plist").read_bytes())
            binary=lib/info["CFBundleExecutable"]; headers=lib/"Headers"
            link=["-F"+str(folder),"-framework",lib.stem,"-Wl,-rpath,"+str(folder)]
        else:
            binary=lib; headers=folder/entry.get("HeadersPath","Headers")
            link=[str(lib)]
        run("xcrun","lipo",binary,"-verify_arch","arm64")
        root_sdk=subprocess.check_output(["xcrun","--sdk",sdk,"--show-sdk-path"],text=True).strip()
        output=work/(sdk+"-smoke")
        includes=["-I"+str(headers)]
        if name=="duckdb":
            h=list(folder.rglob("duckdb.h"))
            if not h: raise ValueError("Missing DuckDB C header")
            includes.append("-I"+str(h[0].parent))
        run("xcrun","--sdk",sdk,"clang++","-target",target,"-isysroot",root_sdk,src,*includes,*link,"-framework","Foundation","-framework","Security","-lc++","-o",output)
        run("xcrun","vtool","-show-build",output)
        if sdk=="macosx": run(output)
    dest=D/name; dest.mkdir()
    shutil.copy2(z,dest/"upstream.zip")
    if name=="duckdb":
        fetch("https://github.com/SwiftStream/Duck/releases/download/cduckdb-v2.0.0-r1/Cduckdb-apple-v2.0.0-r1-NOTICES.txt","60c427ada106e8ac0799f6db0181e1e6541148b09fababc817d89197eaa1e2f6",dest/"NOTICES.txt")
    (dest/"VALIDATION.txt").write_text(f"{name}: exact upstream SDK {sha}; device and simulator embedding API cross-link; "+("macOS query fixture executed." if host else "no Node runtime execution.")+" No private app or physical-device validation; upstream distribution notices and embedding lifecycle require review.\n")
    (dest/"provenance.json").write_text(json.dumps({"url":url,"sha256":sha},indent=2))
duck=r'''#include <cstdio>
#include <duckdb.h>
int main(){duckdb_database db;duckdb_connection c;duckdb_result r;if(duckdb_open(nullptr,&db)!=DuckDBSuccess)return 1;if(duckdb_connect(db,&c)!=DuckDBSuccess)return 2;if(duckdb_query(c,"SELECT 20 + 25",&r)!=DuckDBSuccess){fprintf(stderr,"DuckDB query error: %s\n",duckdb_result_error(&r));duckdb_destroy_result(&r);duckdb_disconnect(&c);duckdb_close(&db);return 3;}int ok=duckdb_value_int64(&r,0,0)==45;duckdb_destroy_result(&r);duckdb_disconnect(&c);duckdb_close(&db);return !ok;}'''
node=r'''namespace node { int Start(int argc, char** argv); }
int main(int argc,char**argv){return node::Start(argc,argv);}'''
errors=[]
for args in [
 ("duckdb","Cduckdb","https://github.com/SwiftStream/Duck/releases/download/cduckdb-v2.0.0-r1/Cduckdb-apple-v2.0.0-r1.xcframework.zip","b626ce714f0b693918ee8b504aa8c1136bd8e71312dc148abf5cff30ad1acf82",duck,True),
 ("node","NodeMobile","https://github.com/fogtape/nodejs-mobile/releases/download/v24.22.1-0/nodejs-mobile-ios-24.22.1-0.zip","3fa1b8fb0720768b01c2e0dae3a17e788476e8c1613a1d9a54e206793b45326e",node,False)]:
    if os.environ.get("SCIENCE_RUNTIME_ONLY") and args[0]!=os.environ["SCIENCE_RUNTIME_ONLY"]: continue
    try: verify(*args)
    except Exception as exc: errors.append(f"{args[0]}: {exc}")
if errors: raise SystemExit("\n".join(errors))
