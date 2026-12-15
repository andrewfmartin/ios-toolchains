"""Bounds-checked ARM64 iOS 16 relocatable archive inspection."""


def members(data):
    """Read the BSD extended names used in the two pinned Darwin archives."""
    if not data.startswith(b"!<arch>\n"):
        raise ValueError("not a regular archive")
    pos = 8
    while pos < len(data):
        h = data[pos:pos+60]
        if len(h) != 60 or h[58:] != b"`\n":
            raise ValueError("invalid member header")
        size = int(h[48:58])
        offset = int(h[3:16]) if h.startswith(b"#1/") else 0
        pos += 60
        if not 0 <= offset < size or pos+size > len(data):
            raise ValueError("invalid member bounds")
        name = data[pos:pos+offset].rstrip(b"\x00") if offset else h[:16].rstrip(b" /")
        if not name.startswith(b"__.SYMDEF"):
            yield name.decode(), data[pos+offset:pos+size]
        pos += size + size % 2


def external_symbols(blob, sdk):
    import struct
    from macho_inventory import inspect
    metadata = inspect(blob)
    if not metadata or metadata["kind"] != 1:
        raise ValueError("missing relocatable object")
    version, = metadata["build_versions"]
    if version["platform"] != (2 if sdk == "iphoneos" else 7) or version["minimum"] != 0x100000:
        raise ValueError(f"unexpected build version: {version}")
    pos, tables = 32, []
    for _ in range(struct.unpack_from("<I", blob, 16)[0]):
        cmd, size = struct.unpack_from("<II", blob, pos)
        if cmd == 2:
            if size != 24:
                raise ValueError("bad symbol table")
            tables.append(struct.unpack_from("<4I", blob, pos+8))
        pos += size
    (start, count, strings, length), = tables
    if start+16*count > len(blob) or strings+length > len(blob):
        raise ValueError("out-of-bounds table")
    for i in range(count):
        offset, kind, _, _, value = struct.unpack_from("<IBBHQ", blob, start+i*16)
        if not kind & 1 or kind & 0xe0:
            continue
        if not 0 < offset < length:
            raise ValueError("invalid symbol offset")
        end = blob.index(0, strings+offset, strings+length)
        yield blob[strings+offset:end].decode(), kind, value
