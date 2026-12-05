#!/bin/sh
# golden-gate-nonmetal-menubar (post, Data volume): disable MenuBarQFA feature flag for
# non-Metal Tahoe 26 WindowServer menu bar rendering stability.
set -eu
D="$DATA/Library/Preferences/FeatureFlags/Domain"
F="$D/MenuBar.plist"
install -d -o root -g wheel -m 755 "$D"
install -o root -g wheel -m 644 "$P/src/MenuBar.plist" "$F"
plutil -lint "$F"
