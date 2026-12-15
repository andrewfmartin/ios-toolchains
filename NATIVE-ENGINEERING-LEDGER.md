# Native integration engineering ledger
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
