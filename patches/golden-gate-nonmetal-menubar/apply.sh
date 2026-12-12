#!/bin/sh
# golden-gate-nonmetal-menubar (post, Data volume): disable MenuBarQFA feature flag and
# seed reduceTransparency + reduceMotion defaults for non-Metal WindowServer & Setup Assistant stability.
set -eu
D="$DATA/Library/Preferences/FeatureFlags/Domain"
F="$D/MenuBar.plist"
install -d -o root -g wheel -m 755 "$D"
install -o root -g wheel -m 644 "$P/src/MenuBar.plist" "$F"
plutil -lint "$F"

for pref_dir in "$DATA/Library/Preferences" "$DATA/private/var/root/Library/Preferences"; do
  install -d -o root -g wheel -m 755 "$pref_dir"
  install -o root -g wheel -m 644 "$P/src/com.apple.universalaccess.plist" "$pref_dir/com.apple.universalaccess.plist"
  plutil -lint "$pref_dir/com.apple.universalaccess.plist"
done

SETUP_DIR="$DATA/private/var/setup/Library/Preferences"
install -d -m 755 "$SETUP_DIR"
install -m 644 "$P/src/com.apple.universalaccess.plist" "$SETUP_DIR/com.apple.universalaccess.plist"
if id -u _mbsetupuser >/dev/null 2>&1; then
  SU="$(id -u _mbsetupuser):$(id -g _mbsetupuser)"
  chown "$SU" "$SETUP_DIR" "$SETUP_DIR/com.apple.universalaccess.plist"
else
  chown root:wheel "$SETUP_DIR" "$SETUP_DIR/com.apple.universalaccess.plist"
fi
plutil -lint "$SETUP_DIR/com.apple.universalaccess.plist"
