#!/usr/bin/env python3
"""Propagate the actual iOS toolchain into pinned Arrow ExternalProject builds."""
import pathlib
import sys

ANCHOR="# if building with a toolchain file, pass that through"
INSERT=r'''# Betterlife: child CMake projects must not default to the current SDK's
# deployment version. Inherit the parent iOS platform, architecture and min OS.
if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
  if(NOT CMAKE_OSX_DEPLOYMENT_TARGET OR NOT CMAKE_OSX_ARCHITECTURES)
    message(FATAL_ERROR "Missing explicit iOS deployment target or architectures")
  endif()
  list(APPEND EP_COMMON_CMAKE_ARGS
       "-DCMAKE_SYSTEM_NAME=iOS"
       "-DCMAKE_SYSTEM_PROCESSOR=${CMAKE_SYSTEM_PROCESSOR}"
       "-DCMAKE_OSX_ARCHITECTURES=${CMAKE_OSX_ARCHITECTURES}"
       "-DCMAKE_OSX_DEPLOYMENT_TARGET=${CMAKE_OSX_DEPLOYMENT_TARGET}")
  if(CMAKE_C_COMPILER_TARGET)
    list(APPEND EP_COMMON_CMAKE_ARGS "-DCMAKE_C_COMPILER_TARGET=${CMAKE_C_COMPILER_TARGET}")
  endif()
  if(CMAKE_CXX_COMPILER_TARGET)
    list(APPEND EP_COMMON_CMAKE_ARGS "-DCMAKE_CXX_COMPILER_TARGET=${CMAKE_CXX_COMPILER_TARGET}")
  endif()
endif()

'''
def patch(source):
    if source.count(ANCHOR)!=1 or "Betterlife: child CMake projects" in source:
        raise RuntimeError("Unexpected or already patched Arrow ThirdpartyToolchain")
    return source.replace(ANCHOR,INSERT+ANCHOR)

if __name__=="__main__":
    p=pathlib.Path(sys.argv[1])
    p.write_text(patch(p.read_text()))
    print("Applied explicit iOS ExternalProject deployment inheritance")
