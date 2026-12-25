#!/usr/bin/env python3
"""Build the MacBookPro16,1 26B131 3-slice MTLCompilerService with x86_64 library validation disabled."""
import hashlib
import plistlib
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import stub_line  # noqa: E402

EXPECTED_SHA256 = 'b3cd7c6c6c5091f71e57cdc674b0915bc89b1321593c37507b541d58561d02c3'
EXPECTED_ARM64E_CDHASH = '32af30c0b780da3bba6387939efccff824123d02'
CPU_X86_64 = 0x01000007


def run_checked(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"command failed ({res.returncode}): {' '.join(cmd)}\n{res.stderr.strip()}")


def extract_xml_entitlements(slice_bytes: bytes) -> dict:
    _, _, _, _, ncmds, _ = struct.unpack_from("<6I", slice_bytes, 0)
    at = 32
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", slice_bytes, at)
        if cmd == 0x1D:
            dataoff, datasize = struct.unpack_from("<II", slice_bytes, at + 8)
            blob = slice_bytes[dataoff : dataoff + datasize]
            count = struct.unpack_from(">I", blob, 8)[0]
            for i in range(count):
                _, off = struct.unpack_from(">II", blob, 12 + 8 * i)
                b_magic, b_len = struct.unpack_from(">II", blob, off)
                if b_magic == 0xFADE7171:
                    return plistlib.loads(blob[off + 8 : off + b_len])
        at += size
    return {}


def bind_bundle_slots(slice_bytes: bytes, info_bytes: bytes, resources_bytes: bytes) -> bytes:
    buf = bytearray(slice_bytes)
    _, _, _, _, ncmds, _ = struct.unpack_from("<6I", buf, 0)
    at, dataoff = 32, None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", buf, at)
        if cmd == 0x1D:
            dataoff, _ = struct.unpack_from("<II", buf, at + 8)
            break
        at += size
    if dataoff is None:
        raise ValueError("signed x86_64 slice lacks LC_CODE_SIGNATURE")
    count = struct.unpack_from(">I", buf, dataoff + 8)[0]
    patched = 0
    for i in range(count):
        _, off = struct.unpack_from(">II", buf, dataoff + 12 + 8 * i)
        cd_abs = dataoff + off
        b_magic, _ = struct.unpack_from(">II", buf, cd_abs)
        if b_magic != 0xFADE0C02:
            continue
        hash_off, _, n_special = struct.unpack_from(">III", buf, cd_abs + 16)
        hsize, htype = buf[cd_abs + 36], buf[cd_abs + 37]
        if htype != 2 or hsize != 32 or n_special < 3:
            raise ValueError(f"unexpected CodeDirectory layout (htype={htype}, hsize={hsize}, n_special={n_special})")
        for slot, payload in ((1, info_bytes), (3, resources_bytes)):
            pos = cd_abs + hash_off - slot * 32
            buf[pos : pos + 32] = hashlib.sha256(payload).digest()
        patched += 1
    if patched != 1:
        raise ValueError(f"expected 1 CodeDirectory in ad-hoc x86_64 slice, found {patched}")
    return bytes(buf)


def verify_slice_bundle_slots_and_pages(slice_bytes: bytes, info_sha: bytes, res_sha: bytes) -> None:
    _, _, _, _, ncmds, _ = struct.unpack_from("<6I", slice_bytes, 0)
    at, dataoff, datasize = 32, None, None
    for _ in range(ncmds):
        cmd, size = struct.unpack_from("<II", slice_bytes, at)
        if cmd == 0x1D:
            dataoff, datasize = struct.unpack_from("<II", slice_bytes, at + 8)
            break
        at += size
    if dataoff is None:
        raise ValueError("slice missing LC_CODE_SIGNATURE")
    blob = slice_bytes[dataoff : dataoff + datasize]
    count = struct.unpack_from(">I", blob, 8)[0]
    checked = 0
    for i in range(count):
        _, off = struct.unpack_from(">II", blob, 12 + 8 * i)
        b_magic, b_len = struct.unpack_from(">II", blob, off)
        if b_magic != 0xFADE0C02:
            continue
        cd = blob[off : off + b_len]
        hash_off, _, n_special, n_code, limit = struct.unpack_from(">IIIII", cd, 16)
        hsize, htype, _, page_shift = cd[36], cd[37], cd[38], cd[39]
        if htype != 2 or hsize != 32 or n_special < 3:
            raise ValueError("unexpected CodeDirectory hash parameters")
        slot1 = cd[hash_off - 32 : hash_off]
        slot3 = cd[hash_off - 96 : hash_off - 64]
        if slot1 != info_sha:
            raise ValueError("special slot -1 does not match Info.plist sha256")
        if slot3 != res_sha:
            raise ValueError("special slot -3 does not match CodeResources sha256")
        page_size = 1 << page_shift
        for p in range(n_code):
            start = p * page_size
            end = min(start + page_size, limit)
            want = hashlib.sha256(slice_bytes[start:end]).digest()
            got = cd[hash_off + p * 32 : hash_off + (p + 1) * 32]
            if got != want:
                raise ValueError(f"code page {p} hash mismatch")
        checked += 1
    if checked < 1:
        raise ValueError("no CodeDirectory verified in slice")


