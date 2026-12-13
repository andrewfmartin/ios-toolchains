# Round 4 recovery

Run 49171994939 passed 6/10 jobs. JPEG is already permanently preserved; GDAL, Pyogrio, PyProj, h5py passed both target wheel audits. Preserve those exact artifacts without rebuilding. The previous device-only Shapely wheel is separately preserved.

Remaining native build: Arrow/Parquet. Round 3 reached the target fixture link and reported CoreFoundation symbols from the vendored date library. Link the actual CoreFoundation framework for the fixture; retain the uncompressed Parquet scope and disclose the framework dependency.

Remaining wheel builds: Pandas, Shapely, netCDF4. Pandas and Shapely failed to find Meson after isolation changes; provide a verified explicit host Meson launcher and keep target NumPy headers. netCDF4 failed on pfnc_inq_vardimid; preserve its real upstream C helper implementation and give both private inline wrappers static linkage. No stubs or ignored undefined symbols. The package source must match the asserted patch sites.

No app build. Both-target binary audit is not runtime verification. SciPy, PyArrow, dependency closure, extension-framework packaging, licensing and actual device integration remain pending.