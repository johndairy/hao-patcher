"""Idempotently add MacBookPro8,2 Darwin 27 OpenCore kernel patches."""
from pathlib import Path
import plistlib
import sys

MBP82_PATCHES = [
    {
        "Arch": "x86_64",
        "Base": "",
        "Comment": "XNU _IOKernelAllocateWithPhysicalRestrict: Enforce <4GB single-page DMA without KMA_LOMEM",
        "Count": 1,
        "Enabled": True,
        "Find": bytes.fromhex("4889d048c1e820741f8b05"),
        "Identifier": "kernel",
        "Limit": 0,
        "Mask": b"",
        "MaxKernel": "",
        "MinKernel": "27.2.0",
        "Replace": bytes.fromhex("4885d20f1f4000741f8b05"),
        "ReplaceMask": b"",
        "Skip": 0,
    },
    {
        "Arch": "x86_64",
        "Base": "__ZN11IOHIDDevice12didTerminateEP9IOServicejPb",
        "Comment": "IOHIDFamily USB topcase panic",
        "Count": 0,
        "Enabled": True,
        "Find": b"",
        "Identifier": "com.apple.iokit.IOHIDFamily",
        "Limit": 0,
        "Mask": b"",
        "MaxKernel": "",
        "MinKernel": "25.0.0",
        "Replace": bytes.fromhex("b801000000c3"),
        "ReplaceMask": b"",
        "Skip": 0,
    },
]


def apply(esp: Path) -> None:
    cfg_path = esp / "EFI/OC/config.plist"
    cfg = plistlib.loads(cfg_path.read_bytes())
    patches = cfg.setdefault("Kernel", {}).setdefault("Patch", [])
    for want in MBP82_PATCHES:
        key = (want["Identifier"], want["Base"], want["Find"], want["Replace"])
        existing = [
            p for p in patches
            if (p.get("Identifier"), p.get("Base", ""), p.get("Find", b""), p.get("Replace", b"")) == key
        ]
        if existing:
            existing[0]["Enabled"] = True
            print("Kernel patch already present:", want["Comment"])
        else:
            patches.append(dict(want))
            print("Added kernel patch:", want["Comment"])
    cfg_path.write_bytes(plistlib.dumps(cfg))


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
