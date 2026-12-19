# golden-gate-nonmetal-skylight

Compatibility layer over OCLP's non-Metal Tahoe 26 `SkyLight` stack (`SkyLight` -> `SkyLght2` -> `SkyLightOriginal`) for macOS 27 (`26B131`):

1. Supplies the 23 macOS 27 `SkyLight` compatibility exports (`SLEvent*LocalToDesktopTransform`, `SLSDisplayGetCornerRadii`, gesture/transaction stubs, and `CFStringRef` notification constants) while re-exporting `SkyLght2`.
2. Hooks `remote_region::event_routing_location` inside `WindowServer` when a region has an inverted Y transform (`m22 < 0`), fixing inverted mouse hit-testing on non-Metal surfaces.
3. Guards `SkyLightOriginal`'s 7-slot `CompositorSW` blitter selector table (`0x57cd10`, UUID-verified in memory so `SkyLght2::_UUIDMatches` remains intact) to cleanly skip bitmap tiles with a `NULL` source or destination buffer instead of segfaulting `WindowServer` during Fast User Switch.
4. Applies four targeted x86_64 fixes to `SkyLightOriginal` (`SLSInputButtonState`, `SLSInputModKeyState` x2, and `_CPSEqualProcess`) so Dock hover/tracking and menu-bar event state work cleanly.

## Verify

- `nm -gU` on the built `SkyLight` matches all 23 compatibility exports and `otool -L` re-exports `SkyLght2`.
- `SkyLightOriginal` passes `edits/skylight-original.json` byte checks at `0x81fc3`, `0x82153`, `0x82185`, and `0x2385d2`.
- On boot, Dock hover tracking, menu-bar clicks, inverted-Y hit-testing, and `_mbsetupuser` -> console Fast User Switch work without `WindowServer` crashing in `CompositorSW`.

## Validation

NEEDS VALIDATION: Not yet validated through a full image pipeline build; verified live on MacBookPro8,2 (26B131/25G342).

## Revisions
- r3 2026-12-18 Add 180-second `GL9MSetup` (`SkyLght2`) late-attach watchdog and early `_CG9M_PatchDisplayAccelerator` hook in `WindowServer` so slow external USB boots do not drop into unaccelerated `CompositorSW` after 17 seconds.

- r2 — add WindowServer CompositorSW NULL-buffer blitter guard (0x57cd10, 7 slots) to `skylight_shim.c` to prevent Fast User Switch SIGSEGV.
- r1 — initial non-Metal SkyLight wrapper and SkyLightOriginal binary edits for 26B131.
