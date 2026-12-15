# Engineering contract

- Public repository: only generic open-source dependency build recipes, synthetic tests and artifacts. Never copy application code, private data, credentials or signing assets here.
- Target Xcode 26.4.x (currently 26.4.1), iOS arm64 and arm64 simulator. Minimum deployment target provisionally iOS 16.0; verify with consuming app before release.
- All engines must run offline inside a signed iOS app; no execution backend, JIT entitlement, subprocess or downloaded native code assumptions.
- Pin upstream releases and SHA-256; preserve upstream licenses; record tool versions and slice metadata. No unverified binary downloads.
- Implement one engine per workflow. Use manual dispatch, least privileges, standard runners and no release publishing by default.
- Test native behavior, cross-link each platform, verify actual device separately. Do not describe a recipe as a working device runtime before device tests.
- Keep outputs outside Git history. Do not commit generated SDKs or private information.

## Runner fallback
Follow [docs/APPLE-RUNNER-POLICY.md](docs/APPLE-RUNNER-POLICY.md). GetMac is an approved bounded alternative; all native verification gates remain mandatory.
