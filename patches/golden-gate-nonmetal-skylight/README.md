# golden-gate-nonmetal-skylight

Compatibility layer over OCLP's non-Metal Tahoe 26 `SkyLight` stack (`SkyLight` -> `SkyLght2` -> `SkyLightOriginal`) for macOS 27 (`26B131`):

1. Supplies the 23 macOS 27 `SkyLight` compatibility exports (`SLEvent*LocalToDesktopTransform`, `SLSDisplayGetCornerRadii`, gesture/transaction stubs, and `CFStringRef` notification constants) while re-exporting `SkyLght2`.
2. Hooks `remote_region::event_routing_location` inside `WindowServer` when a region has an inverted Y transform (`m22 < 0`), fixing inverted mouse hit-testing on non-Metal surfaces.
3. Applies four targeted x86_64 fixes to `SkyLightOriginal` (`SLSInputButtonState`, `SLSInputModKeyState` x2, and `_CPSEqualProcess`) so Dock hover/tracking and menu-bar event state work cleanly.

## Verify

- `nm -gU` on the built `SkyLight` matches all 23 compatibility exports and `otool -L` re-exports `SkyLght2`.
- `SkyLightOriginal` passes `edits/skylight-original.json` byte checks at `0x81fc3`, `0x82153`, `0x82185`, and `0x2385d2`.
- On boot, Dock hover tracking, menu-bar clicks, and inverted-Y hit-testing work under Tahoe 26 `WindowServer`.

## Validation

NEEDS VALIDATION: Not yet validated through a full image pipeline build; verified live on MacBookPro8,2 (26B131/25G342).

## Revisions

- r1 — initial non-Metal SkyLight wrapper and SkyLightOriginal binary edits for 26B131.
