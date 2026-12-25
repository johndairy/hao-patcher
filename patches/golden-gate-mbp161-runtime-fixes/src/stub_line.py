#!/usr/bin/env python3
"""Compute or append the usr/lib/hao/stub-identities row for the 3-slice 26B131 MTLCompilerService."""
import hashlib
from pathlib import Path
import struct
import sys

CPU_X86_64 = 0x01000007
CPU_ARM64 = 0x0100000C
SUBTYPE_ARM64E = 0x02
HASHES = {1: hashlib.sha1, 2: hashlib.sha256, 3: hashlib.sha256, 4: hashlib.sha384}
RANK = {1: 1, 3: 2, 2: 3, 4: 4}
CS_ADHOC = 0x2
REL_PATH = 'System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService'


def slice_cdhash(slice_bytes: bytes) -> tuple[str, bool]:
    magic, _, _, _, ncmds, _ = struct.unpack_from("<6I", slice_bytes, 0)
    if magic != 0xFEEDFACF:
        raise ValueError("expected 64-bit Mach-O slice")
    at, blob = 32, None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", slice_bytes, at)
        if cmd == 0x1D:
            dataoff, datasize = struct.unpack_from("<II", slice_bytes, at + 8)
            blob = slice_bytes[dataoff : dataoff + datasize]
        at += size
    if not blob or struct.unpack_from(">I", blob, 0)[0] != 0xFADE0CC0:
        raise ValueError("missing LC_CODE_SIGNATURE SuperBlob")
    count = struct.unpack_from(">I", blob, 8)[0]
    best, cms = None, False
    for i in range(count):
        kind, off = struct.unpack_from(">II", blob, 12 + 8 * i)
        b_magic, b_len = struct.unpack_from(">II", blob, off)
        if kind == 0x10000 and b_len > 8:
            cms = True
        if b_magic == 0xFADE0C02:
            cd = blob[off : off + b_len]
            flags = struct.unpack_from(">I", cd, 12)[0]
            htype = cd[37]
            if htype in RANK and (best is None or RANK[htype] > RANK[best[0]]):
                best = (htype, cd, flags)
    if not best:
        raise ValueError("no CodeDirectory in SuperBlob")
    htype, cd, flags = best
    adhoc = bool(flags & CS_ADHOC) or not cms
    return HASHES[htype](cd).hexdigest()[:40], adhoc


def make_line(universal_path: Path) -> str:
    raw = universal_path.read_bytes()
    if struct.unpack_from(">I", raw, 0)[0] != 0xCAFEBABE:
        raise ValueError("expected universal FAT_MAGIC MTLCompilerService")
    nfat = struct.unpack_from(">I", raw, 4)[0]
    x86_info, arm64e_info = None, None
    for i in range(nfat):
        cpu, sub, off, sz, _ = struct.unpack_from(">IIIII", raw, 8 + 20 * i)
        if cpu == CPU_X86_64:
            x86_info = slice_cdhash(raw[off : off + sz])
        elif cpu == CPU_ARM64 and (sub & 0xFF) == SUBTYPE_ARM64E:
            arm64e_info = slice_cdhash(raw[off : off + sz])
    if x86_info is None or arm64e_info is None:
        raise ValueError("missing x86_64 or arm64e slice")
    x86_cd, x86_adhoc = x86_info
    arm_cd, arm_adhoc = arm64e_info
    if not x86_adhoc:
        raise ValueError("expected x86_64 slice to be ad-hoc signed")
    if arm_adhoc:
        raise ValueError("expected arm64e slice to retain Apple CMS signature")
    return f"{x86_cd}  {arm_cd}  arm64e  {REL_PATH}"


if __name__ == "__main__":
    svc = Path(sys.argv[1])
    line = make_line(svc)
    if len(sys.argv) == 2:
        print(line)
    else:
        stubs_file = Path(sys.argv[2])
        existing = stubs_file.read_text().splitlines() if stubs_file.is_file() else []
        kept = [l for l in existing if not l.endswith("  " + REL_PATH)]
        if line not in existing or len(kept) != len(existing):
            kept.append(line)
            stubs_file.write_text("\n".join(kept) + "\n")
        print(line)
