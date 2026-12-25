# golden-gate-mbp161-drivers

Installs Tahoe 25G342 Navi 14, Coffee Lake UHD 630, and T2 userspace bundles extracted from `dyld_shared_cache_x86_64h`.

## Verify

- ls -ld /System/Library/Extensions/AMDRadeonX6000MTLDriver.bundle /System/Library/Extensions/AMDRadeonX6000Shared.bundle /System/Library/Extensions/AppleIntelKBLGraphicsMTLDriver.bundle confirms Navi 14 and UHD 630 bundles are installed.
- codesign --verify --verbose=1 passes on the installed Tahoe 25G342 userspace graphics, MultitouchHID, and BridgeAudio bundles.

## Validation

NEEDS VALIDATION: Boot-tested on physical `MacBookPro16,1` (`Mac-E1008331FDC96864`, Core i9-9980HK, UHD 630 + Radeon Pro 5500M, `26B131` with `25G342` donor, 2026-12-23): boots cleanly to the desktop with full dual-GPU Metal acceleration, Force Touch trackpad, Touch Bar, `BCM4364` (`en0`) Wi-Fi scanning/association and Control Center menu bar item, and `MacBook Pro (16-inch, 2019)` in About This Mac. Known limitations: internal T2 speakers remain silent (`BridgeAudioSP.driver` is `x86_64`-only while `coreaudiod` runs `arm64e` under `hao`), and `Maps.app` (`VectorKit`) requires Automatic Graphics Switching (`gpuswitch 2`); end-to-end fresh image rebuild validation pending.

## Revisions

- r1 2026-12-21 Staged Tahoe 25G342 Navi 14, Intel UHD 630, MultitouchHID, and BridgeAudio userspace bundles for MacBookPro16,1; full graphical boot validation pending.