def verify_universal_slots(universal_bytes: bytes, info_sha_hex: str, res_sha_hex: str) -> int:
    if struct.unpack_from(">I", universal_bytes, 0)[0] != 0xCAFEBABE:
        raise ValueError("expected universal Mach-O")
    info_sha = bytes.fromhex(info_sha_hex)
    res_sha = bytes.fromhex(res_sha_hex)
    nfat = struct.unpack_from(">I", universal_bytes, 4)[0]
    for i in range(nfat):
        _, _, off, sz, _ = struct.unpack_from(">IIIII", universal_bytes, 8 + 20 * i)
        verify_slice_bundle_slots_and_pages(universal_bytes[off : off + sz], info_sha, res_sha)
    return nfat





def promote_dlopen_rtld_global(slice_bytes: bytes) -> bytes:
    if len(slice_bytes) < 32 or slice_bytes[:4] != b'\xcf\xfa\xed\xfe':
        return slice_bytes
    if struct.unpack_from('<I', slice_bytes, 4)[0] != 0x01000007:
        return slice_bytes
    old_seq = bytes.fromhex('be05000000e8ac000000')
    new_seq = bytes.fromhex('be09000000e8ac000000')
    if new_seq in slice_bytes and old_seq not in slice_bytes:
        return slice_bytes
    cnt = slice_bytes.count(old_seq)
    if cnt == 0 and b'MTLCodeGenServiceSetPluginPath' not in slice_bytes:
        return slice_bytes
    if not (cnt == 1):
        raise ValueError(f'expected 1 dlopen_adjusted site in x86_64 MTLCompilerService, found {cnt}')
    return slice_bytes.replace(old_seq, new_seq, 1)

