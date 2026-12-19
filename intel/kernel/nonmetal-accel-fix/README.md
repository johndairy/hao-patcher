# nonmetal-accel-fix

Builds `NonMetalAccelFix.kext` v1.0.9 (`release/build/build nonmetal-accel-fix`), installed onto the
OpenCore EFI partition after `Lilu.kext` by `patches/efi/golden-gate-nonmetal-accel-fix.patch.json`.

Bridges Darwin 27 (`26B131`) / Tahoe `IOSurface.kext` (`393.5.11`) with OCLP's legacy High Sierra
`IOAcceleratorFamily2.kext`, `AMDRadeonX3000.kext` (TeraScale 2), and `AppleIntelHD3000Graphics.kext`
(Sandy Bridge):
- Installs extended shadow vtables for `IOSurfaceRoot` and `IOSurface` so unmapped legacy slots log and
  return safely instead of jumping out of bounds.
- Synthesizes `IOSurfaceCreationProperties` (`IOSurfaceIsDisplayable`, `IOSurfacePixelCastingAllowed`)
  when legacy `IOAcceleratorFamily2` queries Tahoe `IOSurface` instances.
- Patches Tahoe `IOSurface` struct field offsets across `IOAcceleratorFamily2`, `AMDRadeonX3000`, and
  `AppleIntelHD3000Graphics`.
