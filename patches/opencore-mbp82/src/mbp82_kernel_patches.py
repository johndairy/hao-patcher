"""Idempotently configure MacBookPro8,2 Darwin 27 OpenCore kernel patches, quirks, boot-args, and Bluetooth HID blocks."""
from pathlib import Path
import plistlib
import sys

NV_APPLE_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
WIFI_PCI_PATH = "PciRoot(0x0)/Pci(0x1c,0x1)/Pci(0x0,0x0)"
MBP82_BOOT_ARGS = ("-crypt_force_avx", "-no_compat_check", "dart=0")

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

BRCM2070_HID_BLOCKS = {
    "BlockBRCM2070HIDKeyboard": {
        "CFBundleIdentifier": "com.apple.kpi.iokit",
        "IOClass": "IOService",
        "IOProbeScore": 100000,
        "IOProviderClass": "IOUSBHostInterface",
        "bConfigurationValue": 1,
        "bInterfaceNumber": 0,
        "idProduct": 33290,
        "idVendor": 1452,
    },
    "BlockBRCM2070HIDMouse": {
        "CFBundleIdentifier": "com.apple.kpi.iokit",
        "IOClass": "IOService",
        "IOProbeScore": 100000,
        "IOProviderClass": "IOUSBHostInterface",
        "bConfigurationValue": 1,
        "bInterfaceNumber": 0,
        "idProduct": 33291,
        "idVendor": 1452,
    },
}


def patch_bluetooth_spoof(esp: Path) -> None:
    bt_plist = esp / "EFI/OC/Kexts/Bluetooth-Spoof.kext/Contents/Info.plist"
    if not bt_plist.is_file():
        return
    data = plistlib.loads(bt_plist.read_bytes())
    personalities = data.setdefault("IOKitPersonalities_x86_64", {})
    for k, v in BRCM2070_HID_BLOCKS.items():
        personalities[k] = dict(v)
    bt_plist.write_bytes(plistlib.dumps(data, fmt=plistlib.FMT_XML, sort_keys=True))
    print("Patched Bluetooth-Spoof.kext with BRCM2070 HID proxy blocks")


def apply(esp: Path) -> None:
    cfg_path = esp / "EFI/OC/config.plist"
    cfg = plistlib.loads(cfg_path.read_bytes())

    # 1. Kernel patches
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

    # 2. Show OpenCore graphical picker (5s timeout) and Sandy Bridge / USB stability quirks
    boot = cfg.setdefault("Misc", {}).setdefault("Boot", {})
    boot["ShowPicker"] = True
    boot["Timeout"] = 5

    cfg.setdefault("Misc", {}).setdefault("Debug", {})["DisableWatchDog"] = True
    cfg.setdefault("Kernel", {}).setdefault("Quirks", {})["DisableIoMapper"] = True
    cfg.setdefault("UEFI", {}).setdefault("Quirks", {})["ReleaseUsbOwnership"] = True

    # 3. Sandy Bridge boot-args (verbose intentionally stays off)
    nv_apple = cfg.setdefault("NVRAM", {}).setdefault("Add", {}).setdefault(NV_APPLE_GUID, {})
    args = [a for a in nv_apple.get("boot-args", "").split() if a not in ("-v", "debug=0x100")]
    for arg in MBP82_BOOT_ARGS:
        if arg not in args:
            args.append(arg)
    nv_apple["boot-args"] = " ".join(args)

    # 4. Broadcom Wi-Fi regulatory domain
    dp_add = cfg.setdefault("DeviceProperties", {}).setdefault("Add", {})
    wifi_dp = dp_add.setdefault(WIFI_PCI_PATH, {})
    wifi_dp["brcmfx-country"] = "US"

    cfg_path.write_bytes(plistlib.dumps(cfg))
    patch_bluetooth_spoof(esp)
    print("Applied MacBookPro8,2 OpenCore picker, quirks, boot-args, and device properties")


if __name__ == "__main__":
    apply(Path(sys.argv[1]))
