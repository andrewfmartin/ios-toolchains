#!/usr/bin/env python3
"""Read-only inventory of resource files in preserved wheelhouse."""
import pathlib,zipfile,io,json,hashlib,sys,sqlite3,tempfile
root=pathlib.Path(sys.argv[1]);report={};errors=[]
for sdk in ("iphoneos","iphonesimulator"):
    resources=[]; found=set()
    with zipfile.ZipFile(root/("scientific-python-"+sdk+".zip")) as outer:
        for wheel in outer.namelist():
            if not wheel.endswith(".whl"):continue
            with zipfile.ZipFile(io.BytesIO(outer.read(wheel))) as z:
                for p in z.namelist():
                    leaf=p.rsplit("/",1)[-1]
                    if not (leaf=="proj.db" or p.endswith((".tif",".gsb",".gtx",".csv",".json",".wkt",".xml"))):continue
                    b=z.read(p);entry={"wheel":wheel,"path":p,"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}
                    if leaf=="proj.db":
                        found.add(wheel)
                        with tempfile.TemporaryDirectory() as t:
                            f=pathlib.Path(t)/"proj.db";f.write_bytes(b)
                            try:
                                with sqlite3.connect(f.as_uri()+"?mode=ro",uri=True) as db:
                                    entry["integrity"]=db.execute("pragma quick_check").fetchone()[0]
                                    entry["metadata"]=db.execute("select key,value from metadata").fetchall()
                                    if entry["integrity"]!="ok":errors.append(sdk+":"+p+": corrupt database")
                            except sqlite3.Error as e:errors.append(sdk+":"+p+":"+str(e))
                    resources.append(entry)
    report[sdk]={"resources":resources,"proj_db_wheels":sorted(found)}
    if not found:errors.append(sdk+": no proj.db in wheelhouse; external provider required")
pathlib.Path(sys.argv[2]).write_text(json.dumps({"targets":report,"errors":errors,"scope":"resource inventory and database integrity; runtime search paths not proven"},indent=2))
print("\n".join(errors));sys.exit(bool(errors))
