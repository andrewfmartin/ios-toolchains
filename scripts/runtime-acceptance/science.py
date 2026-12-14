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
    assert np.allclose(a@linalg.solve(a,b),b)
    assert np.allclose(fft.ifft(fft.fft(b)),b)
    assert np.allclose(sparse.csr_matrix(a)@b,a@b)
    assert abs(integrate.quad(lambda x:x*x,0,1)[0]-1/3)<1e-10
def storage():
    import numpy as np,h5py,netCDF4
    with tempfile.TemporaryDirectory() as t:
        p=pathlib.Path(t)/"sample.nc"
        with netCDF4.Dataset(p,"w",format="NETCDF4") as f:
            f.createDimension("x",100)
            f.createVariable("values","i4",("x",),zlib=True)[:]=np.arange(100)
        with h5py.File(p,"r") as f: assert np.array_equal(f["values"][:],np.arange(100))
        for _ in range(5):
            with netCDF4.Dataset(p) as f: assert int(f["values"][:].sum())==4950
def geo():
    os.environ["PROJ_NETWORK"]="OFF"
    from pyproj import Transformer
    from shapely.geometry import Point
    from osgeo import ogr,osr,gdal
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
    assert ogr.CreateGeometryFromWkt("POINT (1 2)").GetX()==1
def arrow():
    import pyarrow as pa,pyarrow.compute as pc,pyarrow.parquet as pq
    with tempfile.TemporaryDirectory() as t:
        p=pathlib.Path(t)/"data.parquet";a=pa.table({"x":list(range(100))})
        pq.write_table(a,p);assert pq.read_table(p).equals(a)
        assert pc.sum(a["x"]).as_py()==4950
def main():
    if sys.platform!="ios" or sys.version_info[:3]!=(3,15,3): raise SystemExit("Requires actual target CPython 3.15.3")
    for name,fn in [("numeric",numeric),("storage",storage),("geo_offline",geo),("arrow",arrow)]:check(name,fn)
    print(json.dumps(results,indent=2));return int(not all(x["passed"] for x in results.values()))
if __name__=="__main__":sys.exit(main())
