"""Hardlink-safe per-file installer for tahoe_mbp161_drivers matching patch.json declared files."""
import os
from pathlib import Path
import shutil
import stat
import sys

src_root = Path(sys.argv[1])
sys_root = Path(sys.argv[2])

count = 0
for root, dirs, files in os.walk(src_root):
    rel_dir = Path(root).relative_to(src_root)
    dst_dir = sys_root / rel_dir
    if not dst_dir.exists():
        dst_dir.mkdir(parents=True, mode=0o755)
        os.chown(dst_dir, 0, 0)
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
            os.lchown(dp, 0, 0)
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
            os.lchown(dp, 0, 0)
        else:
            shutil.copyfile(sp, dp)
            os.chmod(dp, stat.S_IMODE(sp.lstat().st_mode))
            os.chown(dp, 0, 0)
        count += 1

print(f"Installed {count} Tahoe 25G342 Navi 14, UHD 630, and T2 userspace files for MacBookPro16,1")
