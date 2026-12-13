# iOS Toolchains

Reusable native iOS build recipes and binary artifacts. This public repository contains only generic infrastructure, not application source, private datasets, signing credentials or business logic.

## First milestone

Build XZ Utils liblzma 5.8.5 as an XCFramework containing arm64 iPhone and arm64 iOS Simulator static libraries. All runtime processing is offline; GitHub Actions is used only to manufacture build-time dependencies.

Run the manually triggered **Build liblzma** workflow once the recipe is committed. Download its artifact after a successful run. This repository is not yet device-validated.

See `AGENTS.md`, `ARCHITECTURE.md`, `DEPENDENCIES.md` and `BUILD.md` for the implementation contract.

Original build scripts are MIT-licensed once LICENSE is added. Upstream components retain their own notices and terms.
