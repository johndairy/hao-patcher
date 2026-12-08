"""Install NonMetalAccelFix.kext into ESP and register it after Lilu.kext in OpenCore config.plist."""
from pathlib import Path
import plistlib
import shutil
import sys


def apply(esp: Path, kext_src: Path) -> None:
    kexts_dir = esp / "EFI/OC/Kexts"
    dst = kexts_dir / "NonMetalAccelFix.kext"
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(kext_src, dst, copy_function=shutil.copyfile)

    cfg_path = esp / "EFI/OC/config.plist"
    cfg = plistlib.loads(cfg_path.read_bytes())
    add = cfg.setdefault("Kernel", {}).setdefault("Add", [])

    entry = {
        "Arch": "x86_64",
        "BundlePath": "NonMetalAccelFix.kext",
        "Comment": "Darwin 27 IOSurface/IOAcceleratorFamily2 ABI compatibility for non-Metal GPUs",
        "Enabled": True,
        "ExecutablePath": "Contents/MacOS/NonMetalAccelFix",
        "MaxKernel": "",
        "MinKernel": "27.0.0",
        "PlistPath": "Contents/Info.plist",
    }

    for i, item in enumerate(add):
        if item.get("BundlePath") == "NonMetalAccelFix.kext":
            add[i] = entry
            break
    else:
        insert_at = next((i + 1 for i, item in enumerate(add) if item.get("BundlePath") == "Lilu.kext"), len(add))
        add.insert(insert_at, entry)

    cfg_path.write_bytes(plistlib.dumps(cfg))
    print("Registered NonMetalAccelFix.kext in EFI/OC/config.plist")


if __name__ == "__main__":
    apply(Path(sys.argv[1]), Path(sys.argv[2]))
