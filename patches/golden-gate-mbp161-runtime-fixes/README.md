# golden-gate-mbp161-runtime-fixes

Runtime fixes for `MacBookPro16,1` on `26B131` (pack `mbp161`, stage `oclp-hook`).

## How it works

`src/kc-hook.sh` chains `/usr/lib/m161_act.dylib` onto `/usr/lib/windowserver_filter.dylib` (`edits/windowserver-filter.json`), installs the 3-slice `26B131` `System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService` (`RTLD_GLOBAL` `0x9`, `x86_64` library validation disabled, `/usr/lib/hao/stub-identities` updated) together with `System/Library/Extensions/AppleIntelGraphicsShared.bundle/Contents/MacOS/libMTLIGCCompilerPlugin.dylib` normalized from `x86_64h` (`cpusubtype 8`) to `x86_64` (`cpusubtype 3`), and installs `System/Library/PrivateFrameworks/IO80211.framework/Versions/A/IO80211Tahoe.dylib` + `System/Library/PrivateFrameworks/IO80211.framework/Versions/A/IO80211` so `BCM4364` (`en0`) userspace speaks Tahoe `25G342`'s `IO80211Family.kext` ABI.

## Inputs

- `mbp161_actuator_shim`: `/usr/lib/m161_act.dylib`, interposing `MTActuatorGetSystemActuationsEnabled` inside `WindowServer`.
- `mbp161_mtlcompiler_service`: 3-slice `26B131` `System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService` built by `src/build_mtlcompiler.py`.
- `mbp161_io80211_tahoe`: `System/Library/PrivateFrameworks/IO80211.framework/Versions/A/IO80211Tahoe.dylib` extracted from Tahoe `25G342`'s shared cache via `tools/cache-dylib`.
- `mbp161_io80211_compat`: `System/Library/PrivateFrameworks/IO80211.framework/Versions/A/IO80211` re-exporting `IO80211Tahoe.dylib` and defining `26B131`'s added leaf exports.
- `mbp161_igc_plugin`: `System/Library/Extensions/AppleIntelGraphicsShared.bundle/Contents/MacOS/libMTLIGCCompilerPlugin.dylib` normalized to `x86_64` (`cpusubtype 3`).

## Verify

```sh
python3 -I -B -m unittest discover -s patches/golden-gate-mbp161-runtime-fixes/tests
```

## Validation

NEEDS VALIDATION: Boot-tested on physical `MacBookPro16,1` (`Mac-E1008331FDC96864`, Core i9-9980HK, UHD 630 + Radeon Pro 5500M, `26B131` with `25G342` donor, 2026-12-23): boots cleanly to the desktop with full dual-GPU Metal acceleration, Force Touch trackpad, Touch Bar, `BCM4364` (`en0`) Wi-Fi scanning/association and Control Center menu bar item, and `MacBook Pro (16-inch, 2019)` in About This Mac. Known limitations: internal T2 speakers remain silent (`BridgeAudioSP.driver` is `x86_64`-only while `coreaudiod` runs `arm64e` under `hao`), and `Maps.app` (`VectorKit`) requires Automatic Graphics Switching (`gpuswitch 2`); end-to-end fresh image rebuild validation pending.

## Revisions

- r1 2026-12-21 MacBookPro16,1 26B131 runtime fixes: WindowServer Force Touch actuator interposer, 3-slice RTLD_GLOBAL MTLCompilerService with x86_64 Intel IGC compiler plugin, and Tahoe 25G342 IO80211 compatibility wrapper for BCM4364 Wi-Fi.
