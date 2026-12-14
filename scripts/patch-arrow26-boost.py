#!/usr/bin/env python3
"""Attach a narrow Boost.Locale patch to Arrow's checksum-pinned download."""
import pathlib
import sys
file=pathlib.Path(sys.argv[1])
patch=pathlib.Path(sys.argv[2]).resolve()
source=file.read_text()
old='URL_HASH "SHA256=${ARROW_BOOST_BUILD_SHA256_CHECKSUM}")'
new='URL_HASH "SHA256=${ARROW_BOOST_BUILD_SHA256_CHECKSUM}"\n                       PATCH_COMMAND "${CMAKE_COMMAND}" -P "'+str(patch)+'")'
if source.count(old)!=1 or not patch.is_file():
    raise RuntimeError("Unexpected pinned Arrow Boost declaration or missing patch")
file.write_text(source.replace(old,new))
print("Attached Boost.Locale source-group patch; original archive checksum retained")
