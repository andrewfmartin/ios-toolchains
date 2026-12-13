# Architecture

This is a generic build-time SDK factory. Each engine has an independent recipe, immutable source pin, license bundle, headers/module map, static or signed-at-app-build framework, tests and checksums. Consumer projects link artifacts at build time; the installed app needs no GitHub access.

Artifact layout: dist/<engine>.xcframework, dist/licenses/, dist/build-info.txt, dist/SHA256SUMS. Device and simulator are distinct slices. Never use a macOS binary as an iOS library. Avoid duplicate symbols when linking multiple engines. Prefer static linking where supported. A C ABI is the default portable integration boundary.

Milestones: 1. liblzma; 2. libarchive, zstd, lz4; 3. Node 24 with JIT-less iOS embedding and npm compatibility tests; 4. LLVM/Clang/LLD plus WASI sysroot and interpreter; 5. CPython with static extension modules; 6. SQLite/DuckDB as needed. No promise of arbitrary native execution on stock iOS.

Large-file interfaces use 64-bit offsets and lengths, bounded reusable buffers, explicit memory limits, cancellation, backpressure, atomic output and structured errors. Raw LZMA1/2 require explicit filter properties; never infer them from extensions. Preserve original bytes. Synthetic fixtures only in public CI.
