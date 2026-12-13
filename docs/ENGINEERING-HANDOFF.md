# iOS toolchains — engineering handoff

Snapshot: 2026-12-13. This is the public, reusable SDK manufacturing roadmap, not an application integration guide. Recheck current HEAD, CI and release assets before starting work.

## Mission and scope

Manufacture genuine upstream native libraries, language runtimes and development SDKs for offline ARM64 iOS computation. Use conventional upstream names, portable APIs and reproducible source builds. The outputs must be reusable by independent consuming applications. Keep application source, private build configuration, credentials, signing identities, personal data and nonredistributable datasets out of this repository.

Use standard public GitHub-hosted runners where eligible; do not introduce paid services or private-repository dependencies. Prefer substantive tested changes over repeated isolated probes. Record exact failures and never claim a library is installed or usable on a physical device solely from CI success.

## Build contract

- Branch: `main`. Current runner: `macos-26`; Xcode 26.4.1 at `/Applications/Xcode_26.4.1.app/Contents/Developer`. Target arm64 iPhoneOS and arm64 iPhoneSimulator separately; iOS 16 minimum where compatible. Python device SDK is a separate target-specific package.
- Pin source versions, revisions, archive SHA256 and dependencies. Keep upstream licenses, patches, dependency manifests and required source/relinking materials. Audit LGPL and other redistribution obligations.
- Isolate host tooling from target compilers, include paths and pkg-config search paths. Prefer optimized Release static archives or suitable frameworks. Validate actual Mach-O platform and deployment target as well as architecture. Archive headers, target libraries, required runtime data, build instructions, manifest and notices.
- Test host functionality, device/simulator cross-link, simulator runtime where possible. Keep physical-device execution a separately documented acceptance gate. Never substitute stubs or desktop binaries.
- Preserve validated artifacts as versioned, checksum-pinned release assets rather than relying on expiring Actions artifacts. Reuse verified binaries; avoid rebuilding unrelated packages. Avoid duplicate symbols and conflicting transitive dependency versions.
- Manual dispatch: Actions → workflow → Run workflow → main. A rerun of an old job uses its original SHA; a new dispatch is necessary after a fix.

## Preserved baseline

