# golden-gate-bk-touch-stub

Provides a minimal `BKSHIDServices` / `BKTouchDeliveryObservation` BoardServices listener inside `WindowServer` so macOS 27 ExtensionKit panes (System Settings subpanes, Control Center extensions) connect cleanly under Tahoe 26 `WindowServer`.

Packaged as `/usr/lib/libbk_touch_stub.dylib` and chained onto `/usr/lib/dss_shim.dylib` via `macho.add-dylib` so upstream `golden-gate-windowserver-filter` (`windowserver_filter.dylib`) remains intact.

## Verify

- `otool -L /usr/lib/dss_shim.dylib` lists `/usr/lib/libbk_touch_stub.dylib` alongside `/usr/lib/windowserver_filter.dylib`.
- `nm -gU /usr/lib/libbk_touch_stub.dylib` exports `_OBJC_CLASS_$_D27TouchDeliveryStub`.
- System Settings ExtensionKit panes open without timing out on `BKTouchDeliveryObservation`.

## Validation

NEEDS VALIDATION: Not yet validated through a full image pipeline build; verified live on MacBookPro8,2 (26B131/25G342).

## Revisions

- r1 — initial BackBoard touch-delivery observation IPC stub chained through dss_shim.dylib.
