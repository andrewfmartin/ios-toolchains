#!/usr/bin/env python3
"""Adapt only the unsupported external-command intrinsic to Apple iOS."""
import pathlib
import sys

p = pathlib.Path(sys.argv[1])
s = p.read_text()

def replace(old, new):
    global s
    if s.count(old) != 1:
        raise RuntimeError("Pinned execute.cpp anchor changed: " + old[:80])
    s = s.replace(old, new)

replace("#include <limits>\n", "#include <limits>\n#ifdef __APPLE__\n#include <TargetConditionals.h>\n#endif\n")
replace("  if (wait) {\n    // either wait", """#if defined(__APPLE__) && TARGET_OS_IOS
  // iOS has no supported external command interpreter.
  if (!cmdstat) {
    terminator.Crash("External command execution is not supported on iOS.");
  } else {
    StoreIntToDescriptor(cmdstat, NO_SUPPORT_ERR, terminator);
    CheckAndCopyCharsToDescriptor(cmdmsg,
        "External command execution is not supported on iOS.");
  }
#else
  if (wait) {
    // either wait""")
replace("  // Deallocate memory if EnsureNullTerminated", "#endif // iOS command execution\n  // Deallocate memory if EnsureNullTerminated")
p.write_text(s)
print("Applied iOS-specific standard command-execution capability error")
