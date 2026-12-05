#!/bin/sh
# golden-gate-nonmetal-accel-fix (post, before hao-opencore): install NonMetalAccelFix.kext into ESP
# and register it immediately after Lilu.kext in EFI/OC/config.plist.
set -eu
PY=${OCLP_PYTHON:-python3}
KEXT_SRC=${NONMETAL_ACCEL_KEXT:-$P/inputs/nonmetal_accel_fix/NonMetalAccelFix.kext}
"$PY" -I "$P/src/install_kext.py" "$ESP" "$KEXT_SRC"
plutil -lint "$ESP/EFI/OC/config.plist"
