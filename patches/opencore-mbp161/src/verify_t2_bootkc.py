"""Verify that Darwin 27 BootKernelExtensions.kc linked critical T2 storage, BCE/VHCI, and Wi-Fi kexts."""
from pathlib import Path
import struct
import sys

REQUIRED_BOOTKC = (
    "com.apple.iokit.IOBufferCopyEngineFamily",
    "com.apple.iokit.IOBufferCopyController",
    "com.apple.driver.usb.AppleUSBVHCIBCE",
    "com.apple.iokit.IONVMeFamily",
    "com.apple.driver.AppleBCMWLANBusInterfacePCIeMac",
    "com.apple.driver.AppleBCMWLANCoreMac",
)

def fileset_ids(kc_path: Path) -> set[str]:
    data = kc_path.read_bytes()
    ncmds = struct.unpack_from("<I", data, 16)[0]
    pos = 32
    found = set()
    for _ in range(ncmds):
        cmd, sz = struct.unpack_from("<II", data, pos)
        if cmd == 0x80000035:
            noff = pos + struct.unpack_from("<I", data, pos + 24)[0]
            found.add(data[noff:].split(b"\0", 1)[0].decode("utf-8", "replace"))
        pos += sz
    return found

if __name__ == "__main__":
    sys_root = Path(sys.argv[1])
    bkc = sys_root / "System/Library/KernelCollections/BootKernelExtensions.kc"
    members = fileset_ids(bkc)
    missing = [k for k in REQUIRED_BOOTKC if k not in members]
    if missing:
        sys.exit(f"opencore-mbp161: BootKernelExtensions.kc is missing T2 critical kexts: {missing}")
    print(f"Verified MacBookPro16,1 BootKC T2 closure ({len(REQUIRED_BOOTKC)} critical roots present across {len(members)} members)")
