#!/bin/sh
set -eu
D=$1
if [ -z "$D" ] || [ "$D" = "/" ]; then echo "ERROR: refusing invalid Data mount: $D" >&2; exit 1; fi
H=$(cd "$(dirname "$0")" && pwd)
install -d -o root -g wheel -m 0755 "$D/Library/LaunchDaemons" "$D/Library/LaunchAgents"
install -o root -g wheel -m 0644 "$H/src/local.hao.mbp161-gpuswitch.plist" "$D/Library/LaunchDaemons/local.hao.mbp161-gpuswitch.plist"
install -o root -g wheel -m 0644 "$H/src/local.hao.about-mac-model.plist" "$D/Library/LaunchAgents/local.hao.about-mac-model.plist"
