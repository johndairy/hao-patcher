"""Hardlink-safe per-file installer for tahoe_mbp161_drivers matching patch.json declared files."""
import os
from pathlib import Path
import shutil
import stat
import struct
import subprocess
import sys


def codesign_id(p: Path, fallback: str) -> str:
    r = subprocess.run(["/usr/bin/codesign", "-dv", str(p)], capture_output=True, text=True)
    for line in (r.stdout + "\n" + r.stderr).splitlines():
        if line.startswith("Identifier="):
            return line.split("=", 1)[1].strip()
    return fallback


def maybe_normalize_x86_64h(dp: Path) -> None:
    if dp.is_symlink() or not dp.is_file() or dp.stat().st_size < 32:
        return
    hdr = dp.read_bytes()[:12]
    if not (struct.unpack_from(">I", hdr, 0)[0] == 0xCFFAEDFE):
        return
    ct, cs = struct.unpack_from("<II", hdr, 4)
    if not (ct == 0x01000007 and (cs & 0xFF) == 8):
        return
    ident = codesign_id(dp, dp.name.split(".")[0])
    raw = bytearray(dp.read_bytes())
    struct.pack_into("<I", raw, 8, (cs & ~0xFF) | 3)
    dp.write_bytes(bytes(raw))
    subprocess.run(["/usr/bin/codesign", "-f", "-s", "-", "-i", ident, str(dp)], check=True, capture_output=True)


def set_owner_and_restricted(p: Path, follow: bool = True) -> None:
    if not (os.geteuid() == 0):
        return
    if follow:
        os.chown(p, 0, 0)
    else:
        os.lchown(p, 0, 0)
    try:
        cur_flags = p.lstat().st_flags
        os.chflags(p, cur_flags | getattr(stat, "SF_RESTRICTED", 0x80000), follow_symlinks=follow)
    except OSError:
        pass


def main() -> None:
    src_root = Path(sys.argv[1])
    sys_root = Path(sys.argv[2])
    count = 0
    for root, dirs, files in os.walk(src_root):
        rel_dir = Path(root).relative_to(src_root)
        dst_dir = sys_root / rel_dir
        if not dst_dir.exists():
            dst_dir.mkdir(parents=True, mode=0o755)
            set_owner_and_restricted(dst_dir, follow=True)
        for d in list(dirs):
            sp = Path(root) / d
            if sp.is_symlink():
                dirs.remove(d)
                dp = dst_dir / d
                if dp.exists() or dp.is_symlink():
                    try:
                        os.chflags(dp, 0, follow_symlinks=False)
                    except OSError:
                        pass
                    if dp.is_dir() and not dp.is_symlink():
                        shutil.rmtree(dp)
                    else:
                        dp.unlink()
                os.symlink(os.readlink(sp), dp)
                set_owner_and_restricted(dp, follow=False)
                count += 1
        for fn in sorted(files):
            sp = Path(root) / fn
            dp = dst_dir / fn
            if dp.exists() or dp.is_symlink():
                try:
                    os.chflags(dp, 0, follow_symlinks=False)
                except OSError:
                    pass
                dp.unlink()
            if sp.is_symlink():
                os.symlink(os.readlink(sp), dp)
                set_owner_and_restricted(dp, follow=False)
            else:
                shutil.copyfile(sp, dp)
                os.chmod(dp, stat.S_IMODE(sp.lstat().st_mode))
                maybe_normalize_x86_64h(dp)
                set_owner_and_restricted(dp, follow=True)
            count += 1
    print(f"Installed {count} Tahoe 25G342 Navi 14, UHD 630, and T2 userspace files for MacBookPro16,1")


if __name__ == "__main__":
    main()
