# golden-gate-nonmetal-menubar

Installs `/Library/Preferences/FeatureFlags/Domain/MenuBar.plist` (`MenuBarQFA.Enabled = false`) on the Data volume so the macOS 27 menu bar renders reliably under Tahoe 26 non-Metal `WindowServer`.

## Verify

- `plutil -lint /Library/Preferences/FeatureFlags/Domain/MenuBar.plist` succeeds.
- `defaults read /Library/Preferences/FeatureFlags/Domain/MenuBar.plist` shows `MenuBarQFA = { Enabled = 0; }`.

## Validation

NEEDS VALIDATION: Not yet validated through a full image pipeline build; verified live on MacBookPro8,2 (26B131/25G342).

## Revisions
- r3 2026-12-18 Set `reduceTransparency=false` and `reduceMotion=false` to match verified hardware-accelerated non-Metal `GL9MSetup` rendering on `MacBookPro8,2`.

- r2 2026-12-12 Seed reduceTransparency=true and reduceMotion=true universalaccess preferences for System, root, and _mbsetupuser.
- r1 — initial MenuBarQFA feature-flag recipe for non-Metal graphics.
