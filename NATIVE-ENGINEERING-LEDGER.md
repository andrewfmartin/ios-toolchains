# Native integration engineering ledger

## Current decision, 2026-12-15

**Hold application build and release.** No physical-device acceptance, signed
framework-closure result or trusted runtime promotion is recorded. Earlier
entries below are historical. The [run register](docs/native-run-register.json)
records exact public source commits, conclusions, artifact IDs and SHA-256
digests as returned by Actions. A successful dispatch or inventory proves
only that step. Temporary Actions outputs may expire.

| Gate | Evidence | Scope and remaining work |
|---|---|---|
| GetMac projection | [49673503459](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49673503459) at 58db4db, Xcode 26.4.1 | Linked device and arm64 simulator. Four simulator offline axis checks returned 1113194.9079327, 2273030.9269877. Python consumers and GDAL still require rebinding. |
| GetMac storage | [49674140757](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49674140757) at b1712d0, Xcode 26.4.1 | Both slices linked one libstorage. HDF5 1.14.6 threadsafe=0, NetCDF 4.9.3, 64 serialized simulator readbacks. BLI_SHARED_STORAGE requires the extracted evidence root. Consumer audit and wheel rebuild remain mandatory. |
| GetMac query | [49675709100](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49675709100) at ec45b50, Xcode 26.4.1 | Strict links and host/simulator acceptance passed including 5000 rows, pre-cancellation and caps. Typed SELECT only. Live interrupt race, device, signed host pending. |
| Arrow 26 | Preserved runs 49371537551 and 49384589171, IDs 16800202714 and 16809450484 | Permanent release pins and original commits in scripts/stage-arrow26-repairs.py. Both reused. |
| PyArrow 26.0.1 | [Generated commands](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49467338948), [strict wheels](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49467624991), [ordinal audit](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49468369844) | Two ARM64 slices at iOS 16.0, 11 modules and one runtime per slice. Replacement artifact 16846120412. The old wheelhouse still contains superseded binaries. |
| DuckDB v2.0.0 | [Normal and force load](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49464395047) failed. [Adapter](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49466773809) passed | Register core_functions by descriptor before open. Device, simulator and macOS strict links. macOS and simulator ran the 5050 aggregate of absolute values, repeat opens, error paths and recovery. External access, autoload and autoinstall off. |
| CPython 3.15.3 | [Simulator](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49467811699) | Six calls in one interpreter, native math and zlib imports, stream capture, exceptions, exit code, trace interruption and recovery. Tests a standalone binary. Embedded application session lifecycle remains separate. |
| System provider verification | [Historical report](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49468184625) | 209 findings per slice in nine PyArrow modules. Every one now binds to @rpath/libarrow_python.dylib and appears in its 11,084 exports per slice. Complete Apple stub/reexport and final bundle path validation still required. |
| Scientific ownership | [Both slices](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49468845822) failed | 263 images per target reference Python. Duplicate sampled static definitions include dgemm_ in 11, H5open in 10, GDALOpen in 8, proj_create in 16 and GEOS_init_r in 10. OpenMP ownership unproven. Avoid concurrent HDF5/NetCDF access until shared ownership and serialization are verified. |
| Provider interchange | [Linux tests](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49468168172) | Require exact dependency version/ABI/digest and interruption/recovery coverage. Reject authorization fields. Runtime trust must be supplied separately. |
| Orchestration | [Linux kickoff](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49468166687) | Skipped two active and four unchanged lanes. Dispatched changed historical reconciliation. New failure suppression leaves unchanged failures blocked. |

### Root causes and reproducibility

The PyArrow sdist uses scikit-build-core. Its macOS fallback replaced the
deployment value with 12.0. Python3::NumPy propagated Python3::Module's
Darwin dynamic lookup option. Use NumPy's include directories and the exact
target framework binary. Reject conflicting flags in the generated commands.
The first gate rejected the correct absolute framework path. Its successor
checks the selected binary path. The initial Python simulator job lacked the
common encodings package. Merging the common and simulator stdlib resolved it.

