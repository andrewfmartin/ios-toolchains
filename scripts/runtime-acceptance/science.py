#!/usr/bin/env python3
"""Runtime acceptance fixture. Execute inside the actual target Python, not host Python."""
import sys, tempfile, pathlib, json, traceback, os
results={}
def check(name,fn):
    try: fn();results[name]={"passed":True}
    except Exception: results[name]={"passed":False,"error":traceback.format_exc()}
def numeric():
    import numpy as np
    from scipy import linalg,fft,sparse,integrate
    a=np.array([[4.,1.],[1.,3.]])
    b=np.array([1.,2.])
    assert np.dtype(np.intp).itemsize == 8
    assert np.allclose(a@linalg.solve(a,b),b)
    lu, piv, x, info = linalg.lapack.dgesv(a.copy(), b.copy())
    assert info == 0 and piv.dtype.itemsize == 4 and np.allclose(a@x,b)
    assert np.allclose(fft.ifft(fft.fft(b)),b)
    assert np.allclose(sparse.csr_matrix(a)@b,a@b)
    assert abs(integrate.quad(lambda x:x*x,0,1)[0]-1/3)<1e-10
def storage():
    import numpy as np,h5py,netCDF4
    assert h5py.version.hdf5_version == netCDF4.__hdf5libversion__
    with tempfile.TemporaryDirectory() as t:
        p=pathlib.Path(t)/"sample.nc"
        with netCDF4.Dataset(p,"w",format="NETCDF4") as f:
            f.createDimension("x",100)
            f.createVariable("values","i4",("x",),zlib=True)[:]=np.arange(100)
        with h5py.File(p,"r") as f:
            assert f["values"].compression == "gzip"
            assert np.array_equal(f["values"][:],np.arange(100))
        assert not f.id.valid
        for _ in range(5):
            with netCDF4.Dataset(p) as f: assert int(f["values"][:].sum())==4950
def geo():
    os.environ["PROJ_NETWORK"]="OFF"
    from pyproj import Transformer, network, datadir
    network.set_network_enabled(False)
    assert not network.is_network_enabled()
    db = (pathlib.Path(datadir.get_data_dir())/"proj.db").resolve(strict=True)
    print("Local PROJ database", db, "executable", sys.executable, flush=True)
    assert db.is_file() and db.is_relative_to(pathlib.Path(sys.executable).resolve().parent)
    from shapely.geometry import Point
    from osgeo import ogr,osr,gdal
    osr.SetPROJEnableNetwork(False)
    osr.SetPROJSearchPaths([str(db.parent)])
    assert not osr.GetPROJEnableNetwork()
    x,y=Transformer.from_crs(4326,3857,always_xy=True).transform(10,20)
    assert abs(x-1113194.9079)<1 and abs(y-2273030.927)<1
    assert Point(0,0).buffer(2).contains(Point(1,0))
    a=osr.SpatialReference();assert a.ImportFromEPSG(4326)==0
    b=osr.SpatialReference();assert b.ImportFromEPSG(3857)==0
    a.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    b.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    gx,gy,*_=osr.CoordinateTransformation(a,b).TransformPoint(10,20)
    assert abs(gx-x)<1 and abs(gy-y)<1
    ds=gdal.GetDriverByName("MEM").Create("",2,2,1,gdal.GDT_Byte)
    assert ds is not None
    ds.Close()
    assert ogr.CreateGeometryFromWkt("POINT (1 2)").GetX()==1
def arrow():
    import pyarrow as pa,pyarrow.compute as pc,pyarrow.parquet as pq
    with tempfile.TemporaryDirectory() as t:
        p=pathlib.Path(t)/"data.parquet";a=pa.table({"x":list(range(100))})
        pq.write_table(a,p);assert pq.read_table(p).equals(a)
        assert pc.sum(a["x"]).as_py()==4950
def main():
    if not __debug__: raise SystemExit("Assertions must be enabled")
    if sys.platform!="ios" or sys.version_info[:3]!=(3,15,3): raise SystemExit("Requires actual target CPython 3.15.3")
    for name,fn in [("numeric",numeric),("storage",storage),("geo_offline",geo),("arrow",arrow)]:check(name,fn)
    print(json.dumps(results,indent=2));return int(not all(x["passed"] for x in results.values()))
if __name__=="__main__":sys.exit(main())
