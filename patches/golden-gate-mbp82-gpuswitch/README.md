# golden-gate-mbp82-gpuswitch

Installs a one-time LaunchDaemon (`local.hao.mbp82-gpuswitch.plist`) on the Data volume that runs `pmset -a gpuswitch 0` on first boot of a dual-GPU `MacBookPro8,2` and records `/private/var/db/.hao-mbp82-gpuswitch` so user changes afterward are preserved.

Keeping the system on integrated Intel HD 3000 by default avoids thermal cycling and mux switching instability on 2011 15-inch Radeon HD 6490M boards.

## Verify

- `plutil -lint /Library/LaunchDaemons/local.hao.mbp82-gpuswitch.plist` succeeds.
- After first boot, `pmset -g | grep gpuswitch` reports `0` and `/private/var/db/.hao-mbp82-gpuswitch` exists.

## Validation

NEEDS VALIDATION: Not yet validated through a full image pipeline build; verified live on MacBookPro8,2 (26B131/25G342).

## Revisions

- r2 2026-12-12 Mark experiment (excluded from default mbp82-26B131 product set) so pmset gpuswitch does not race displaypolicyd during first boot.
- r1 — initial one-time integrated-GPU default daemon for MacBookPro8,2.
