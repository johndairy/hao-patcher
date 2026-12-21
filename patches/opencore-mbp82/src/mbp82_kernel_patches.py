"""Idempotently configure MacBookPro8,2 Darwin 27 OpenCore patches, quirks, and exclusive iGPU/dGPU (no-mux) lock."""
import os
from pathlib import Path
import plistlib
import shutil
import sys

NV_APPLE_GUID     = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
NV_MUX_GUID       = "FA4CE28D-B62F-4C99-9CC3-6815686E30F9"
WIFI_PCI_PATH     = "PciRoot(0x0)/Pci(0x1c,0x1)/Pci(0x0,0x0)"
DGPU_PCI_PATH     = "PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x0)"
DGPU_HDA_PCI_PATH = "PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x1)"
IGPU_PCI_PATH     = "PciRoot(0x0)/Pci(0x2,0x0)"
MBP82_BOOT_ARGS   = ("-crypt_force_avx", "-no_compat_check", "dart=0")

IGPU_BOOTKC_BLOCKS = [
    "com.apple.driver.AppleMuxControl",
    "com.apple.driver.AGDCBacklightControl",
    "com.apple.driver.AppleBacklight",
]
DGPU_BOOTKC_BLOCKS = ["com.apple.driver.AppleMuxControl"]
ALL_MANAGED_BLOCKS = set(IGPU_BOOTKC_BLOCKS) | set(DGPU_BOOTKC_BLOCKS) | {
    "com.apple.kext.AMDRadeonX3000",
    "com.apple.driver.AppleIntelHD3000Graphics",
    "com.apple.driver.AppleIntelSNBGraphicsFB",
}

DISABLED_GPU_PROPS = {
    "class-code": bytes.fromhex("FFFFFFFF"),
    "device-id": bytes.fromhex("FFFF0000"),
    "IOName": "Dortania Disabled Card",
    "name": "Dortania Disabled Card",
}
DISABLED_GPU_DEL = ["class-code", "device-id", "IOName", "name"]

IGPU_DUALLINK_PROPS = {
    "AAPL00,IgnoreConnection": bytes.fromhex("00000000"),
    "AAPL00,DualLink": bytes.fromhex("01000000"),
}
IGPU_DUALLINK_DEL = [
    "AAPL,snb-platform-id",
    "AAPL00,IgnoreConnection",
    "AAPL00,DualLink",
]

IGPU_DEMUX_BLOCKER_PLIST = {
    "CFBundleDevelopmentRegion": "English",
    "CFBundleIdentifier": "org.hao.IGPUDemuxBlocker",
    "CFBundleInfoDictionaryVersion": "6.0",
    "CFBundleName": "IGPUDemuxBlocker",
    "CFBundlePackageType": "KEXT",
    "CFBundleShortVersionString": "1.0.0",
    "CFBundleSignature": "????",
    "CFBundleVersion": "1.0.0",
    "IOKitPersonalities": {
        "BlockAppleMuxControl": {
            "CFBundleIdentifier": "com.apple.kpi.iokit",
            "IOClass": "IOService",
            "IOMatchCategory": "AppleMuxControl",
            "IONameMatch": "GMUX",
            "IOProbeScore": 100000,
            "IOProviderClass": "IOACPIPlatformDevice",
        },
        "BlockBacklightACPI": {
            "CFBundleIdentifier": "com.apple.kpi.iokit",
            "IOClass": "IOService",
            "IOMatchCategory": "IODisplayParameters",
            "IONameMatch": "backlight",
            "IOProbeScore": 100000,
            "IOProviderClass": "IOACPIPlatformDevice",
        },
    },
    "OSBundleRequired": "Root",
}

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


def remove_legacy_demux_artifacts(esp: Path, cfg: dict) -> None:
    ssdt = esp / "EFI/OC/ACPI/SSDT-DGPU.aml"
    if ssdt.exists():
        ssdt.unlink()
    for kname in ("AMDGPUWakeHandler.kext", "IGPUDemuxBlocker.kext"):
        kp = esp / "EFI/OC/Kexts" / kname
        if kp.exists():
            shutil.rmtree(kp)
    cfg.setdefault("ACPI", {})["Add"] = [
        a for a in cfg.get("ACPI", {}).get("Add", []) if a.get("Path") != "SSDT-DGPU.aml"
    ]
    cfg.setdefault("ACPI", {})["Patch"] = [
        p for p in cfg.get("ACPI", {}).get("Patch", []) if p.get("Comment") != "_INI to XINI"
    ]
    cfg.setdefault("Kernel", {})["Add"] = [
        k for k in cfg.get("Kernel", {}).get("Add", [])
        if k.get("BundlePath") not in ("AMDGPUWakeHandler.kext", "IGPUDemuxBlocker.kext")
    ]


