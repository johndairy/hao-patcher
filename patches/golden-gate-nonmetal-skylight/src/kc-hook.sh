#!/bin/sh
# golden-gate-nonmetal-skylight (kc-hook): stage OCLP's SkyLight as SkyLght2 if not yet renamed,
# rewrite its internal QuartzCore target path to QuartzCor2, apply the 4 SkyLightOriginal binary
# edits, and install the macOS 27 SkyLight wrapper in front.
#   kc-hook.sh SYSTEM_MOUNT     env OCLP_PYTHON
set -eu
S=${1:?System mount}
H=$(cd "$(dirname "$0")" && pwd)
PY=${OCLP_PYTHON:-python3}
SL_DIR="$S/System/Library/PrivateFrameworks/SkyLight.framework/Versions/A"
SL_BIN="$SL_DIR/SkyLight"
SL_ORIG="$SL_DIR/SkyLightOriginal"
SL_WRAP="$SL_DIR/SkyLght2"

[ -f "$SL_ORIG" ] || { echo "ERROR: OCLP SkyLightOriginal missing in $SL_DIR" >&2; exit 1; }

W=$(mktemp -d /private/var/tmp/nonmetal-skylight.XXXXXX)
trap 'rm -rf "$W"' EXIT

# 1. Stage OCLP's SkyLight wrapper as SkyLght2 and point _CG9M_ResolveQuartzCore at QuartzCor2
if [ -f "$SL_WRAP" ]; then
  cp "$SL_WRAP" "$W/SkyLght2"
else
  [ -f "$SL_BIN" ] || { echo "ERROR: OCLP SkyLight missing in $SL_DIR" >&2; exit 1; }
  cp "$SL_BIN" "$W/SkyLght2"
  "$PY" -I "$H/set_install_name.py" "$W/SkyLght2" \
    /System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLight \
    /System/Library/PrivateFrameworks/SkyLight.framework/Versions/A/SkyLght2
fi
"$PY" -I - "$W/SkyLght2" << 'PY_QC2'
import sys
from pathlib import Path
p = Path(sys.argv[1])
old = b"/System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCore\x00"
new = b"/System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCor2\x00"
buf = p.read_bytes()
if old in buf:
    buf = buf.replace(old, new)
    p.write_bytes(buf)
assert new in buf and old not in buf, f"QuartzCor2 target string missing in {p}"
PY_QC2
codesign --force --sign - "$W/SkyLght2"

# 2. Apply the 4 verified x86_64 edits to SkyLightOriginal
EDITS="$H/skylight-original.json"
[ -f "$EDITS" ] || EDITS="$H/../edits/skylight-original.json"
"$PY" -I "$H/apply_skylight_edits.py" "$SL_ORIG" "$W/SkyLightOriginal" "$EDITS"
codesign --force --sign - --preserve-metadata=identifier,entitlements,flags,runtime "$W/SkyLightOriginal"

# 3. Install prebuilt SkyLight shim (fallback to build/make only if running from full checkout)
SHIM_SRC=${NONMETAL_SKYLIGHT_SHIM:-$H/inputs/nonmetal_skylight}
[ -f "$SHIM_SRC" ] || SHIM_SRC="$H/inputs/nonmetal_skylight/SkyLight"
if [ ! -f "$SHIM_SRC" ]; then
  [ -x "$H/../build/make" ] || { echo "ERROR: staged nonmetal_skylight shim missing in $H/inputs" >&2; exit 1; }
  "$H/../build/make" "$W/SkyLght2" "$W/SkyLightOriginal" "$W/SkyLight"
  SHIM_SRC="$W/SkyLight"
fi

put() { chflags noschg,nouchg,norestricted "$3" 2>/dev/null || true; rm -f "$3"; install -o root -g wheel -m "$1" "$2" "$3"; chflags restricted "$3"; }
put 755 "$W/SkyLght2" "$SL_WRAP"
put 755 "$W/SkyLightOriginal" "$SL_ORIG"
put 755 "$SHIM_SRC" "$SL_BIN"
shasum -a 256 "$SL_WRAP" "$SL_ORIG" "$SL_BIN"
