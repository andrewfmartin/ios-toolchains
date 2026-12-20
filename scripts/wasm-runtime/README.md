# LLVM 22.1.8 WebAssembly cross-target profile

On Debian trixie amd64 run `bash scripts/wasm-runtime/build.sh /new/output [offline-cache]`.
The optional cache contains the original filenames from packages.sha256.
Install the host dependencies listed in the workflow. The LLVM binaries
and source are version matched. Package hashes for LLVM were taken from
the trixie-22 amd64 Packages.gz with SHA256
51642701fc233016bbcea04e8d5145e28d989c428994af643d9116ce6ea21932.
See the pinned source archives and output sysroot/licenses for upstream terms.
LLVM components use Apache-2.0 WITH LLVM-exception.

This Linux experiment relinks the driver and three modified Flang translation
units against the pinned libraries. Use bin/flang -fc1 -triple wasm32-unknown-wasi
or wasm64-unknown-wasi with the extracted LLVM shared libraries on
LD_LIBRARY_PATH. The modules under include/flang are target specific.
The supported subset uses the default C ABI, scalar and complex values,
arrays and complex integer powers. The CFI size and stride fields follow the target index width.
libflang_rt.a includes the upstream non-owning CFI address, contiguity,
section, part selection and pointer routines. The execution check covers
address, contiguity, reversed sections and out-of-bounds rejection.
CFI_establish uses target-sized intrinsic kinds and rejects invalid and
overflowing extents before touching a descriptor. Optimized lowering and unoptimized Flang runtime calls
agree for double precision SUM, MINVAL and MAXVAL over contiguous and
negative-stride C-created descriptors. The profile links the upstream
total reductions, descriptor traversal and conformability checks.
A mismatched logical mask traps. Discard that instance and its memory.
Runtime fatal diagnostics trap without importing stderr or host services. The target modules include __fortran_type_info.

CFI_allocate and CFI_deallocate support trusted in-module, single-threaded
owners. Link libflang_rt.a before libc.a. Keep the original allocatable or
pointer descriptor alive and unmodified until release. Its address, shape,
type, stride, base, element length and upstream payload footer must match.
The profile refuses allocation over an existing base, copied or changed
descriptors at release, extent overflow and double release. Release each
owner before reusing its descriptor. This restriction excludes general
pointer reassociation and deallocation through aliases. The module owns
the allocation list and all linear memory. Never accept guest addresses
or use these checks as an isolation boundary.
No general derived-type, formatted I/O or complete
Fortran runtime support is claimed. Use strict wasm-ld diagnostics.
The memory64 compiler-rt copy replaces the comparison member to return
i32 as required by the backend. The original archive must fail this link.

The memory64 sysroot supplies a freestanding subset of wasi-libc, libc++
and libc++abi with bulk memory, allocation, strings and vectors. Use
-fno-exceptions -fno-rtti. Preview 1 host calls remain disabled for memory64.
The wasm32 libraries are upstream packages. To avoid the default C++ failure
handler's stdio dependencies on wasm32, link traps.o before libc++.
A fatal allocation failure traps and requires a new instance.
The host execution check uses Wasmtime with fuel and memory limits and no imports.
This is a cross-compilation profile only. No mobile engine is supplied.

The selected assignment entry point handles intrinsic real64 allocatable
assignment. The execution check copies a CFI source, reverses it in place,
resizes it from an overlapping section and writes a strided destination.
A nonconforming destination must trap. Discard the instance on failure.
Compiler-local allocatables use Flang's own allocation lifetime. They are
not CFI_allocate handles and cannot be released through the C owner list.

Explicit intrinsic allocation uses Flang's i64 bounds ABI on both widths.
Bounds that cannot fit the target descriptor trap before conversion.
An unrepresentable byte stride or exhausted store returns allocation status
19 with STAT present. The check includes zero extent, successful deallocation,
a product that would wrap size_t and reuse after refusal.

The real64 MATMUL entry point uses the upstream runtime. A 2x3 by 3x2
product must return all four column-major values. A nonconforming inner
dimension traps at the raw intrinsic boundary. Discard the instance on
failure, including fatal temporary allocation failure.

