"""Configure MacBookPro16,1 (T2 + AVX2 + Navi 14 / UHD 630) OpenCore kexts, boot-args, and exclusive iGPU/dGPU lock for Darwin 27."""
import io
import os
from pathlib import Path
import plistlib
import shutil
import sys
import tarfile
import zipfile

NV_APPLE_GUID = "7C436110-AB2A-4BBB-A880-FE41995C9F82"
NV_MUX_GUID = "FA4CE28D-B62F-4C99-9CC3-6815686E30F9"
DGPU_PCI_PATH = "PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x0)/Pci(0x0,0x0)/Pci(0x0,0x0)"
DGPU_HDA_PCI_PATH = "PciRoot(0x0)/Pci(0x1,0x0)/Pci(0x0,0x0)/Pci(0x0,0x0)/Pci(0x0,0x1)"
MBP161_BOOT_ARGS = ("-crypt_force_avx", "-no_compat_check")

IGPU_BOOTKC_BLOCKS = ["com.apple.driver.AppleMuxControl2"]
ALL_MANAGED_BLOCKS = set(IGPU_BOOTKC_BLOCKS)

DISABLED_GPU_PROPS = {
    "class-code": bytes.fromhex("FFFFFFFF"),
    "device-id": bytes.fromhex("FFFF0000"),
    "IOName": "Dortania Disabled Card",
    "name": "Dortania Disabled Card",
}
DISABLED_GPU_DEL = ["class-code", "device-id", "IOName", "name"]

WANTED_OCLP_KEXTS = (
    ("CryptexFixup.kext", "Contents/MacOS/CryptexFixup", "OS cryptex APFS root-hash bypass on Darwin 27 (requires -crypt_force_avx on AVX2)"),
    ("AMFIPass.kext", "Contents/MacOS/AMFIPass", "AMFI compatibility alongside amfi_get_out_of_my_way=1"),
)


def extract_kext_from_oclp_source(oclp_src: Path, bundle_name: str, dst_kexts: Path) -> None:
    stem = bundle_name.removesuffix(".kext")
    dst = dst_kexts / bundle_name
    if dst.exists():
        shutil.rmtree(dst)
    zraw = None
    if oclp_src.is_dir() and (oclp_src / "oclp-source.tar").is_file():
        oclp_src = oclp_src / "oclp-source.tar"
    if oclp_src.is_file():
        with tarfile.open(oclp_src) as tf:
            zmembers = [
                m for m in tf.getmembers()
                if m.isfile()
                and "/Kexts/" in m.name
                and not Path(m.name).name.startswith("._")
                and Path(m.name).name.startswith(stem + "-")
                and m.name.endswith(".zip")
            ]
            if not zmembers:
                raise FileNotFoundError(f"{bundle_name} zip not found in {oclp_src}")
            rel_members = [m for m in zmembers if "RELEASE" in Path(m.name).name.upper()]
            chosen = sorted(rel_members or zmembers, key=lambda m: m.name)[-1]
            zraw = tf.extractfile(chosen).read()
    elif oclp_src.is_dir():
        zhits = [
            p for p in oclp_src.rglob(f"Kexts/{stem}-*.zip")
            if not p.name.startswith("._")
        ]
        if not zhits:
            raise FileNotFoundError(f"{bundle_name} zip not found under {oclp_src}")
        rel_hits = [p for p in zhits if "RELEASE" in p.name.upper()]
        chosen_p = sorted(rel_hits or zhits, key=lambda p: p.name)[-1]
        zraw = chosen_p.read_bytes()
    else:
        raise FileNotFoundError(f"Missing oclp_source input: {oclp_src}")

    with zipfile.ZipFile(io.BytesIO(zraw)) as zf:
        prefix = bundle_name + "/"
        matched = [n for n in zf.namelist() if n.startswith(prefix) and not n.endswith("/")]
        if not matched:
            raise FileNotFoundError(f"{bundle_name} bundle missing inside zip")
        for name in matched:
            rel = Path(name[len(prefix):])
            if any(p.startswith("._") or p == "__MACOSX" for p in rel.parts):
                continue
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(zf.read(name))


