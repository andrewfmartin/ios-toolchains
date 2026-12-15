#!/usr/bin/env python3
"""Prepare target CMake arguments for the PyArrow build, not host libraries."""
import os,pathlib,subprocess,sys,sysconfig,re
sdk=os.environ["BLI_PYTHON_TARGET"]
if sdk not in ("iphoneos","iphonesimulator") or sys.platform!="ios" or sys.version_info[:2]!=(3,15):
    raise RuntimeError("Unexpected build environment")
slice_name="ios-arm64" if sdk=="iphoneos" else "ios-arm64_x86_64-simulator"
root=pathlib.Path.home()/"Library/Caches/cibuildwheel/python-3.15.3-iOS-XCframework/Python.xcframework"/slice_name
header=root/"include/python3.15"; lib=root/"Python.framework/Python"
if not lib.is_file() or not re.search(r'(?m)^\s*#\s*define\s+PY_VERSION\s+"3\.15\.3"',(header/"patchlevel.h").read_text()):
    raise RuntimeError("Incorrect target Python SDK")
subprocess.run(["xcrun","lipo",str(lib),"-verify_arch","arm64"],check=True)
sysroot=subprocess.check_output(["xcrun","--sdk",sdk,"--show-sdk-path"],text=True).strip()
prefix=pathlib.Path(os.environ["BLI_ARROW_PREFIX"])
numpy=os.environ["BLI_NUMPY_INCLUDE"]
if not (prefix/"include/arrow/api.h").is_file():
    raise RuntimeError("Verified target Arrow headers missing")
# Independently prove the installed headers compile for the selected slice.
target="arm64-apple-ios16.0"+("-simulator" if sdk=="iphonesimulator" else "")
subprocess.run(["xcrun","--sdk",sdk,"clang++","-target",target,"-isysroot",sysroot,"-std=c++20","-I"+str(prefix/"include"),"-x","c++","-fsyntax-only","-"],input="#include <arrow/api.h>\n#include <parquet/arrow/reader.h>\n",text=True,check=True)
print("Verified target Arrow and Parquet headers:",prefix/"include")
# Host executable is used only for code generation; headers and libraries
# are explicitly provided from the target SDKs.
vals={"CMAKE_SYSTEM_NAME":"iOS","CMAKE_SYSTEM_PROCESSOR":"arm64","CMAKE_C_COMPILER_TARGET":target,"CMAKE_CXX_COMPILER_TARGET":target,"CMAKE_OSX_ARCHITECTURES":"arm64","CMAKE_OSX_SYSROOT":sysroot,"CMAKE_OSX_DEPLOYMENT_TARGET":"16.0","CMAKE_PREFIX_PATH":str(prefix),"Python3_EXECUTABLE":sys.executable,"Python3_INCLUDE_DIR":str(header),"Python3_LIBRARY":str(lib),"Python3_NumPy_INCLUDE_DIR":numpy,"PYARROW_CPP_HOME":str(prefix),"CMAKE_FIND_ROOT_PATH":str(prefix)+";"+sysroot,"CMAKE_FIND_ROOT_PATH_MODE_LIBRARY":"ONLY","CMAKE_FIND_ROOT_PATH_MODE_INCLUDE":"ONLY","CMAKE_FIND_ROOT_PATH_MODE_PACKAGE":"ONLY","CMAKE_FIND_ROOT_PATH_MODE_PROGRAM":"NEVER","CMAKE_CXX_STANDARD":"20","CMAKE_SHARED_LINKER_FLAGS_INIT":"-F"+str(root)+" -framework Python -framework CoreFoundation","CMAKE_MODULE_LINKER_FLAGS_INIT":"-F"+str(root)+" -framework Python -framework CoreFoundation"}
for name,value in vals.items():
    if '"' in value or "\n" in value: raise RuntimeError("Unexpected CMake value")
path=pathlib.Path(os.environ["BLI_ARROW_TOOLCHAIN"])
path.write_text("\n".join('set('+name+' "'+value+'" CACHE STRING "iOS cross build" FORCE)' for name,value in vals.items())+"\n")
# CMake platform defaults can append dynamic_lookup after target options.
# Override the platform rule at the end of language initialization.
rules=path.with_suffix(".rules.cmake")
rules.write_text("""if(CMAKE_SYSTEM_NAME STREQUAL "iOS")
  set(CMAKE_C_CREATE_SHARED_LIBRARY_FORBIDDEN_FLAGS "")
  foreach(lang C CXX)
    set(CMAKE_SHARED_LIBRARY_CREATE_${lang}_FLAGS "-dynamiclib")
    set(CMAKE_SHARED_LIBRARY_LINK_${lang}_FLAGS "")
    set(CMAKE_SHARED_MODULE_CREATE_${lang}_FLAGS "-bundle")
    set(CMAKE_SHARED_MODULE_LINK_${lang}_FLAGS "")
  endforeach()
endif()
""")
with path.open("a") as f:
    f.write('set(CMAKE_USER_MAKE_RULES_OVERRIDE "'+str(rules)+'" CACHE FILEPATH "iOS strict rules" FORCE)\n')
print(path.read_text())