def seed_power_management_plist(data_dir: Path | None, mode: str) -> None:
    if not data_dir or not data_dir.is_dir():
        return
    gpu_sw_val = 0 if mode == "igpu" else 1
    pm_data = {
        "AC Power": {
            "Disk Sleep Timer": 10, "Display Sleep Timer": 10, "Display Sleep Uses Dim": 1,
            "GPUSwitch": gpu_sw_val, "System Sleep Timer": 0, "Wake On LAN": 1,
        },
        "Battery Power": {
            "Disk Sleep Timer": 10, "Display Sleep Timer": 5, "Display Sleep Uses Dim": 1,
            "GPUSwitch": gpu_sw_val, "ReduceBrightness": 1, "System Sleep Timer": 0, "Wake On LAN": 0,
        },
        "SystemPowerSettings": {"Update DarkWakeBG Setting": True},
    }
    for rel in ("Library/Preferences/com.apple.PowerManagement.plist",
                "Library/Preferences/SystemConfiguration/com.apple.PowerManagement.plist"):
        p = data_dir / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(plistlib.dumps(pm_data))
        os.chmod(p, 0o644)


def patch_bluetooth_spoof(esp: Path) -> None:
    bt_plist = esp / "EFI/OC/Kexts/Bluetooth-Spoof.kext/Contents/Info.plist"
    if not bt_plist.is_file():
        return
    data = plistlib.loads(bt_plist.read_bytes())
    personalities = data.setdefault("IOKitPersonalities_x86_64", {})
    for k, v in BRCM2070_HID_BLOCKS.items():
        personalities[k] = dict(v)
    bt_plist.write_bytes(plistlib.dumps(data, fmt=plistlib.FMT_XML, sort_keys=True))


