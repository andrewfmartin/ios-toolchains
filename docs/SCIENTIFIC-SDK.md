# Scientific and Access SDK

Target: arm64 iOS device and simulator, Xcode 26.4.1, iOS 16 minimum. All execution offline. Public builds contain generic dependencies only.

## Acceptance gates

- GLib: native static build, Unicode, hash tables, threading and file I/O smoke tests.
- MDB Tools: real GLib, read-only Jet MDB and ACE ACCDB fixtures, schema and row export; document unsupported encryption and complex fields.
- GEOS and PROJ: native libraries, geometry and coordinate transformation tests, bundled offline PROJ database.
- CPython extensions: match the existing CPython 3.15.3 ABI exactly; use upstream packages and conventional import names. NumPy, pandas, Shapely and PyProj first; SciPy requires a verified Fortran toolchain or supported upstream iOS build. Do not substitute desktop wheels.
- Later: GDAL, Arrow/Parquet, HDF5, NetCDF and plotting.
- Pin source versions and hashes, retain license notices, cross-link both slices, run host fixtures, preserve verified artifacts in releases.
- Device execution is a separate acceptance gate. Never describe cross-linking as device testing.
- Keep the existing working app unchanged until dependencies are verified. No automatic private CI builds.

This is an implementation checklist, not a claim that the SDKs are built.