Both containers modules expose matrix_input() and matrix_text(length, rows,
cols). Write up to 65536 bytes to the returned in-module buffer before each
call. Supply exactly rows*cols comma-separated unsigned decimal uint32
values, at most 4096 in column-major order. The result is SUM + MAXVAL -
MINVAL through the runtime_matrix Fortran descriptor ABI. Negative results
indicate invalid dimensions or byte count (-1), cardinality or empty field
(-2), invalid or overflowing numeric input (-3), or descriptor failure (-4).
The interface assumes a trusted caller and serialized access. There is no
ambient I/O. The wasm32 traps object also instantiates libc++ byte strings
so using them does not pull in floating-point formatting and WASI fd imports.

The internal I/O selection supports signed integer(4) records with the I11
edit descriptor and IOSTAT. The two formatted modules use the upstream
Flang record, format and integer editing paths. Only internal formatted
input/output states are reachable. The pinned driver emits i64 lengths even
for wasm32. Out-of-range lengths trap before conversion. A handled input
error leaves the caller's integer unchanged. IOMSG, external units, general
formats, and list-directed statements are outside this selection. Unhandled
errors trap. Discard the instance after a trap. record_address returns the
module-owned 11-byte field, followed by one pad byte and a 32-bit integer.
Use only trusted callers, never arbitrary guest addresses.

The same internal modules support finite binary64 exchange with ES25.16E3.
real_address returns a 25-byte field and a double at offset 32. format_real
and parse_real preserve the destination on failure. Nonfinite values return
-1, other editing failures return Flang IOSTAT. The input grammar follows
Fortran formatted input, including implied decimal rules. The output carries
17 significant digits. Native and target checks compare exact records and
reconstructed bits, including signed zero and subnormal values. The pinned
decimal library and scalar TRANSFER are linked without host I/O. Floating
exception flags and nondefault rounding modes are outside the profile.

Link libflang_records.a before libflang_rt.a for the BIND(C) entry points.
The workflow retains the Linux driver, intrinsic modules, both target
sysroots, package pins, licenses and all six runnable modules. Authenticate
the artifact against the expected producer revision and archive digest
before extraction. In a fresh directory run
`bash scripts/wasm-runtime/check-profile.sh /extracted/profile` to check
the complete inventory and local package pins. Restore execute permission
on bin/flang after ZIP extraction. The driver still requires the pinned
Linux shared libraries, Clang and wasm-ld. Use the extracted sysroot via
--sysroot and select lib/wasm32-wasi or lib/wasm64-wasi explicitly.

For rank-two REAL(8) products the runtime archive also supplies the LLVM
22.1.8 entry point _FortranAMatmulDirectReal8Real8 in a separate object.
It requires writable, conforming result storage disjoint from both inputs.
The build rejects allocator references in that object. The raw runtime
traps on shape errors, so callers must check descriptors before entry.
Ordinary lowered MATMUL retains its allocating path.

The memory64 libc archive includes the pinned wasi-libc musl binary64
sin, cos, exp and log implementations and their reduction helpers. The
WebAssembly floating-point barrier header has no pointer-width dependency.
Both targets exercise these functions and hardware-lowered sqrt through
C++ and BIND(C) Fortran with signed zero, subnormals, large angles,
overflow, invalid domains and reuse. The finite comparison tolerance of
two host ulps applies to the executed inputs only.

The binary64 NORM2 runtime entry accepts an assumed-shape descriptor and
uses the upstream scaled accumulator. The C bridge exercises reversed
two-dimensional sections at scales of 2^600 and 2^-600, with nonfinite
padding outside the view. Invalid bounds return before entering Fortran.
The total reduction adds no allocator or host imports to the reduction
object. Dimension-specific array results are outside this selection.

The memory64 C++ archive includes LLVM 22.1.8 floating charconv and Ryu
with the matching LLVM libc support headers and wasi-libc character
classification. Both widths parse finite decimal fields with from_chars,
lend a rank-two matrix to the same Flang reduction and emit the result
with to_chars. matrix_decimal returns a positive byte count on success.
Malformed, out-of-range or nonfinite input and nonfinite reductions leave
the input bytes intact. The existing unsigned matrix_text ABI is unchanged.