def apply_exclusive_gpu_mode(cfg: dict, esp: Path, mode: str) -> None:
    if mode not in ("igpu", "dgpu"):
        raise ValueError(f"Unsupported HAO_GPU_MODE={mode!r}; expected 'igpu' or 'dgpu'")

    remove_legacy_demux_artifacts(esp, cfg)

    nv_add_all = cfg.setdefault("NVRAM", {}).setdefault("Add", {})
    nv_del_all = cfg.setdefault("NVRAM", {}).setdefault("Delete", {})
    nv_mux_add = nv_add_all.setdefault(NV_MUX_GUID, {})
    nv_mux_del = nv_del_all.setdefault(NV_MUX_GUID, [])
    if "gpu-power-prefs" not in nv_mux_del:
        nv_mux_del.append("gpu-power-prefs")

    nv_app_add = nv_add_all.setdefault(NV_APPLE_GUID, {})
    nv_app_del = nv_del_all.setdefault(NV_APPLE_GUID, [])
    if "gpu-policy" not in nv_app_del:
        nv_app_del.append("gpu-policy")

    args = [a for a in nv_app_add.get("boot-args", "").split() if a != "-igpudemux"]
    if mode == "igpu":
        args.append("-igpudemux")
    nv_app_add["boot-args"] = " ".join(args)

    dp_add = cfg.setdefault("DeviceProperties", {}).setdefault("Add", {})
    dp_del = cfg.setdefault("DeviceProperties", {}).setdefault("Delete", {})

    blocks = [
        b for b in cfg.setdefault("Kernel", {}).setdefault("Block", [])
        if b.get("Identifier") not in ALL_MANAGED_BLOCKS
    ]

    if mode == "igpu":
        nv_mux_add["gpu-power-prefs"] = bytes.fromhex("01000000")
        nv_app_add["gpu-policy"] = bytes.fromhex("00")
        dp_add[IGPU_PCI_PATH] = dict(IGPU_DUALLINK_PROPS)
        dp_del[IGPU_PCI_PATH] = list(IGPU_DUALLINK_DEL)
        dp_add[DGPU_PCI_PATH] = dict(DISABLED_GPU_PROPS)
        dp_del[DGPU_PCI_PATH] = list(DISABLED_GPU_DEL)
        dp_add[DGPU_HDA_PCI_PATH] = dict(DISABLED_GPU_PROPS)
        dp_del[DGPU_HDA_PCI_PATH] = list(DISABLED_GPU_DEL)

        blocker_info = esp / "EFI/OC/Kexts/IGPUDemuxBlocker.kext/Contents/Info.plist"
        blocker_info.parent.mkdir(parents=True, exist_ok=True)
        blocker_info.write_bytes(plistlib.dumps(IGPU_DEMUX_BLOCKER_PLIST, fmt=plistlib.FMT_XML, sort_keys=True))
        cfg.setdefault("Kernel", {}).setdefault("Add", []).append({
            "Arch": "x86_64",
            "BundlePath": "IGPUDemuxBlocker.kext",
            "Comment": "Exclusive igpu mode: claim GMUX and ACPI backlight before AppleMuxControl/AppleBacklight",
            "Enabled": True,
            "ExecutablePath": "",
            "MaxKernel": "",
            "MinKernel": "20.0.0",
            "PlistPath": "Contents/Info.plist",
        })
        want_blocks = IGPU_BOOTKC_BLOCKS
    else:
        nv_mux_add["gpu-power-prefs"] = bytes.fromhex("00000000")
        nv_app_add["gpu-policy"] = bytes.fromhex("01")
        dp_add.pop(DGPU_PCI_PATH, None)
        dp_del.pop(DGPU_PCI_PATH, None)
        dp_add.pop(DGPU_HDA_PCI_PATH, None)
        dp_del.pop(DGPU_HDA_PCI_PATH, None)
        dp_add.pop(IGPU_PCI_PATH, None)
        dp_del.pop(IGPU_PCI_PATH, None)
        want_blocks = []

    for bid in want_blocks:
        blocks.append({
            "Arch": "x86_64",
            "Comment": f"Exclusive {mode} mode: disable {bid} in BootKC",
            "Enabled": True,
            "Identifier": bid,
            "MaxKernel": "",
            "MinKernel": "20.0.0",
            "Strategy": "Exclude",
        })
    cfg["Kernel"]["Block"] = blocks
    print(f"Configured MacBookPro8,2 exclusive GPU mode: {mode} (blocks={want_blocks})")


def apply(esp: Path, payloads_hint: Path | None = None, gpu_mode: str | None = None, data_dir: Path | None = None) -> None:
    _ = payloads_hint
    mode = (gpu_mode or os.environ.get("HAO_GPU_MODE") or "dgpu").strip().lower()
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
        else:
            patches.append(dict(want))

    boot = cfg.setdefault("Misc", {}).setdefault("Boot", {})
    boot["ShowPicker"] = True
    boot["Timeout"] = 5

    cfg.setdefault("Misc", {}).setdefault("Debug", {})["DisableWatchDog"] = True
    cfg.setdefault("Kernel", {}).setdefault("Quirks", {})["DisableIoMapper"] = True
    cfg.setdefault("UEFI", {}).setdefault("Quirks", {})["ReleaseUsbOwnership"] = True

    nv_apple = cfg.setdefault("NVRAM", {}).setdefault("Add", {}).setdefault(NV_APPLE_GUID, {})
    args = [a for a in nv_apple.get("boot-args", "").split() if a not in ("-v", "debug=0x100", "-nmacceldbg")]
    for arg in MBP82_BOOT_ARGS:
        if arg not in args:
            args.append(arg)
    nv_apple["boot-args"] = " ".join(args)

    dp_add = cfg.setdefault("DeviceProperties", {}).setdefault("Add", {})
    dp_add.setdefault(WIFI_PCI_PATH, {})["brcmfx-country"] = "US"

    apply_exclusive_gpu_mode(cfg, esp, mode)
    seed_power_management_plist(data_dir, mode)

    cfg_path.write_bytes(plistlib.dumps(cfg))
    patch_bluetooth_spoof(esp)


if __name__ == "__main__":
    esp_arg  = Path(sys.argv[1])
    oclp_arg = Path(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2] else None
    data_arg = Path(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[3] else None
    apply(esp_arg, oclp_arg, data_dir=data_arg)