Use the [single kickoff](https://github.com/andrewfmartin/ios-toolchains/actions/workflows/public-verification-kickoff.yml)
for changed inputs. These prefilled invocations are for future changes only.
The [advanced workflow](https://github.com/andrewfmartin/ios-toolchains/actions/workflows/scientific-python-advanced.yml)
defaults to configuration only. Never promote its configuration outputs.

```sh
gh workflow run public-verification-kickoff.yml -R andrewfmartin/ios-toolchains --ref main -f apple_probes=false
gh workflow run scientific-python-advanced.yml -R andrewfmartin/ios-toolchains --ref main -f package=pyarrow -f configure_only=true
```

### Wheelhouse candidate and dependencies

[Linux assembly 49470062528](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49470062528)
verified a digest-pinned base and exact replacement. Only PyArrow changed.
There were 35 packages on each target, zero inventory errors. Retain the
original releases. Candidate [16845948636](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49470062528/artifacts/16845948636)
expires 2027-03-15. The wheel build artifact expires 2027-01-14. Neither
is a permanent release. The UIs and consumers must enforce the actual Mach-O
minimum of iOS 16, including when the wheel filename reports iOS 13.

| Candidate file | SHA-256 |
|---|---|
| closure.json | 994b9d508c9abc5cba139e89076f7f6093e720314cbcebd98f5791e8e37eeefa |
| scientific-python-iphoneos.zip | 8a2182aa504d37f062178ccf6dfe471b8fb28e2031b8a9130c495306d47f8fa8 |
| scientific-python-iphonesimulator.zip | 0e8cc368a6b53ce83ef3d1c94b0d5055c93704ba3a35d24ded43f24926e18434 |
| PyArrow device wheel | 2d5d8270d1b2e696d900a9cb89db08e545d7ef29e387769c304466710043494e |
| PyArrow simulator wheel | 8ecf2e7f8bd8b9be39ca248f164463a3c6fa27ced1b1922446c979ac4531727d |

### Interchange and operational limits

The version-one metadata validator can additionally verify an externally
trusted envelope digest, repository, revision, target and artifact root.
All trust inputs must be provided together. It checks dependency order,
exact ABI pins and descriptor-based streaming SHA-256 with an explicit
per-artifact cap. Even a successful check returns authorization=false.
Handlers must remain owned through native return. Task cancellation alone
cannot certify a safe recovery. No trusted runtime or release authorization
has been issued.

The simulator import probe mapped 159 legacy Darwin suffixes in temporary
storage after checking Mach-O metadata and initializers. The actual
CPython 3.15.3 simulator suffix is .cpython-315-iphonesimulator.so. Signed
extension framework conversion and device suffix resolution still need tests.

### Runtime receipts

[Science simulator run 49469824099](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49469824099)
failed overall. Two iterations each passed on the ARM64 iOS 26.4.1 simulator
for Parquet write/read and compute sum, NumPy and SciPy linear solve,
LP64 LAPACK pivots, FFT, sparse and numerical integration, compressed NetCDF4
creation, gzip HDF5 independent readback and repeated NetCDF4 reopen.
Each group ran in a separate process. No simultaneous execution or static
runtime uniqueness is inferred. The first harness lacked UIKit. The
successful group results use UIKit and the actual executable path.

[Spatial run 49470605526](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49470605526)
used the bundled proj.db and disabled networking. GDAL 3.11.4 returned
(1113194.9079, 2273030.9270) for longitude 10, latitude 20. The PROJ 9.6.2
pipeline exposed by pyproj retained an axis swap despite always_xy=True
and returned (2226389.8159, 1118889.9749). Do not accept that contract.

[Final Linux kickoff](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49470724335)
skipped ten unchanged successes and recorded the unchanged scientific
ownership failure without re-running it. The earlier SDK rebuild kickoff
was retired. The [stricter binary check](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49470357843)
rechecked the two retained wheels and all 418 symbols on Linux after the
verifier was changed to reject runtime aliases.

### Node provider

[Linux framework audit](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49469044416)
verified native-node artifact 15162493605 from demrom/a-shell run 45903338008,
revision 2959536a14f3701782673ca8cfba42592bec8b43, SHA-256
2767ae6daa8e78e71b07258e3603574bbcb277fef622b9b78d43f02b091dc350.
Both ARM64 slices identify 26.12.1, link ios_system and export Node, npm
and npx entry points. The simulator uses pinned ios_system 2c560334eccad52b557e61977f6457fa886eb8e5,
archive SHA-256 bac0689c792901cbf410899162c06ab22a950b032adfb5f94b5c3ab6a661e883.

[Node simulator 49470432165](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49470432165)
passed version and JS identity checks, asynchronous output, concurrent
environment isolation, pipe readiness before return, interruption status
130 and the following command returning 42. Two earlier runs had readiness
and stream binding failures. The successful harness binds thread-local
streams on each invocation and restores them before closing files.
The pinned ios_kill returned ESRCH after dispatching the custom handler.
Use actual native return as the completion signal. Repeat cancellation races,
worker replacement, revocation and device tests remain open.

[Explicit axis fixture 49471293879](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49471293879)
confirmed offline OGC:CRS84 longitude/latitude, EPSG:4326 native latitude/longitude
and GDAL traditional GIS order agreed for (10,20), (-73,41), (115,-33).
Inverse transforms recovered each pair. GEOS containment, GDAL MEM raster
creation and OGR geometry checks ran successfully. The final independent
always_xy assertion failed. The helper project_lon_lat uses explicit CRS84
for this specific WGS84 to Web Mercator conversion. General axis normalization
remains a release blocker.

## Earlier checkpoints

Updated 2026-12-14 20:49 UTC. Evidence is scoped; a link pass is not runtime acceptance. Do not rebuild preserved SDKs without a demonstrated defect. Release tags target main; source SHAs belong in provenance.

| Priority | Work item | State / evidence | Next gate |
|---|---|---|---|
| P0 | Device Arrow | Preserved and verified twice, release science-arrow26-repair-iphoneos-49371537551-r1 | Reuse exact ZIP, never rebuild unnecessarily |
| P0 | Simulator Arrow | Run 49384589171 preflight passed, repair queued at last check | Strict link, preserve release |
| P0 | DuckDB | Run 49387803524 all three ARM64 links passed; host fixture exit 3; earlier job cancelled | Raw API/config/adapter diagnostics, then iOS runtime |
| P0 | PyArrow | Corrected both-target build blocked | Source preflight, shared Arrow provider, import and IO |
| P0 | Python routing | Private candidate 8fa22e630d165991fcc528b7ae666693ab58f883; no native acceptance | Canonical resolver, persistent lifecycle, worker registration, aliases, concurrency, cancellation |
| P0 | Node routing | JSC substitution removed in candidate, genuine provider unverified | Node identity, streams, shebang, cancellation |
| P0 | Terminal/Herdr | UTF8 and argv fixes candidate only | env -S, resolver parity, pane isolation, worker ownership |
| P0 | Dependency closure | Not yet implemented | Mach-O platform, ABI, symbols, rpaths, signatures, resources |
| P1 | NumPy/SciPy | Fortran run 49318620921; packaging 49329736377 passed | Preserve numerical backends, import and numerical tests |
| P1 | Unified wheelhouse | Assembly 49331186174 passed (35 packages) | Integrated imports, dependency graph, provenance |
| P1 | HDF5/NetCDF | Runtime closure unverified | Shared state and serialization |
| P1 | GDAL/PROJ/GEOS | Runtime closure unverified | ABI, exports, offline data resources |
| P1 | Lua/WASM/LLVM | Routing and integration not accepted | Provider identity, repeated execution, errors and cancellation |
| P0 | Device acceptance / IPA | HOLD | All required gates, large files, signed packaging and device tests |

Maintain this ledger at each workflow review. Record new run IDs and artifacts; never delete unresolved entries or mark a gate passed based solely on a build. This is an initial ledger, not an exhaustive audit of every historical run.

## 20:52 UTC parallel work
- Simulator Arrow repair now running (49384589171); DuckDB diagnostics queued (49389643019).
- Linux Mach-O inventory candidate and synthetic tests added. This is not dependency closure: archive members, fat slices, rpath resolution, symbols and signature verification remain open. No IPA gate cleared.

## 20:54 UTC evidence update
- Simulator Arrow repair run 49384589171: both jobs passed. Artifact 16809450484, SHA256 156bbb747664c1a0e35bf8685f5132cdc1325b28966269943dca5848c2180c1e. Permanent preservation pending; do not rebuild.
- Linux Mach-O inventory self-tests run 49390052181 passed. Scope remains inventory only.
- DuckDB diagnostics 49389643019 queued. PyArrow remains pending both-target preservation and source preflight.

## Wheelhouse reference audit
- P0: audit both preserved 35-package archives for RECORD integrity, exact installed path collisions, native reference candidates and metadata identity. Final framework layout, linker inputs, symbols, import execution and external providers remain outstanding. New Linux workflow wheelhouse-reference-audit.yml.

## 21:02 UTC
- Both Arrow permanent releases verified; simulator preservation run 49390986697. No rebuild.
- Wheelhouse audit 49391543013 passed with zero inventory errors; artifact 16807533958. Native reference candidates still require full resolution.
- Permanent Arrow release staging candidate pins both exact ZIP digests and provenance; advanced workflow defaults to PyArrow. Linux preflight and native builds pending.

## 21:05 UTC second pass
- PyArrow 49392172568 Linux preflight and macOS staging passed; binding build running.
- DuckDB diagnostics 49389643019 queued, no timeout confirmed.
- Second-pass native reference review added: exact install names, loader-relative paths, ambiguous and missing candidates. Final app provider resolution and SDK symbol checks still mandatory.

## 21:15 UTC public-only corrective pass
- PyArrow 49392172568 failed both targets on deprecated dynamic lookup with fatal warnings; candidate CMake platform rule override and explicit undefined error added. Effective command and deployment minimum still need verification.
- DuckDB 49393376515 raw/secure/adapter fail missing core_functions; added archive symbol/member evidence and independent SQL probes. No security relaxation or SDK rebuild.
- Private Actions and IPA remain on hold; public verification only.

## 21:18 UTC independent public work
- Added provider contracts workflow: enumerate extension suffixes, module name collisions, distinct system SDK dependencies and external provider consumers from pinned inventory.
- Independent work remains: actual CPython suffix and export verification, Apple SDK symbol resolution, static archive closure, scientific acceptance, routing/worker harnesses. No private runners authorized.

## 21:21 UTC full outstanding scope
- Public SDK provider verification candidate: pinned Python exports, actual wheel undefined symbols, SDK stub paths, dynamic lookup rejection, both slices.
- Public historical reconciliation candidate: paginated main workflow history and failure/cancellation inventory.
- System symbol/reexport closure, archive resolution, runtime routing, scientific acceptance and offline resource checks remain open. Do not promote on inventory alone.

## 21:24 UTC runtime fixture lane
- Added target-only scientific fixtures for numerical solve/FFT/sparse/integration, NetCDF-to-HDF5 readback, offline PROJ/GDAL transform and GEOS, Arrow Parquet roundtrip.
- Added target terminal alias, genuine Node, Lua and repeated invocation fixtures. Linux workflow validates syntax and rejects desktop science execution; actual target execution remains mandatory.
- Shared-state concurrency, backend selection, WASM/LLVM routing, cancellation, archive closure and full offline resource inventory remain open.

## 21:26 UTC workflow reconciliation
- PyArrow 49394888606 failed both targets: effective link still contains dynamic_lookup and explicit undefined error is also deprecated. Removed explicit error flag; dynamic lookup source remains unresolved. Do not rerun until effective configuration is fixed.
- Provider contracts 49396291673, historical reconciliation 49396270229, fixture validation 49396592741 and inventory tests 49396044503 passed their limited scopes. SDK provider 49396240300 and DuckDB 49394916177 queued.

## 21:28 UTC parallel lanes
- Offline resource audit candidate: exact preserved wheelhouse, per-resource SHA, proj.db SQLite quick_check and metadata; external resource gaps reported.
- DuckDB archive inventory candidate: exact preserved outer/inner SDK, all archive members and ARM64 symbols, core extension candidates; no rebuild or registration claim.
- SDK verification 49396240300 in progress; DuckDB diagnostics 49394916177 queued. Other outstanding routing/concurrency/closure work remains open.

## 2026-12-15 04:20 UTC
Public-only promotion preparation: add strict interchange metadata validation and negative fixtures, and historical SDK finding classification. No authorization emitted; no native provider promoted. SDK report 49396240300 retained; 418 findings require reconciliation. PyArrow configuration, DuckDB extension registration and actual simulator execution remain blocked/open. Preserve both Arrow repairs. No private runners or IPA.

Public parallel kickoff added: independent interchange, SDK reconciliation, Linux DuckDB archive definitions and two-target minimal Apple CMake rule probe. No Arrow rebuild, no private workflows. CMake probe is deliberately not a PyArrow build or proof of Python/Arrow closure; inspect generated commands before modifying production patch. Linux archive inventory is not extension registration proof.

Public parallel kickoff: five Linux lanes and optional Apple CMake matrix plus DuckDB diagnostics. Synthetic CMake probe is not PyArrow acceptance. No preserved SDK rebuild.

## 2026-12-15 04:29 UTC
Kickoff 49462720740 passed; isolated CMake device/simulator 49462750134 passed (minOS16 both, strict synthetic links). Interchange 49462730981, reconciliation 49462734645, historical 49462738676, fixtures 49462742675, contracts 49462746572 and Mach-O tests 49462650267 passed. DuckDB 49462754014 failed after SDK retrieval; archive inspection may have prevented runtime tests, not established. Capture stderr and continue diagnostics while preserving failure status. Apply post-language CMake rules and explicit target triples to PyArrow candidate; actual generated PyArrow commands still require verification before full build. No IPA or private runners.

## 2026-12-15 04:33 UTC
DuckDB Linux inventory 49463680669 passed, artifact 16843279750 sha256 e4cbf1ee2dd124fba9d2f50baa2521febbf5abd8df032b6a7323871a97bea4c8. Runtime 49463684758 failed, artifact 16844380605 sha256 9ebe3491c8f84e8f5dae53da209ba9a6e33c3fe3e155b2767d6e2407a6416a2d. v2.0.0 raw and secure basic arithmetic, range, count and max work; sum and abs unavailable core_functions. Raw loaded count zero; secure extension catalog query denied filesystem access as expected from security policy. Do not enable external extension loading. Reconcile archive definitions before deciding on rebuild. PyArrow source gate added, actual configure still outstanding.

04:35 UTC: PyArrow source gate 49464019730 and 49464090151 passed. DuckDB evidence 49464072964 passed: 27 core_functions matching defined-symbol lines per archive on all three targets. This does not prove complete extension implementation. Added host normal versus force-load comparison, no external access changes and no SDK rebuild. Actual PyArrow configure remains outstanding.

## 2026-12-15 14:00 UTC — preservation and consumer cleanup
Public Linux preservation run 49556430086 succeeded. All six native-evidence-<run>-r1 prereleases downloaded and verified after publication. PyArrow consumers (closure, replacement assembly, simulator staging, ownership) now retrieve exact permanent release ZIP instead of expiring artifact 16846120412; original SHA checks unchanged. Historical SDK audit and optional short-lived simulator stage still use Actions artifacts. No rebuild, private workflow or IPA. Consumer changes pending execution verification.

14:02 UTC: permanent PyArrow retrieval verified by 49557675230, artifact 16887132692 SHA256 c6c941893d23eab3f1b6c3fb3321c43184bacd7fd55997a819cf04ba1cd406fb; 209 findings per target resolved, 11084 exports each. Separate historical diagnostic preservation workflow added; failed runs remain failed and cannot authorize runtime. Pending execution.

14:14 UTC: diagnostic preservation run 49558303601 succeeded, all seven releases verified. Historical SDK reconciliation and Arrow closure now consume permanent diagnostic ZIP with unchanged SHA. Direct preserved wheelhouse Linux verification added, pending execution. No native rebuild or private runner.

14:24 UTC: direct preserved wheelhouse verification 49560749203 passed all outer/inner checksums, zero inventory errors; historical SDK reconciliation 49560768558 passed. Exact artifact receipts appended to native-run-register.json. No release authorization.

## Linux follow-up, 2026-12-15

**HOLD.** Public baseline ae081009d709c1da43472e24e07ca59ff8a95e0a.
The [run register](docs/native-run-register.json) appends 27 workflow runs
with full source revisions, run and workflow IDs, results and 27 diagnostic
artifact IDs and SHA-256 receipts. Each run link refers to its exact revision.
These Linux controls grant no execution authority. This pass used no Apple
runner, rebuilt no preserved SDK and produced no application package.

### What owns native state

[49574343260](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49574343260)
failed on both targets. Each contained 263 Mach-O images and 19 findings.
Comparable state and symbol visibility agreed across slices. Repeated named
writable or thread-local candidates included 15 OpenBLAS, 587 HDF5, 257 PROJ,
seven GEOS and one GDAL name. Local definitions are evidence of possible
independent state, not evidence of public exports. For example, H5E_ALIGNMENT_g
appeared in ten images. OpenMP ownership remains unproven. Preserve the existing
successful numerical artifacts. Check BLAS, Fortran and OpenMP together at
final integration.

[49584102607](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49584102607)
at 76ae65308812bc4af3609d23245ffa381db5a505 passed. Job 152683198435 checked
both preserved slices, outer and inner digests, 349 core, nine high-level and
97 NetCDF objects per target. Every one of 180 distinct NetCDF HDF5 references
maps to a unique strong provider. There are 3,931 strong HDF5 definitions and
nine tentative common data names. The two archives must be linked into one
owner. The existing h5py and netCDF4 consumers still duplicate state. HDF5
1.14.6 has deflate enabled and thread safety disabled. Serialize the entire
dependency across callers, including open, teardown and failure recovery.
NetCDF 4.9.3 has DAP, NCZarr, byte range and parallel access disabled.

Host job 152683199251 loaded one HDF5 1.10.10 and one NetCDF 4.9.2 library.
Four callers shared one mutex for 64 compressed NetCDF creations, HDF5 level
and data readbacks, missing variable errors, reopens and zero remaining file
objects. The host HDF5 library was thread-safe. This validates the serialized
control and cleanup protocol only. Apple linkage, provider identity and
execution remain separate requirements.

### Projection normalization and the database trap

- 49575179372 passed state parity. Its original 9.8.1 coordinate result is
  **withdrawn as target database evidence**. 49582322424 found that a fresh
  context could not resolve EPSG:4326. Reproduction showed the original main
  thread used its bundled 9.8.1 layout 1.6 database despite displaying the
  configured target path. A new thread had no database. [49582781006](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49582781006)
  passed by explicitly rejecting this mismatch for each archived database.
- 49575944933 reproduced the axis failure with pyproj 3.8.0 and PROJ 9.6.2
  statically linked into separate Linux extensions. Longitude 10 and latitude
  20 produced (2226389.82, 1118889.97). Directly relinking hidden static code
  did not publish the required C API. 49576724402 passed using one upstream
  shared Linux library. No coordinate swapping workaround was added.
- 49577932086 failed on an argument name and 49579241027 identified a missing
  experimental header. [49579985755](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49579985755)
  passed ARM64 freestanding compilation, platform and symbol checks for both
  preserved 216-member archives and all ten upstream Cython callers. The
  generated C facade has 286 PROJ and 21 geodesic entries. The 286 original
  PROJ definitions are private externals. The prefixed typed functions leave
  those original definitions intact. The candidate wheel builder checks a
  single shared image, Python and PROJ ordinals, suffixes, database digest
  and provider identity. It has not been linked with an Apple SDK.
- 49580320700 passed the Linux static-to-shared forwarding test. After the
  database discrepancy, [49582779661](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49582779661)
  job 152678493379 validated a single mapped libproj_shared.so and live PROJ
  9.6.2, database layout 1.5 and EPSG v12.013 on the main thread and four
  workers. Database SHA-256 was 8553ee5421a734e42c47f8e4265793ef9ac960df04d81cad56ba136de1602290.
  Normalized (10, 20) gave (1113194.9079327357, 2273030.9269876895) and
  inverted to (10, 20). Asymmetric inputs, native axis order, CRS84 and
  128 concurrent inverse and geodesic checks passed with networking disabled.
  The host experiment compiled Linux sources for a distinct linkage hypothesis.
  It did not rebuild an Apple archive. GDAL and pyogrio still need coordinated
  PROJ ownership, GEOS ABI checks and simultaneous target execution.

### Scheduling and strict linkage

[Plan 49581939378](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49581939378)
identified ten reusable results, one unchanged ownership failure and two
changed lanes. [Kickoff 49582285725](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49582285725)
dispatched only those two in parallel. The new database stress test exposed
the failure above. [Arrow closure 49582323684](https://github.com/andrewfmartin/ios-toolchains/actions/runs/49582323684)
verified the migration to permanent input archives. Each corrected wheel
exposed 11,084 Arrow runtime symbols and all 209 historical lookups per
target selected the canonical provider. This reconciles the 418 historical
references for the corrected wheels. It does not settle final application
rpaths, SDK reexports or unrelated dependency ownership.

For a read-only plan with exact inputs use
`gh workflow run public-verification-kickoff.yml -R andrewfmartin/ios-toolchains --ref main -f plan_only=true -f apple_probes=false`.
[Workflow](https://github.com/andrewfmartin/ios-toolchains/actions/workflows/public-verification-kickoff.yml?query=branch%3Amain).
The decision artifact distinguishes active, unchanged, pending and blocked
lanes. The storage audit now also runs on changes to its inputs.
Consolidate changed Apple probes later. Do not use a successful inventory,
Linux execution or an isolated simulator receipt to authorize release.
