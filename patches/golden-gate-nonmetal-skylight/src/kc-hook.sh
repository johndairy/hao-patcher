#!/bin/sh
# golden-gate-nonmetal-skylight (kc-hook): stage OCLP's SkyLight as SkyLght2 if not yet renamed,
# apply the 4 SkyLightOriginal binary edits, and install the macOS 27 SkyLight wrapper in front.
#   kc-hook.sh SYSTEM_MOUNT     env OCLP_PYTHON
set -eu
S=${1:?System mount}
H=$(cd "$(dirname "$0")" && pwd)
P=$(cd "$H/.." && pwd)
SL_DIR="$S/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A"
SL_BIN="$SL_DIR/SkyLight"
SL_ORIG="$SL_DIR/SkyLightOriginal"
SL_WRAP="$SL_DIR/SkyLght2"

[ -f "$SL_ORIG" ] || { echo "ERROR: OCLP SkyLightOriginal missing in $SL_DIR" >&2; exit 1; }

W=$(mktemp -d /private/var/tmp/nonmetal-skylight.XXXXXX)
trap 'rm -rf "$W"' EXIT

# 1. Stage OCLP's SkyLight wrapper as SkyLght2 if not already staged
if [ -f "$SL_WRAP" ]; then
  cp "$SL_WRAP" "$W/SkyLght2"
else
  [ -f "$SL_BIN" ] || { echo "ERROR: OCLP SkyLight missing in $SL_DIR" >&2; exit 1; }
  cp "$SL_BIN" "$W/SkyLght2"
  install_name_tool -id /System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLght2 "$W/SkyLght2"
  codesign --force --sign - "$W/SkyLght2"
fi

# 2. Apply the 4 verified x86_64 edits to SkyLightOriginal
"${OCLP_PYTHON:?}" -I "$H/apply_skylight_edits.py" "$SL_ORIG" "$W/SkyLightOriginal" "$P/edits/skylight-original.json"
codesign --force --sign - --preserve-metadata=identifier,entitlements,flags,runtime "$W/SkyLightOriginal"

# 3. Install prebuilt SkyLight shim (or build from source)
SHIM_SRC=${NONMETAL_SKYLIGHT_SHIM:-$H/inputs/nonmetal_skylight/SkyLight}
if [ ! -f "$SHIM_SRC" ]; then
  "$P/build/make" "$W/SkyLght2" "$W/SkyLightOriginal" "$W/SkyLight"
  SHIM_SRC="$W/SkyLight"
fi

put() { chflags noschg,nouchg,norestricted "$3" 2>/dev/null || true; rm -f "$3"; install -o root -g wheel -m "$1" "$2" "$3"; chflags restricted "$3"; }
put 755 "$W/SkyLght2" "$SL_WRAP"
put 755 "$W/SkyLightOriginal" "$SL_ORIG"
put 755 "$SHIM_SRC" "$SL_BIN"
shasum -a 256 "$SL_WRAP" "$SL_ORIG" "$SL_BIN"
