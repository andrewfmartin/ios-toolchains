"""Run the linked targets without imports, host files or unbounded memory."""
import sys
from pathlib import Path

import wasmtime as w


def require(ok):
    if not ok:
        raise RuntimeError("target contract failed")


def instantiate(name, bits):
    config = w.Config()
    config.wasm_memory64 = bits == 64
    config.consume_fuel = True
    engine = w.Engine(config)
    store = w.Store(engine)
    store.set_limits(memory_size=16 << 20)
    store.set_fuel(30_000_000)
    module = w.Module.from_file(engine, str(Path(sys.argv[1]) / name))
    require(not module.imports)
    exports = w.Instance(store, module, []).exports(store)
    require(exports["memory"].type(store).is_64 == (bits == 64))
    return store, exports


for width in (32, 64):
    s, f = instantiate(f"mixed{width}.wasm", width)
    require([f["check"](s, n) for n in (-1, 0, 3, 4)] == [-1, 0, 42, -1])
    require([f["section"](s, n) for n in (0, 1, 0)] == [42, -20, 42])
    require([f["reduction"](s, n) for n in (0, 1, 2, 0)] == [38, -17, -17, 38])
    require(f["masked"](s, 0) == 5)
    try:
        f["masked"](s, 1)
    except w.Trap as exc:
        require(exc.trap_code == w.TrapCode.UNREACHABLE)
    else:
        raise RuntimeError("nonconforming mask accepted")
    s, f = instantiate(f"mixed{width}.wasm", width)
    require(f["masked"](s, 0) == 5)
    require([f["owned"](s, n) for n in (0, 1, 2, 3, 4, 0)] == [13, -17, -17, -19, 13, 13])
    require(f["assignment"](s, 0) == 1)
    try:
        f["assignment"](s, 1)
    except w.Trap as exc:
        require(exc.trap_code == w.TrapCode.UNREACHABLE)
    else:
        raise RuntimeError("nonconforming destination accepted")
    s, f = instantiate(f"mixed{width}.wasm", width)
    require(f["assignment"](s, 0) == 1)
    pages = f["memory"].size(s)
    for n in range(32):
        require(f["assignment"](s, 0) == 1)
        require(f["owned"](s, n % 2 * 4) == 13)
    require(f["memory"].size(s) == pages)
    # A 16 MiB store must reject 64 MiB through STAT, and an extent
    # product that would wrap size_t must never become a tiny allocation.
    reserve = f["reserve_matrix"]
    require([reserve(s, n) for n in (-1, 0, 512, 1 << 22, 1 << (width-4), 1)] ==
            [-103, 0, 3072, -19, -19, 6])
    if width == 32:
        try:
            reserve(s, 1 << 32)
        except w.Trap as exc:
            require(exc.trap_code == w.TrapCode.UNREACHABLE)
        else:
            raise RuntimeError("out of range bound truncated")
        s, f = instantiate("mixed32.wasm", width)
        require(f["reserve_matrix"](s, 1) == 6)
    else:
        require(reserve(s, 1 << 32) == -19)
    require(f["product"](s, 0) == 1)
    try:
        f["product"](s, 1)
    except w.Trap as exc:
        require(exc.trap_code == w.TrapCode.UNREACHABLE)
    else:
        raise RuntimeError("nonconforming matrix dimensions accepted")
    s, f = instantiate(f"mixed{width}.wasm", width)
    require(f["product"](s, 0) == 1)
    high = 1 << (width - 2)
    require(f["pass"](s, high) == high + width // 8)
    require(all(f["powcheck"](s, n) == 1 for n in (0, -1, 3)))
    print(f"wasm{width} C/Fortran callbacks, explicit STAT allocation, allocatable assignment, descriptor allocation, refusal, release, sections, matmul, reductions, size, rotation and runtime powers passed")

s, f = instantiate("containers64.wasm", 64)
for i in range(2):
    require(f["transform"](s, 100000) == 5000050000)
    require(f["append"](s, 50000) == 50104)
    pages = f["memory"].size(s)
    if i:
        require(pages == previous)
    previous = pages
large = (1 << 32) + 1
require(f["reserve"](s, large) == 0 and f["reserve"](s, 4096) == 1)
try:
    f["transform"](s, large)
except w.Trap as err:
    require(err.trap_code == w.TrapCode.UNREACHABLE)
else:
    raise RuntimeError("oversized vector succeeded")
s, f = instantiate("containers64.wasm", 64)
require(f["transform"](s, 3) == 6)
print("memory64 vector, string, reuse, allocation refusal, abort and fresh instance passed")
