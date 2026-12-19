# golden-gate-nonmetal-accel-fix

Lilu plugin (`NonMetalAccelFix.kext` v1.0.8) bridging Darwin 27 `IOSurface` / `IOSurfaceRoot` vtable layout and symbol changes for High Sierra `IOAcceleratorFamily2.kext` (`378.26`), Intel HD 3000 (`10.4.14`), and AMD TeraScale 2 (`AMDRadeonX3000.kext` `1.68.24`).

- Synthesizes missing `IOSurface` creation-property lookups (`isDisplayable` / `isPixelCasting`) and remaps vtable slots including `IOSurfaceRoot::updateLimits` (`+0x880`) and `IOSurface::release` (`+0x120`).
- Exposes read-only diagnostic counters under `debug.nmaccel_*` and publishes load status under IOResources key `NonMetalAccelFixStatus`.
- Boot-args: `-nmacceloff` (disable), `-nmacceldbg` (verbose logging), `-nmaccelbeta` (force load on newer Darwin).

## Verify

- `build/make` links `NonMetalAccelFix.kext` with defined `_NonMetalAccelFix_config`, `__start`, `__stop`, and zero unresolved symbols against `BootKernelExtensions.kc` + `Lilu.kext`.
- `kmutil showloaded` lists `org.hao.NonMetalAccelFix (1.0.8)` and `ioreg -rn IOResources | grep NonMetalAccelFixStatus` reports zero patch errors.

## Validation

NEEDS VALIDATION: Not yet validated through a full image pipeline build; verified live on MacBookPro8,2 (26B131/25G342).

## Revisions
- r3 2026-12-18 Add `AppleIntelHD3000Graphics` (`10.13.6`) Tahoe `IOSurface` `fMemoryDescriptor` (`+0x38 -> +0x30`) and `fPlaneCount` (`+0xb0 -> +0x98`) patches in `NonMetalAccelFix` v1.0.9 to prevent `dirtyTexture` / `pageoffDirtyTexture` kernel panics.

- r2 2026-12-06 Use `copy_function=shutil.copyfile` in `src/install_kext.py` so copying `NonMetalAccelFix.kext` onto FAT32 EFI partitions in Recovery does not fail on POSIX metadata/xattrs.
- r1 — initial sanitized NonMetalAccelFix v1.0.8 Lilu plugin recipe for non-Metal GPUs on 26B131.
