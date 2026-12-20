"""Run the linked targets without imports, host files or unbounded memory."""
import math
import sys
import struct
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
    for op, fn in enumerate((math.sin, math.cos, math.exp, math.log, math.sqrt)):
        for x in (0.0, -0.0, 0.125, 1.0, 19.0, -2.5, 5e-324, 1e200, -1e200, math.inf, -math.inf, math.nan, 0.5):
            try:
                expected = fn(x)
            except ValueError:
                expected = -math.inf if op == 3 and x == 0 else math.nan
            except OverflowError:
                expected = math.inf
            for export in ("intrinsic_math", "cpp_math"):
                actual = f[export](s, op, x)
                if math.isnan(expected):
                    require(math.isnan(actual))
                elif expected == 0 or math.isinf(expected):
                    require(struct.pack("<d", actual) == struct.pack("<d", expected))
                else:
                    require(abs(actual-expected) <= 2*math.ulp(expected))
    print(f"wasm{width} Flang and C++ binary64 sin cos exp log sqrt passed")
    require([f["check"](s, n) for n in (-1, 0, 3, 4)] == [-1, 0, 42, -1])
    require([f["section"](s, n) for n in (0, 1, 0)] == [42, -20, 42])
    require([f["reduction"](s, n) for n in (0, 1, 2, 0)] == [38, -17, -17, 38])
    for scale in (1., 2.**600, 2.**-600, 0., -1.):
        require(f["section_norm"](s, scale, 0) == 5*abs(scale))
    require(f["section_norm"](s, 1., 1) == -1.)
    require(f["section_norm"](s, 1., 0) == 5.)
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
    for mismatch in (1, 0, 1, 0, 0):
        require(f["tile"](s, mismatch) == -mismatch)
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
    for mismatch in (3, 4):
        require(f["product"](s, 2) == 1)
        try:
            f["product"](s, mismatch)
        except w.Trap as exc:
            require(exc.trap_code == w.TrapCode.UNREACHABLE)
        else:
            raise RuntimeError("direct MATMUL shape mismatch accepted")
        s, f = instantiate(f"mixed{width}.wasm", width)
    require(f["product"](s, 2) == 1)
    high = 1 << (width - 2)
    require(f["pass"](s, high) == high + width // 8)
    require(all(f["powcheck"](s, n) == 1 for n in (0, -1, 3)))
    print(f"wasm{width} C/Fortran callbacks, explicit STAT allocation, allocatable assignment, derived tile deep copy, descriptor allocation, refusal, release, sections, matmul, reductions, size, rotation and runtime powers passed")

    s, f = instantiate(f"containers{width}.wasm", width)
    address = f["matrix_input"](s)
    matrix = f["matrix_text"]
    memory = f["memory"]
    for data, expected in [(b"1,2,3,4,5,6", 26), (b"1,2,3,4,5", -2),
                           (b"1,2,3,4,5,6,", -2), (b"1,2,3,4,5,6,7", -2),
                           (b"1,2,3,4,5,6x", -3), (b"4294967296,2,3,4,5,6", -3),
                           (b"4294967295,2,3,4,5,6", 8589934608)]:
        memory.write(s, data, address)
        require(matrix(s, len(data), 2, 3) == expected)
    for args in [(0, 1, 1), (65537, 1, 1), (1, -1, 2), (1, 1, 0), (1, 65, 64)]:
        require(matrix(s, *args) == -1)
    memory.write(s, b"11,22,33,44", address)
    require(matrix(s, 11, 2, 2) == 143)
    decimal = f["matrix_decimal"]
    for data, expected in [(b"-1.25,2e0,.5,-3", b"3.25"), (b"1,2,3", -2),
                           (b"1,2,3,4x", -3), (b"1,2,3,nan", -3), (b"1,2,3,-inf", -3),
                           (b"1,2,3,1e309", -3), (b"1,2,3,1e-999", -3),
                           (b"1e308,1e308,1e308,1e308", -5), (b"1.25,0,0,0", b"2.5")]:
        memory.write(s, data, address)
        size = decimal(s, len(data), 2, 2)
        if isinstance(expected, bytes):
            require(size == len(expected) and memory.read(s, address, address + size) == expected)
        else:
            require(size == expected and memory.read(s, address, address + len(data)) == data)
    for i in range(2):
        total = 5000050000 if width == 64 else 5000050000 % (1 << 32)
        require(f["transform"](s, 100000) == total)
        require(f["append"](s, 50000) == 50104)
        pages = memory.size(s)
        if i:
            require(pages == previous)
        previous = pages
    large = (1 << 32) + 1 if width == 64 else 1 << 30
    require(f["reserve"](s, large) == 0 and f["reserve"](s, 4096) == 1)
    try:
        f["transform"](s, large)
    except w.Trap as err:
        require(err.trap_code == w.TrapCode.UNREACHABLE)
    else:
        raise RuntimeError("oversized vector succeeded")
    s, f = instantiate(f"containers{width}.wasm", width)
    require(f["transform"](s, 3) == 6)
    print(f"wasm{width} C++ integer and decimal text to CFI reduction, vector, string, reuse, allocation refusal, abort and fresh instance passed")

    s, f = instantiate(f"formatted{width}.wasm", width)
    memory = f["memory"]
    base = f["record_address"](s)
    for value in (0, 45, -1, -(1 << 31), (1 << 31) - 1):
        require(f["format_number"](s, value, base) == 0)
        require(memory.read(s, base, base+11) == f"{value:11d}".encode())
        require(f["parse_number"](s, base, base+12) == 0)
        require(memory.read(s, base+12, base+16) == value.to_bytes(4, "little", signed=True))
    for data, status in [(b"    123ab45", 1001), (b" 2147483648", 1035),
                         (b"-2147483649", 1035), (b"         42", 0)]:
        memory.write(s, data, base)
        require(f["parse_number"](s, base, base+12) == status)
        require(memory.read(s, base+12, base+16) ==
                ((1 << 31) - 1 if status else 42).to_bytes(4, "little", signed=True))
    native = Path("native-real.bin").read_bytes()
    base = f["real_address"](s)
    values = (0., -0., 4.25, -1.125, 1./3., sys.float_info.min, 5e-324, sys.float_info.max)
    require(len(native) == 25*len(values))
    for i, x in enumerate(values):
        require(f["format_real"](s, x, base) == 0)
        require(memory.read(s, base, base+25) == native[25*i:25*(i+1)])
        require(f["parse_real"](s, base, base+32) == 0)
        require(memory.read(s, base+32, base+40) == struct.pack("<d", x))
    for x in (float("inf"), -float("inf"), float("nan")):
        require(f["format_real"](s, x, base) == -1)
        require(memory.read(s, base, base+25) == native[-25:])
    for data, status in [(b"abc", 1030), (b"NaN", -1), (b"1.0E+999", 1036), (b"1.25", 0)]:
        memory.write(s, data.rjust(25), base)
        require(f["parse_real"](s, base, base+32) == status)
        require(memory.read(s, base+32, base+40) ==
                struct.pack("<d", sys.float_info.max if status else 1.25))
    print(f"wasm{width} binary64 record bytes match native Flang, invalid and nonfinite recovery passed")
    if width == 32:
        try:
            f["oversized_record"](s)
        except w.Trap as err:
            require(err.trap_code == w.TrapCode.UNREACHABLE)
        else:
            raise RuntimeError("internal I/O length truncated")
        s, f = instantiate("formatted32.wasm", width)
        require(f["format_number"](s, 42, f["record_address"](s)) == 0)
    print(f"wasm{width} internal formatted integer I/O, IOSTAT, preserved output and recovery passed")
