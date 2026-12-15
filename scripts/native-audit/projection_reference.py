"""Exercise a pinned Linux binding against the target database. Never load target extension code."""
import hashlib
import io
import json
import math
import os
from pathlib import Path
import sqlite3
import tempfile
import sys
import warnings
import zipfile


def database():
    with zipfile.ZipFile("science.zip") as outer:
        name, = [n for n in outer.namelist() if Path(n).name.startswith("pyproj-3.8.0-") and n.endswith(".whl")]
        with zipfile.ZipFile(io.BytesIO(outer.read(name))) as wheel:
            data = wheel.read("pyproj/proj_dir/share/proj/proj.db")
    return data


KEYS = ("PROJ.VERSION", "DATABASE.LAYOUT.VERSION.MAJOR", "DATABASE.LAYOUT.VERSION.MINOR", "EPSG.VERSION")


def live_database(pyproj):
    return tuple(pyproj.database.get_database_metadata(k) for k in KEYS)


def require_context(pyproj, metadata):
    actual = live_database(pyproj)
    if actual != tuple(metadata[k] for k in KEYS) or pyproj.network.is_network_enabled():
        raise ValueError(f"wrong live PROJ context: {actual}")
    return actual


def incompatible_control(pyproj, folder, metadata):
    # A newer bundled binding retains its old main-thread database when a
    # lower layout is refused. The configured directory alone cannot prove use.
    from concurrent.futures import ThreadPoolExecutor
    if pyproj.proj_version_str != "9.8.1" or pyproj.__version__ != "3.8.0":
        raise ValueError("wrong negative control")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        pyproj.datadir.set_data_dir(str(folder))
        pyproj.network.set_network_enabled(False)
        with ThreadPoolExecutor(max_workers=1) as pool:
            fresh = pool.submit(live_database, pyproj).result()
        main = live_database(pyproj)
    print("Negative control, configured", pyproj.datadir.get_data_dir(), "main", main, "fresh", fresh)
    if (main != ("9.8.1", "1", "6", "v12.029") or fresh != (None,)*4 or
            not any("unable to set PROJ database path" in str(w.message) for w in caught)):
        raise ValueError("unexpected incompatible binding behavior")
    try:
        require_context(pyproj, metadata)
    except ValueError:
        print("Rejected incompatible live database. No transform accepted.")
        return
    raise ValueError("wrong database accepted")


def verify(Transformer):
    forward = Transformer.from_crs(4326, 3857, always_xy=True)
    inverse = Transformer.from_crs(3857, 4326, always_xy=True)
    crs84 = Transformer.from_crs("OGC:CRS84", 3857)
    authority = Transformer.from_crs(4326, 3857)
    print("normalized", forward.definition, "authority", authority.definition)
    for lon, lat in [(10., 20.), (-73., 41.), (115., -33.), (-159.3, -58.4)]:
        expected = 6378137 * math.radians(lon), 6378137 * math.asinh(math.tan(math.radians(lat)))
        actual = forward.transform(lon, lat, errcheck=True)
        alternate = crs84.transform(lon, lat, errcheck=True)
        native = authority.transform(lat, lon, errcheck=True)
        restored = inverse.transform(*actual, errcheck=True)
        print(lon, lat, actual, alternate, native, restored)
        if max(math.dist(expected, x) for x in (actual, alternate, native)) > 1e-5:
            raise ValueError("wrong axis or projection")
        if math.dist((lon, lat), restored) > 1e-8:
            raise ValueError("wrong inverse")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        data = database()
        if hashlib.sha256(data).hexdigest() != "8553ee5421a734e42c47f8e4265793ef9ac960df04d81cad56ba136de1602290":
            raise ValueError("unexpected target database")
        path = folder / "proj.db"
        path.write_bytes(data)
        with sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True) as db:
            metadata = dict(db.execute("select key, value from metadata"))
            if db.execute("pragma integrity_check").fetchone() != ("ok",):
                raise ValueError("database integrity")
        db.close()
        print("database", hashlib.sha256(data).hexdigest(), json.dumps(metadata, sort_keys=True))
        os.environ.update(PROJ_NETWORK="OFF", PROJ_LIB=name, PROJ_DATA=name, PROJ_USER_WRITABLE_DIRECTORY=name)
        import pyproj
        if sys.argv[1:] == ["--expect-rejection"]:
            incompatible_control(pyproj, folder, metadata)
            sys.exit(0)
        if sys.argv[1:]:
            raise ValueError("unknown arguments")
        warnings.filterwarnings("error", message=".*unable to set PROJ database path.*")
        pyproj.datadir.set_data_dir(name)
        pyproj.network.set_network_enabled(False)
        if pyproj.network.is_network_enabled() or Path(pyproj.datadir.get_data_dir()).resolve() != folder:
            raise ValueError("unexpected PROJ resource root or network")
        print("Linux host", pyproj.__version__, pyproj.proj_version_str, "target database", metadata.get("PROJ.VERSION"))
        if pyproj.__version__ != "3.8.0" or metadata.get("PROJ.VERSION") != "9.6.2":
            raise ValueError("unexpected binding or database version")
        if os.getenv("EXPECT_PROJ") and pyproj.proj_version_str != os.environ["EXPECT_PROJ"]:
            raise ValueError("Unexpected linked PROJ version")
        print("Active database", require_context(pyproj, metadata))
        verify(pyproj.Transformer)
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        ready = Barrier(4)

        def worker(index):
            ready.wait(timeout=20)
            require_context(pyproj, metadata)
            geod = pyproj.Geod(ellps="WGS84")
            for i in range(32):
                lon, lat = 5. + index, 20. + i
                point = pyproj.Transformer.from_crs(4326, 3857, always_xy=True).transform(lon, lat, errcheck=True)
                restored = pyproj.Transformer.from_crs(3857, 4326, always_xy=True).transform(*point, errcheck=True)
                _, _, distance = geod.inv(lon, 0, lon+1, 0)
                if math.dist((lon, lat), restored) > 1e-8 or abs(distance-111319.49079327357) > 1e-6:
                    raise ValueError("concurrent inverse or geodesic result")
                if pyproj.network.is_network_enabled():
                    raise ValueError("network enabled in worker")
            return index, require_context(pyproj, metadata)

        with ThreadPoolExecutor(max_workers=4) as pool:
            print("concurrent projection and geodesic checks", list(pool.map(worker, range(4))))
        if expected := os.getenv("EXPECTED_PROVIDER"):
            with open("/proc/self/maps", encoding="utf-8") as mappings:
                providers = {Path(line.split()[-1]).resolve() for line in mappings if "/libproj.so" in line or "/libproj_shared.so" in line}
            print("loaded PROJ providers", sorted(map(str, providers)))
            if providers != {Path(expected).resolve()}:
                raise ValueError("wrong or multiple PROJ providers")
        print("Offline reference passed on Linux only")
