# opencore-mbp82

MacBookPro8,2 OpenCore EFI adjustments applied before `hao-opencore`:

1. Injects any early Sandy Bridge / TeraScale 2 display or wired-network kexts absent from the linked kernel collections.
2. Adds the Darwin 27.2+ XNU `_IOKernelAllocateWithPhysicalRestrict` sub-4 GB single-page DMA kernel patch required on Sandy Bridge machines with >4 GB RAM (prevents EHCI and legacy 32-bit DMA stalls without `KMA_LOMEM`).
3. Ensures the `IOHIDFamily` USB topcase termination panic patch (`__ZN11IOHIDDevice12didTerminateEP9IOServicejPb`) is enabled.

## Verify

- `plutil -lint EFI/OC/config.plist` succeeds.
- `Kernel.Patch` contains the Darwin 27.2+ `_IOKernelAllocateWithPhysicalRestrict` sub-4 GB DMA entry and the `IOHIDFamily` topcase panic patch.
- On boot with 16 GB RAM, EHCI USB controllers and built-in keyboard/trackpad initialize without DMA stalls or termination panics.

## Validation

NEEDS VALIDATION: Not yet validated through a full image pipeline build; verified live on MacBookPro8,2 (26B131/25G342).

## Revisions

- r4 2026-12-19 Sync Dual-Link iGPU demux, NonMetalAccelFix v1.0.14 staging, and CVM 32023 routing for USB installer.
- r3 2026-12-11 Enable OpenCore graphical picker (ShowPicker=true, Timeout=5), Sandy Bridge quirks (DisableIoMapper, ReleaseUsbOwnership, DisableWatchDog), non-verbose boot-args (-crypt_force_avx, -no_compat_check, dart=0), brcmfx-country=US, and BRCM2070 HID proxy blocks in Bluetooth-Spoof.kext.
- r2 2026-12-06 Replace nonexistent `com.apple.kext.AMDRadeonX3000` with `com.apple.kext.AMDLegacyFramebuffer` in `src/early-kexts.txt` to match the staged OCLP 10.13.6 TS2 TeraScale 2 kext set.
- r1 — initial MacBookPro8,2 OpenCore early-kext and kernel-patch recipe for 26B131.
