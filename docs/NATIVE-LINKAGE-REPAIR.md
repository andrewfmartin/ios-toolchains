# Native linkage repair order (2026-12-14)

Do not dispatch a full application build to diagnose a known structural defect.
This change intentionally blocks the existing PyArrow Mac workflow on the
incompatible historical Arrow SDK. Preserve that artifact unchanged.

1. Propagate iOS deployment settings to Arrow's child CMake projects.
   Verify every object in each replacement archive (not merely the finished
   dylib). The original 114 failures must be eliminated.
2. Recover the four affected dependency families using their exact pinned
   source versions, build configurations and ABI. Prefer a small replacement
   archive over recompiling Arrow core; verify member coverage and exported
   symbols before reuse. Do not patch deployment metadata.
3. Repair PyArrow: one canonical Arrow runtime, no duplicated aliases;
   link every extension as an iOS dylib against its real providers with
   undefined-symbol errors. Recover all 202 missing symbol names from the
   preserved Arrow/Parquet/Dataset/Acero/Compute archives. Audit export visibility
   and strict link before marking the new wheel ready.
4. Audit shared state and ABI before merging HDF5/NetCDF and GDAL/GEOS/PROJ;
   isolate OpenBLAS and reference LAPACK symbols. Preserve existing Access
   PCRE2/system-zlib ownership.
5. Integrate persistent Python command execution and general wheel installation
   in the private app only after the appropriate runtime tests.
6. Verify actual Apple system SDK symbols, framework load paths, signing,
   and device execution. A green archive gate is not final link verification.

No new Apple-platform application compiler work in this repair track.
