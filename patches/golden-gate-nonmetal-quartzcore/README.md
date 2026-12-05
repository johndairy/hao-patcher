# golden-gate-nonmetal-quartzcore

Re-exports Tahoe 26's non-Metal `QuartzCore` (installed as `QuartzCor2`) under `/System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCore` while supplying the 13 C/constant symbols and 14 Objective-C methods introduced in macOS 27 (`26B131`).

## Verify

- `nm -gU` on the built `QuartzCore` exports all 13 macOS 27 C/constant symbols and `otool -L` re-exports `QuartzCor2`.
- Launching macOS 27 AppKit/SwiftUI apps under Tahoe 26 `QuartzCore` resolves `CALayer`, `CADisplay`, `CAContext`, `CASDFLayer`, and `CASDFKeyFillHighlightEffect` selectors without unrecognized-selector crashes.

## Validation

NEEDS VALIDATION: Not yet validated through a full image pipeline build; verified live on MacBookPro8,2 (26B131/25G342).

## Revisions

- r1 — initial QuartzCore compatibility shim for non-Metal macOS 27 graphics.
