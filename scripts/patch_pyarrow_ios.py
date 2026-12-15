#!/usr/bin/env python3
"""Patch pinned PyArrow source: one complete Arrow runtime; explicit dylib links."""
import pathlib

def replace_once(text, old, new):
    if text.count(old)!=1:
        raise RuntimeError("Unexpected source anchor: "+old)
    return text.replace(old,new)

def patch_cmakelists(text):
    # Apply after project/language initialization, at the actual target scope.
    old="  target_link_libraries(arrow_python PRIVATE ${PYARROW_CPP_LINK_LIBS})"
    new=r'''  if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
    foreach(_bli_lang C CXX)
      set(CMAKE_SHARED_LIBRARY_CREATE_${_bli_lang}_FLAGS "-dynamiclib")
      set(CMAKE_SHARED_LIBRARY_LINK_${_bli_lang}_FLAGS "")
      set(CMAKE_SHARED_MODULE_CREATE_${_bli_lang}_FLAGS "-bundle")
      set(CMAKE_SHARED_MODULE_LINK_${_bli_lang}_FLAGS "")
    endforeach()
    # Force-load the complete static implementation once. Ordinary archive
    # extraction omits definitions needed by separately loaded Cython modules.
    set(_bli_arrow_prefix "$ENV{BLI_ARROW_PREFIX}")
    foreach(_bli_lib arrow arrow_compute arrow_acero arrow_dataset parquet arrow_bundled_dependencies)
      set(_bli_archive "${_bli_arrow_prefix}/lib/lib${_bli_lib}.a")
      if(NOT EXISTS "${_bli_archive}")
        message(FATAL_ERROR "Missing audited target archive: ${_bli_archive}")
      endif()
      target_link_options(arrow_python PRIVATE "LINKER:-force_load,${_bli_archive}")
    endforeach()
    target_include_directories(arrow_python PUBLIC "${_bli_arrow_prefix}/include")
    target_link_options(arrow_python PRIVATE "LINKER:-fatal_warnings")
    target_link_libraries(arrow_python PRIVATE "-framework CoreFoundation" "-lm")
  else()
    target_link_libraries(arrow_python PRIVATE ${PYARROW_CPP_LINK_LIBS})
  endif()'''
    text=replace_once(text,old,new)
    text=replace_once(text, """if(ARROW_BUILD_SHARED)
  target_link_libraries(arrow_python PUBLIC ${PYARROW_CPP_LINK_LIBS})""", """if(CMAKE_SYSTEM_NAME STREQUAL "iOS" AND ARROW_BUILD_SHARED)
  message(FATAL_ERROR "iOS PyArrow requires the audited static Arrow SDK")
endif()
if(ARROW_BUILD_SHARED)
  target_link_libraries(arrow_python PUBLIC ${PYARROW_CPP_LINK_LIBS})""")
    old="  target_link_libraries(${module_name} PRIVATE ${LINK_LIBS})"
    return replace_once(text,old,old+r'''
  if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
    target_link_options(${module_name} PRIVATE "LINKER:-fatal_warnings")
  endif()''')

def patch_module(text):
    old=r'''  python3_add_library(${name} MODULE ${ARGN})
  set_target_properties(${name} PROPERTIES SUFFIX ${_EXT_SUFFIX})'''
    new=r'''  if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
    add_library(${name} SHARED ${ARGN})
    set_target_properties(${name} PROPERTIES PREFIX "" SUFFIX "${_EXT_SUFFIX}")
    target_include_directories(${name} PRIVATE ${Python3_INCLUDE_DIRS})
    if(NOT EXISTS "${Python3_LIBRARY}")
      message(FATAL_ERROR "Missing explicitly selected target Python library")
    endif()
    target_link_libraries(${name} PRIVATE "${Python3_LIBRARY}")
  else()
    python3_add_library(${name} MODULE ${ARGN})
    set_target_properties(${name} PROPERTIES SUFFIX ${_EXT_SUFFIX})
  endif()'''
    return replace_once(text,old,new)

def patch_source(root):
    root=pathlib.Path(root)
    main=root/"CMakeLists.txt"
    candidates=list(root.rglob("FindPython3Alt.cmake"))
    if len(candidates)!=1:
        raise RuntimeError("Expected one pinned FindPython3Alt.cmake: "+str(candidates))
    module=candidates[0]
    updated=patch_cmakelists(main.read_text())
    updated_module=patch_module(module.read_text())
    main.write_text(updated)
    module.write_text(updated_module)
    print("Patched iOS PyArrow for strict shared-runtime linkage")
