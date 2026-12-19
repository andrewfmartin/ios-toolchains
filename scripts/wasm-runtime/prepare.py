"""Adapt only pointer limits and numeric constants for import-free memory64."""
from pathlib import Path

root = Path("sysroot/include/wasm64-wasi")
limits = root / "bits/stdint.h"
lines = limits.read_text().splitlines()
replacements = {
    "INTPTR_MIN": "(-1L - __INTPTR_MAX__)", "INTPTR_MAX": "__INTPTR_MAX__",
    "UINTPTR_MAX": "__UINTPTR_MAX__", "PTRDIFF_MIN": "(-1L - __PTRDIFF_MAX__)",
    "PTRDIFF_MAX": "__PTRDIFF_MAX__", "SIZE_MAX": "__SIZE_MAX__",
}
for i, line in enumerate(lines):
    if line.startswith("#define ") and line.split()[1] in replacements:
        name = line.split()[1]
        lines[i] = f"#define {name} {replacements.pop(name)}"
if replacements:
    raise ValueError("missing pointer limits")
limits.write_text("\n".join(lines) + "\n")

# Do not change the Preview 1 pointer ABI or remove its width assertions.
# Only these three standard headers need the ABI-independent integer values.
api = (root / "wasi/api.h").read_text().splitlines()
for header, count in [("__errno_values.h", 76), ("__header_time.h", 1), ("__seek.h", 3)]:
    path = root / header
    text = path.read_text()
    constants = [line for line in api if line.startswith("#define __WASI_")
                 and line.split()[1] in text.split()]
    if len(constants) != count or text.count("#include <wasi/api.h>") != 1:
        raise ValueError(header)
    path.write_text(text.replace("#include <wasi/api.h>", "#include <stdint.h>\n" + "\n".join(constants)))

# Retain cloudlibc's errno consistency checks. errno.h now provides the constants.
src = Path("libc-bottom-half/cloudlibc/src/libc/errno/errno.c")
Path("cloud-errno.c").write_text(src.read_text().replace("#include <wasi/api.h>\n", ""))
src = Path("dlmalloc/src/dlmalloc.c")
old = "#define ABORT __builtin_unreachable()"
if src.read_text().count(old) != 1:
    raise ValueError("allocator trap")
src.write_text(src.read_text().replace(old, "#define ABORT __builtin_trap()"))