def build_universal(source_xpc: Path, out_executable: Path) -> dict:
    src_exe = source_xpc / "Contents/MacOS/MTLCompilerService"
    src_info = source_xpc / "Contents/Info.plist"
    src_res = source_xpc / "Contents/_CodeSignature/CodeResources"
    raw = src_exe.read_bytes()
    src_sha = hashlib.sha256(raw).hexdigest()
    if src_sha != EXPECTED_SHA256:
        raise ValueError(f"unexpected source MTLCompilerService sha256 {src_sha} (expected {EXPECTED_SHA256})")
    info_bytes = src_info.read_bytes()
    res_bytes = src_res.read_bytes()
    info_sha_hex = hashlib.sha256(info_bytes).hexdigest()
    res_sha_hex = hashlib.sha256(res_bytes).hexdigest()

    verify_universal_slots(raw, info_sha_hex, res_sha_hex)

    nfat = struct.unpack_from(">I", raw, 4)[0]
    entries = [struct.unpack_from(">IIIII", raw, 8 + 20 * i) for i in range(nfat)]
    x86_indices = [idx for idx, e in enumerate(entries) if e[0] == CPU_X86_64]
    if len(x86_indices) != 1 or nfat < 2:
        raise ValueError(f"expected exactly 1 x86_64 slice in multi-arch fat binary, got nfat={nfat}")

    x86_idx = x86_indices[0]
    x86_orig = raw[entries[x86_idx][2] : entries[x86_idx][2] + entries[x86_idx][3]]

    ents = extract_xml_entitlements(x86_orig)
    ents.pop("com.apple.developer.hardened-process", None)
    ents.pop("com.apple.security.hardened-process.hardened-heap", None)
    ents["com.apple.security.cs.disable-library-validation"] = True

    with tempfile.TemporaryDirectory(prefix="mbp161-mtl-sign-") as tmp:
        tmp = Path(tmp)
        ent_path = tmp / "entitlements.plist"
        ent_path.write_bytes(plistlib.dumps(ents, fmt=plistlib.FMT_XML))

        sign_xpc = tmp / "sign/MTLCompilerService.xpc"
        (sign_xpc / "Contents/MacOS").mkdir(parents=True)
        (sign_xpc / "Contents/_CodeSignature").mkdir(parents=True)
        (sign_xpc / "Contents/MacOS/MTLCompilerService").write_bytes(promote_dlopen_rtld_global(x86_orig))
        (sign_xpc / "Contents/Info.plist").write_bytes(promote_dlopen_rtld_global(info_bytes))
        (sign_xpc / "Contents/_CodeSignature/CodeResources").write_bytes(promote_dlopen_rtld_global(res_bytes))

        run_checked(
            [
                "codesign",
                "-f",
                "-s",
                "-",
                "-i",
                "com.apple.MTLCompilerService",
                "--entitlements",
                str(ent_path),
                "--generate-entitlement-der",
                str(sign_xpc),
            ]
        )
        x86_signed = bind_bundle_slots(
            (sign_xpc / "Contents/MacOS/MTLCompilerService").read_bytes(),
            info_bytes,
            res_bytes,
        )

        slice_payloads = []
        for idx, (cpu, sub, off, sz, align) in enumerate(entries):
            payload = x86_signed if idx == x86_idx else raw[off : off + sz]
            slice_payloads.append((cpu, sub, payload, max(align, 14)))

        cursor = 8 + 20 * len(slice_payloads)
        layout = []
        for cpu, sub, payload, align in slice_payloads:
            step = 1 << align
            cursor = (cursor + step - 1) & ~(step - 1)
            layout.append((cpu, sub, cursor, len(payload), align, payload))
            cursor += len(payload)

        fat = bytearray(struct.pack(">II", 0xCAFEBABE, len(layout)))
        for cpu, sub, off, sz, align, _ in layout:
            fat += struct.pack(">IIIII", cpu, sub, off, sz, align)
        for _, _, off, _, _, payload in layout:
            fat += b"\0" * (off - len(fat))
            fat += payload
        universal_bytes = bytes(fat)

        verify_universal_slots(universal_bytes, info_sha_hex, res_sha_hex)

        verify_xpc = tmp / "verify/MTLCompilerService.xpc"
        (verify_xpc / "Contents/MacOS").mkdir(parents=True)
        (verify_xpc / "Contents/_CodeSignature").mkdir(parents=True)
        (verify_xpc / "Contents/MacOS/MTLCompilerService").write_bytes(promote_dlopen_rtld_global(universal_bytes))
        (verify_xpc / "Contents/Info.plist").write_bytes(promote_dlopen_rtld_global(info_bytes))
        (verify_xpc / "Contents/_CodeSignature/CodeResources").write_bytes(promote_dlopen_rtld_global(res_bytes))

        # 26B131 CodeResources uses Apple's custom omit rules (rejected by modern host codesign
        # without --ignore-resources); verify code + Info.plist + CMS chain via --ignore-resources
        # alongside verify_universal_slots() above, matching tools/live-text/lib/compiler_service.py.
        run_checked(["codesign", "--verify", "--ignore-resources", "--arch", "x86_64", str(verify_xpc)])
        run_checked(["codesign", "--verify", "--ignore-resources", "--arch", "arm64e", "-R=anchor apple", str(verify_xpc)])

    out_executable.parent.mkdir(parents=True, exist_ok=True)
    out_executable.write_bytes(promote_dlopen_rtld_global(universal_bytes))
    out_executable.chmod(0o755)
    line = stub_line.make_line(out_executable)
    if EXPECTED_ARM64E_CDHASH not in line:
        raise ValueError(f"arm64e CDHash mismatch in stub-identities line: {line}")
    return {
        "source_service_sha256": src_sha,
        "source_info_sha256": info_sha_hex,
        "source_resources_sha256": res_sha_hex,
        "output_service_sha256": hashlib.sha256(universal_bytes).hexdigest(),
        "slice_count": len(layout),
        "stub_identities_line": line,
    }


if __name__ == "__main__":
    meta = build_universal(Path(sys.argv[1]), Path(sys.argv[2]))
    print(meta["output_service_sha256"], meta["stub_identities_line"])