def apply_exclusive_gpu_mode(cfg: dict, mode: str) -> None:
    if mode not in ("igpu", "dgpu"):
        raise ValueError(f"Unsupported HAO_GPU_MODE={mode!r}; expected 'igpu' or 'dgpu'")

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

    dp_add = cfg.setdefault("DeviceProperties", {}).setdefault("Add", {})
    dp_del = cfg.setdefault("DeviceProperties", {}).setdefault("Delete", {})

    blocks = [
        b for b in cfg.setdefault("Kernel", {}).setdefault("Block", [])
        if b.get("Identifier") not in ALL_MANAGED_BLOCKS
    ]

    if mode == "igpu":
        nv_mux_add["gpu-power-prefs"] = bytes.fromhex("01000000")
        nv_app_add["gpu-policy"] = bytes.fromhex("00")
        dp_add[DGPU_PCI_PATH] = dict(DISABLED_GPU_PROPS)
        dp_del[DGPU_PCI_PATH] = list(DISABLED_GPU_DEL)
        dp_add[DGPU_HDA_PCI_PATH] = dict(DISABLED_GPU_PROPS)
        dp_del[DGPU_HDA_PCI_PATH] = list(DISABLED_GPU_DEL)
        want_blocks = list(IGPU_BOOTKC_BLOCKS)
    else:
        nv_mux_add["gpu-power-prefs"] = bytes.fromhex("00000000")
        nv_app_add["gpu-policy"] = bytes.fromhex("01")
        dp_add.pop(DGPU_PCI_PATH, None)
        dp_del.pop(DGPU_PCI_PATH, None)
        dp_add.pop(DGPU_HDA_PCI_PATH, None)
        dp_del.pop(DGPU_HDA_PCI_PATH, None)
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


def apply(esp: Path, oclp_src: Path, gpu_mode: str | None = None) -> None:
    mode = (gpu_mode or os.environ.get("HAO_GPU_MODE") or "dgpu").strip().lower()
    kexts_dir = esp / "EFI/OC/Kexts"
    kexts_dir.mkdir(parents=True, exist_ok=True)
    for dsym in list(kexts_dir.glob("*.dSYM")):
        shutil.rmtree(dsym, ignore_errors=True)

    cfg_path = esp / "EFI/OC/config.plist"
    cfg = plistlib.loads(cfg_path.read_bytes())
    kadd = cfg.setdefault("Kernel", {}).setdefault("Add", [])

    lilu_idx = next((i for i, k in enumerate(kadd) if k.get("BundlePath") == "Lilu.kext"), len(kadd) - 1)
    insert_pos = lilu_idx + 1

    for bundle_name, exe_rel, comment in WANTED_OCLP_KEXTS:
        if not (kexts_dir / bundle_name / "Contents/Info.plist").is_file():
            extract_kext_from_oclp_source(oclp_src, bundle_name, kexts_dir)
        entry = {
            "Arch": "x86_64",
            "BundlePath": bundle_name,
            "Comment": comment,
            "Enabled": True,
            "ExecutablePath": exe_rel,
            "MaxKernel": "",
            "MinKernel": "20.0.0",
            "PlistPath": "Contents/Info.plist",
        }
        existing = next((i for i, k in enumerate(kadd) if k.get("BundlePath") == bundle_name), None)
        if existing is not None:
            kadd[existing] = entry
        else:
            kadd.insert(insert_pos, entry)
            insert_pos += 1

    cfg.setdefault("Kernel", {}).setdefault("Quirks", {})["DisableIoMapper"] = False
    cfg.setdefault("Misc", {}).setdefault("Boot", {})["ShowPicker"] = True
    cfg.setdefault("Misc", {}).setdefault("Boot", {})["Timeout"] = 5
    cfg.setdefault("Misc", {}).setdefault("Debug", {})["DisableWatchDog"] = True

    nv_apple = cfg.setdefault("NVRAM", {}).setdefault("Add", {}).setdefault(NV_APPLE_GUID, {})
    args = [a for a in nv_apple.get("boot-args", "").split() if a not in ("-v", "debug=0x100", "dart=0")]
    for arg in MBP161_BOOT_ARGS:
        if arg not in args:
            args.append(arg)
    nv_apple["boot-args"] = " ".join(args)

    apply_exclusive_gpu_mode(cfg, mode)

    cfg_path.write_bytes(plistlib.dumps(cfg))
    print(f"Configured MacBookPro16,1 OpenCore EFI (gpu_mode: {mode}, boot-args: {nv_apple['boot-args']})")


if __name__ == "__main__":
    esp_arg = Path(sys.argv[1])
    oclp_arg = Path(sys.argv[2])
    mode_arg = sys.argv[3] if len(sys.argv) > 3 and sys.argv[3] else None
    apply(esp_arg, oclp_arg, gpu_mode=mode_arg)
