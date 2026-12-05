#!/bin/sh
# golden-gate-mbp82-gpuswitch (post, Data volume): one-time LaunchDaemon that locks MacBookPro8,2
# graphics switching to integrated HD 3000 (pmset -a gpuswitch 0) until changed by the user.
set -eu
L="$DATA/Library/LaunchDaemons/local.hao.mbp82-gpuswitch.plist"
install -d -o root -g wheel -m 755 "$DATA/Library/LaunchDaemons"
install -o root -g wheel -m 644 "$P/src/local.hao.mbp82-gpuswitch.plist" "$L"
plutil -lint "$L"
