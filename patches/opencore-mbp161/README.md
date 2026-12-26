# opencore-mbp161

Verifies T2 `BootKC` closure and adds `CryptexFixup.kext`, `AMFIPass.kext`, and `-crypt_force_avx -no_compat_check` while keeping T2 `AppleVTD` enabled.

## Verify

- python3 -I patches/opencore-mbp161/src/verify_t2_bootkc.py validates the MacBookPro16,1 OpenCore config and T2 BootKC settings.
- EFI/OC/config.plist carries CryptexFixup, AMFIPass, -crypt_force_avx, and keeps T2 AppleVTD enabled.

## Validation

NEEDS VALIDATION: Boot-tested on physical `MacBookPro16,1` (`Mac-E1008331FDC96864`, Core i9-9980HK, UHD 630 + Radeon Pro 5500M, `26B131` with `25G342` donor, 2026-12-23): boots cleanly to the desktop with full dual-GPU Metal acceleration, Force Touch trackpad, Touch Bar, `BCM4364` (`en0`) Wi-Fi scanning/association and Control Center menu bar item, and `MacBook Pro (16-inch, 2019)` in About This Mac. Known limitations: internal T2 speakers remain silent (`BridgeAudioSP.driver` is `x86_64`-only while `coreaudiod` runs `arm64e` under `hao`), and `Maps.app` (`VectorKit`) requires Automatic Graphics Switching (`gpuswitch 2`); end-to-end fresh image rebuild validation pending.

## Revisions

- r2 2026-12-25 Support exclusive `HAO_GPU_MODE` (`dgpu` vs `igpu`) OpenCore NVRAM mux policy, Navi 14 PCI disablement, and `AppleMuxControl2` BootKC exclusion.
- r1 2026-12-21 OpenCore T2 AVX2 cryptex configuration for MacBookPro16,1 verified statically; full desktop boot validation pending.