[Native SDK release](https://github.com/andrewfmartin/ios-toolchains/releases/tag/native-sdk-2026-12-13):

| Artifact | Contents | SHA256 |
| --- | --- | --- |
| compression-suite-ios-arm64.zip | liblzma, libarchive, Zstandard, LZ4 | 488e86fa5591a18c13d27c74b665d36f49f7d4c01ef84535ab30f693b3adac4e |
| data-engines-ios-arm64.zip | libdeflate, PCRE2-8, xxHash, simdjson, nanoarrow static | 153a44b0d3c4c638a8f238ace51174211c41e8a0d652a36ad5cbaac837bc8963 |

Source runs 49063118969 and 49066513404. Host smoke tests and cross-link checks passed; physical-device validation belongs to consumers. System iconv/zlib are also available.

[CPython 3.15.3 SDK release](https://github.com/andrewfmartin/ios-toolchains/releases/tag/python-ios-3.15.3-r1), asset `python-ios-device-sdk.zip`, SHA256 `d983ddca2ffe674f1860704eeead0862270e59dbc07933e03e57e4b58582bbbf`. Public preparation run 49130243461; preservation run 49131492312. Contains inner device SDK ZIP, prepared generic test bundle and SHA256SUMS, 68 extension frameworks. Staging, package and embedding API cross-link verified. Use `scripts/stage-python-sdk.py` and preserve upstream device framework/stdlib selection; verify identical overlapping files, reject conflicts, exclude redundant libpython aliases, retain correct framework markers. Do not use ordinary desktop wheels or unsigned loose dylibs.

Node 24.22.1 and DuckDB iOS SDKs were previously reported verified; recheck original public logs and exact artifact identities before repackaging. Sources considered: https://github.com/fogtape/nodejs-mobile/releases/download/v24.22.1-0/nodejs-mobile-ios-24.22.1-0.zip and https://github.com/SwiftStream/Duck/releases/download/cduckdb-v2.0.0-r1/Cduckdb-apple-v2.0.0-r1.xcframework.zip .

## Immediate priority: GLib, then Microsoft Access

- [Compiler and iconv probe](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49152893688) succeeded; no need to repeat.
- [GLib build workflow](../.github/workflows/build-glib.yml) builds GLib 2.86.0 static Release libraries for both slices with Meson/Ninja, fallback PCRE2/libffi/zlib, desktop options disabled. Workflow blob 90e0e050ff8c925058449c60543ff2b5d59bce0a at snapshot.
- **Build succeeded:** [run 49155208798](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49155208798), commit 80a9faf9da040646cee4a4864720731018e6f6b6. [Artifact glib-ios-arm64](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49155208798/artifacts/16693243500), 38,382,300 bytes, reported digest sha256:6e5ef4615fc72ed463699acbb0f64ab8bc94c567c88bb464790e71dfaea7cf93, expires 2027-03-13. This is an Actions artifact, not a preserved release; confirm exact archive checksum before publication. Architecture checks only, not functional/device validation.
- Changes: 63b4226c94b6696591bb17b03dc138711be935a1 disabled PCRE2 fallback JIT; 5b57e520cd72ee3b1d352679a172381e03d5901d corrected Meson feature syntax to `-Dpcre2:jit=disabled`; 80a9faf9da040646cee4a4864720731018e6f6b6 disables HAVE_PIPE2 in generated config.h for portable pipe fallback. Record and test portability patch; seek upstream target-specific correction.

Next concrete tasks:

1. Audit the successful artifact's installed archives, headers, pkg-config metadata, transitive dependencies, licenses, architecture, platform and deployment target. Harden source/dependency pins. Resolve PCRE2/zlib duplication and libffi compatibility. Build a real GLib smoke fixture covering Unicode, hash tables, threads, memory and portable file/pipe I/O. Run host equivalents, cross-link both slices, run simulator if possible. Preserve verified SDK in a versioned release.
2. Build genuine upstream MDB Tools against full GLib, not its optional reduced compatibility layer. Upstream v1.0.1 build files were previously inspected; explicitly select and pin a suitable version. Configure Autotools target-only pkg-config, system iconv and cross compiler; omit unneeded desktop/ODBC tools as appropriate. Produce native libraries and callable entry points suitable for in-process use.
3. Test both real Jet MDB and ACE ACCDB fixtures with legally redistributable synthetic/upstream data: table listing, schema and row export, Unicode, NULL, numeric/date/text, binary and long fields. Document limits for complex/attachment fields, encryption/passwords and unsupported ACE versions. Verify read-only operation, bounded row streaming and lossless binary handling where applicable. Standard upstream command semantics for mdb-tables, mdb-schema, mdb-export and useful mdb-ver. Do not pretend SQLite reads Access.
4. Publish pinned MDB Tools SDK after host tests and cross-link; document how consumers can link and run the library without fork/exec. Record device testing separately.

## Scientific and runtime expansion

Read [SCIENTIFIC-SDK.md](SCIENTIFIC-SDK.md) for the existing acceptance checklist; this roadmap elaborates, not replaces, those gates.

| Phase | Deliverable |
| --- | --- |
| Numerical | NumPy with compatible Accelerate/OpenBLAS and LAPACK, then pandas. Test dtypes, linear algebra, mmap and large arrays. |
| Geospatial | GEOS → Shapely; PROJ with offline proj.db and selected licensed grids → PyProj; GeoPandas; GDAL and Pyogrio with deliberate driver selection. Test geometries, CRS and local file IO. |
| Scientific | SciPy requires real compatible Fortran/compiler/runtime plus BLAS/LAPACK or verified upstream iOS build. Test numerical results, not just imports. |
| Data formats | Apache Arrow/PyArrow and Parquet (nanoarrow alone is not PyArrow), HDF5/h5py, NetCDF/netCDF4, lxml/libxml2/libxslt. |
| Other packages | Pillow, Matplotlib, SymPy, Node/npm and DuckDB. |
| Developer tools | Evaluate Lua, WebAssembly interpreter, LLVM/Clang/LLD, AOT output and optional legitimately authorized JIT acceleration. |

Verify each Python package supports the exact CPython 3.15.3 ABI. If not, investigate a separately pinned compatible ABI; do not silently substitute or invalidate existing SDKs. Native modules need platform-compatible frameworks and appropriate signing by consumers. Provide conventional upstream imports. Pure Python/JS and native extensions require different installation mechanisms. No fake package installation, no assumption of general subprocess execution or ability to force JIT/code signing privileges. Keep JIT-independent execution viable; portable WASM and interpreted runtimes are legitimate fallbacks.

Design for bounded-memory streaming, disk-backed algorithms and large-file fixtures; measure artifact and installed payload sizes, split device/runtime assets from simulator/developer-only files. Do not remove required data merely to reduce size. Document limitations and reproducible verification commands.

## Next-session checklist

- [x] Nine baseline SDK libraries manufactured and preserved.
- [x] CPython device SDK prepared, packaging/cross-link checked and preserved.
- [x] GLib device/simulator static build passed and artifact uploaded.
- [ ] GLib dependency audit, functional smoke/cross-link checks and release preservation.
- [ ] MDB Tools build, Jet/ACE fixtures, release preservation.
- [ ] Scientific/geospatial/native language package releases and functional tests.
- [ ] Optional compiler/WASM/runtime infrastructure, with compatibility and license gates.

Do the next concrete engineering task from current repository state. Keep this document updated with evidence, run links, pinned versions, hashes and unresolved blockers. A plan or green compile is not a substitute for functional testing.
