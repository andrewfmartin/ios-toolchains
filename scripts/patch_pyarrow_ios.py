#!/usr/bin/env python3
"""Patch pinned PyArrow source: one complete Arrow runtime; explicit dylib links."""
import pathlib

SOURCE_SHA256 = "93affcbd8a343e98dc19e9ec8fe17271ebf8fe98102d8b7454175074409f8b72"

def replace_once(text, old, new):
    if text.count(old)!=1:
        raise RuntimeError("Unexpected source anchor: "+old)
    return text.replace(old,new)

def patch_cmakelists(text):
    text=replace_once(text, "if(DEFINED ENV{MACOSX_DEPLOYMENT_TARGET})", """if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
  set(CMAKE_OSX_DEPLOYMENT_TARGET "16.0")
elseif(DEFINED ENV{MACOSX_DEPLOYMENT_TARGET})""")
    # Use NumPy headers without inheriting Python3::Module's Darwin link options.
    text=replace_once(text, "target_link_libraries(arrow_python PUBLIC Python3::NumPy)", """if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
  get_target_property(_module_options Python3::Module INTERFACE_LINK_OPTIONS)
  get_target_property(_numpy_links Python3::NumPy INTERFACE_LINK_LIBRARIES)
  message(STATUS "Python module options: ${_module_options}, NumPy links: ${_numpy_links}")
  target_include_directories(arrow_python PUBLIC ${Python3_INCLUDE_DIRS} ${NUMPY_INCLUDE_DIRS})
  target_link_libraries(arrow_python PRIVATE "${Python3_LIBRARY}")
else()
  target_link_libraries(arrow_python PUBLIC Python3::NumPy)
endif()""")
    start=text.index("set_target_properties(arrow_python PROPERTIES VERSION")
    version=text[start:text.index("install(TARGETS arrow_python",start)]
    text=replace_once(text,version,'if(NOT CMAKE_SYSTEM_NAME STREQUAL "iOS")\n'+version+'endif()\n')
    text += r"""
if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
  if(NOT CMAKE_GENERATOR STREQUAL "Ninja")
    message(FATAL_ERROR "The iOS command gate requires Ninja")
  endif()
  get_filename_component(_framework "${Python3_LIBRARY}" DIRECTORY)
  get_filename_component(_root "${_framework}" DIRECTORY)
  add_custom_target(verify_ios_links ALL
    COMMAND "${Python3_EXECUTABLE}" "$ENV{BLI_GATE}" "${CMAKE_MAKE_PROGRAM}"
      "$ENV{BLI_PYTHON_TARGET}" "$ENV{BLI_ARROW_PREFIX}" "${_root}" "$ENV{BLI_REPORT}"
    VERBATIM)
  foreach(t arrow_python ${CYTHON_EXTENSIONS})
    add_dependencies(${t} verify_ios_links)
    if("$ENV{BLI_CONFIGURE_ONLY}" STREQUAL "true")
      set_property(TARGET ${t} PROPERTY EXCLUDE_FROM_ALL TRUE)
    endif()
  endforeach()
endif()
"""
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
