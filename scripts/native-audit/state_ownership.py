"""Map native family definitions to Mach-O sections without treating local copies as exports."""
import collections
import re
import struct

from macho_inventory import inspect

# Restrict classification to recognisable API prefixes and runtime state names.
# No negative inference about a stripped image is valid.
FAMILIES = {
    "OpenBLAS": r"^(?:openblas_|blas_(?:cpu|thread|memory|server)|gotoblas|cblas_|[sdcz]gemm_)",
    "Fortran": r"^_Fortran",
    "OpenMP": r"^(?:omp_|__kmp|GOMP_|kmp_)",
    "HDF5": r"^H5[A-Za-z0-9_]",
    "NetCDF": r"^(?:nc_|NC_|NC4_|NCZ_)",
    "GDAL": r"^(?:GDAL|OGR|OSR|CPL)",
    "PROJ": r"^(?:proj_|pj_|_Z.*(?:5osgeo4proj|4proj[0-9]))",
    "GEOS": r"^(?:GEOS|_Z.*4geos[0-9])",
}
CLASSIFY = re.compile("|".join(f"(?P<{k}>{v})" for k, v in FAMILIES.items()))


def definitions(blob):
    if not inspect(blob):
        raise ValueError("not a supported Mach-O image")
    sections, tables = [], []
    at = 32
    for _ in range(struct.unpack_from("<I", blob, 16)[0]):
        cmd, size = struct.unpack_from("<II", blob, at)
        if cmd == 0x19:  # LC_SEGMENT_64
            if size < 72:
                raise ValueError("short segment")
            protection, count = struct.unpack_from("<II", blob, at+60)
            if 72 + count*80 != size:
                raise ValueError("invalid section count")
            for n in range(count):
                pos = at + 72 + n*80
                section, segment = [x.rstrip(b"\0").decode("ascii") for x in struct.unpack_from("<16s16s", blob, pos)]
                flags = struct.unpack_from("<I", blob, pos+64)[0]
                if flags & 0x80000400:
                    storage = "code"
                elif (flags & 0xff) in range(0x11, 0x16):
                    storage = "threadLocal"
                elif protection & 2 and not segment.endswith("_CONST") and section not in ("__const", "__got"):
                    storage = "writable"
                else:
                    storage = "other"
                sections.append((segment, section, storage))
        elif cmd == 2:
            if size != 24:
                raise ValueError("bad symbol command")
            tables.append(struct.unpack_from("<4I", blob, at+8))
        at += size
    if len(tables) != 1:
        raise ValueError("expected one symbol table")
    start, count, strings, length = tables[0]
    if start + count*16 > len(blob) or strings + length > len(blob):
        raise ValueError("invalid symbol ranges")
    for n in range(count):
        offset, kind, number, desc, _ = struct.unpack_from("<IBBHQ", blob, start+16*n)
        if kind & 0xe0 or (kind & 0xe) != 0xe:  # only N_SECT, excluding debug and imports
            continue
        if not 1 <= number <= len(sections) or not 0 < offset < length:
            raise ValueError("invalid definition")
        end = blob.index(0, strings+offset, strings+length)
        symbol = blob[strings+offset:end].decode().removeprefix("_")
        match = CLASSIFY.match(symbol)
        if match:
            segment, section, storage = sections[number-1]
            scope = "external" if kind & 1 and not kind & 0x10 else "local"
            yield match.lastgroup, symbol, storage, f"{segment},{section}", scope, bool(desc & 0x80)


class Ownership:
    def __init__(self):
        self.groups = collections.defaultdict(set)
        self.counts = collections.defaultdict(collections.Counter)
        self.bindings = collections.defaultdict(dict)

    def add(self, path, blob, bindings):
        for family, symbol, storage, section, scope, weak in definitions(blob):
            self.counts[family, path][storage] += 1
            if storage in ("writable", "threadLocal") or symbol in (
                    "proj_normalize_for_visualization", "proj_trans", "proj_context_create",
                    "H5is_library_threadsafe", "nc_open", "openblas_set_num_threads"):
                self.groups[family, symbol, storage].add((path, section, scope, weak))
        for symbol, library in bindings.items():
            if CLASSIFY.match(symbol.removeprefix("_")):
                self.bindings[path][symbol] = library

    def report(self):
        result = {}
        for family in FAMILIES:
            images = {path: dict(counts) for (f, path), counts in sorted(self.counts.items()) if f == family}
            state = []
            for (f, symbol, storage), entries in sorted(self.groups.items()):
                if f != family:
                    continue
                paths = {x[0] for x in entries}
                state.append(dict(symbol=symbol, storage=storage, imageCount=len(paths),
                                  definitions=[dict(path=p, section=s, scope=v, weak=w)
                                               for p, s, v, w in sorted(entries)]))
            duplicates = [s for s in state if s["imageCount"] > 1 and s["storage"] != "code"]
            top = sorted(duplicates, key=lambda s: (-s["imageCount"], s["symbol"]))[:6]
            print("Section audit", family, "images", len(images), "repeated state names", len(duplicates),
                  [(s["symbol"][:90], s["imageCount"]) for s in top])
            result[family] = dict(images=images, stateAndSelectedCode=state, repeatedStateNames=len(duplicates))
        return dict(families=result, imports=dict(self.bindings),
                    scope="Candidate state by section and name. Local symbols can represent distinct objects. "
                          "External nlist scope does not establish export trie visibility or safe reuse.")
