#!/bin/sh
# golden-gate-mbp161-drivers (kc-hook, after golden-gate-userspace): install Tahoe 25G342 standalone x86_64h
# AMD Navi 14, Intel UHD 630, MultitouchHID, and BridgeAudio userspace files onto System, unlinking first.
set -eu
SYS=$1
H=$(cd "$(dirname "$0")" && pwd)
SRC=$H/inputs/tahoe_mbp161_drivers/payload
PY=${OCLP_PYTHON:-python3}
[ -d "$SRC" ] || { echo "golden-gate-mbp161-drivers: missing $SRC" >&2; exit 1; }
"$PY" -I "$H/src/install_drivers.py" "$SRC" "$SYS"
