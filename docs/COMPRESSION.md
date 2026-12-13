# Compression suite

Manual public CI workflow: Build compression suite. Uses Xcode 26.4.1, minimum iOS 16, arm64 device and simulator. Reuses liblzma 5.8.5 recipe to build dependencies for libarchive, then packages four individual static XCFrameworks: liblzma, libzstd, liblz4, libarchive. Link each once; link SDK zlib, bzip2 and iconv. Modules CLZMA, CZstd, CLZ4, CArchive. The dependency-coupled suite intentionally uses one manual workflow.

## Source pins

- libarchive 3.8.11: https://github.com/libarchive/libarchive/releases/expanded_assets/v3.8.11 — tar.gz SHA256 900fe9fc7237c2b04f090f3c3648de8fe597525771f5035016537ce2d667d12b
- Zstandard 1.5.7: https://github.com/facebook/zstd/releases/tag/v1.5.7 — tar.gz SHA256 eb33e51f49a15e023950cd7825ca74a4a2b43db8354825ac24fc1b7ee09e6fa3
- LZ4 1.11.1: https://github.com/lz4/lz4/releases/expanded_assets/v1.11.1 — tar.gz SHA256 683fed08a844ad012196381e40badf80c0bbe4962959761416d41c9e67d77ec7

Host tests exercise direct Zstd and LZ4, plus tar filters gzip, bzip2, XZ, LZ4 and Zstd, and ZIP and 7z round trips. Device and simulator cross-link the same tests but do not execute them. No support claim before successful CI and separate device validation.

First build excludes optional third-party crypto/XML/ACL/xattr support and disables external process filters. Do not claim encrypted archives, all RAR variants, or all archive methods. Consumers must register only native supported filters, implement bounded streaming and safe extraction, and keep private data out of CI. Static engine artifacts are not IPAs. No signing secrets required.
