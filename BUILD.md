# Build and validate

Use GitHub Actions > Build liblzma > Run workflow (main). Standard macos-26 runner; DEVELOPER_DIR explicitly selects Xcode 26.4.1. Verify runner image availability; fail rather than silently switch versions. Local equivalent on macOS: DEVELOPER_DIR=/Applications/Xcode_26.4.1.app/Contents/Developer bash scripts/build-liblzma.sh

Recipe verifies the published release SHA-256, builds a macOS host smoke test, builds iOS and iOS Simulator arm64 static slices, cross-links the smoke test, and creates liblzma.xcframework. The host test covers raw LZMA1, raw LZMA2 and XZ buffer round trips. Cross-linking does not run the test on iOS; actual simulator/device execution must be added in the consumer. Download the artifact ZIP from the run summary. Verify hashes and review licenses before linking. Add XCFramework as a static dependency (Do Not Embed); expose CLZMA module or C bridge.

No signing secrets or private code belong here. No workflow runs automatically on pushes. Artifact retention 14 days. A missing Xcode or failed test must stop the build. No release artifact is claimed until CI succeeds.
