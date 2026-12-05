"""Change a thin x86_64 Mach-O dylib LC_ID_DYLIB install name in pure Python (no install_name_tool in Recovery)."""
from pathlib import Path
import struct
import sys


def set_install_name(data: bytearray, old: bytes, new: bytes) -> None:
    magic, cpu, _, kind, ncmds, sizeofcmds = struct.unpack_from("<6I", data, 0)
    if magic != 0xFEEDFACF or cpu != 0x1000007 or kind != 6:
        raise ValueError("not a thin x86_64 dylib")
    first, found, at = None, None, 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", data, at)
        if cmd == 0x19:
            (nsects,) = struct.unpack_from("<I", data, at + 64)
            for i in range(nsects):
                (offset,) = struct.unpack_from("<I", data, at + 72 + i * 80 + 48)
                if offset and (first is None or offset < first):
                    first = offset
        if cmd == 0xD:
            found = (at, size)
        at += size
    if found is None:
        raise ValueError("no LC_ID_DYLIB")
    at, size = found
    (name_at,) = struct.unpack_from("<I", data, at + 8)
    current = bytes(data[at + name_at : at + size]).split(b"\0", 1)[0]
    if current == new:
        return
    if current != old:
        raise ValueError(f"install name is {current.decode()}, expected {old.decode()}")
    grown = max(size, (name_at + len(new) + 1 + 7) // 8 * 8)
    end = 32 + sizeofcmds
    if grown > size and (first is None or end + grown - size > first or any(data[end : end + grown - size])):
        raise ValueError("no room for the longer install name")
    data[at : end + grown - size] = (
        bytes(data[at : at + name_at]) + new.ljust(grown - name_at, b"\0") + bytes(data[at + size : end])
    )
    struct.pack_into("<I", data, at + 4, grown)
    struct.pack_into("<I", data, 20, sizeofcmds + grown - size)


def main() -> None:
    path, old, new = Path(sys.argv[1]), sys.argv[2].encode(), sys.argv[3].encode()
    data = bytearray(path.read_bytes())
    set_install_name(data, old, new)
    path.write_bytes(data)


if __name__ == "__main__":
    main()
