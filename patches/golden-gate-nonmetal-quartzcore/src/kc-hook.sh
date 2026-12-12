#!/bin/sh
# golden-gate-nonmetal-quartzcore (kc-hook): stage Tahoe 26 QuartzCore as QuartzCor2 if not yet
# renamed, install the 13-export / 14-method macOS 27 QuartzCore wrapper in front of it, and
# install Seatbelt-safe libNonMetalHelloFix.dylib in the same QuartzCore.framework/Versions/A folder.
#   kc-hook.sh SYSTEM_MOUNT     env OCLP_PYTHON
set -eu
S=${1:?System mount}
H=$(cd "$(dirname "$0")" && pwd)
PY=${OCLP_PYTHON:-python3}
QC_DIR="$S/System/Library/Frameworks/QuartzCore.framework/Versions/A"
QC_BIN="$QC_DIR/QuartzCore"
QC2_BIN="$QC_DIR/QuartzCor2"
HELLO_BIN="$QC_DIR/libNonMetalHelloFix.dylib"

W=$(mktemp -d /private/var/tmp/nonmetal-quartzcore.XXXXXX)
trap 'rm -rf "$W"' EXIT

if [ -f "$H/inputs/nonmetal_quartzcore/QuartzCor2" ]; then
  cp "$H/inputs/nonmetal_quartzcore/QuartzCor2" "$W/QuartzCor2"
elif [ -f "$QC2_BIN" ]; then
  cp "$QC2_BIN" "$W/QuartzCor2"
elif [ -f "$QC_BIN" ]; then
  cp "$QC_BIN" "$W/QuartzCor2"
  "$PY" -I "$H/set_install_name.py" "$W/QuartzCor2" \
    /System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCore \
    /System/Library/Frameworks/QuartzCore.framework/Versions/A/QuartzCor2
  codesign --force --sign - "$W/QuartzCor2"
else
  echo "ERROR: Tahoe QuartzCore/QuartzCor2 donor binary not found" >&2
  exit 1
fi

SHIM_SRC=${NONMETAL_QUARTZCORE_SHIM:-$H/inputs/nonmetal_quartzcore}
[ -f "$SHIM_SRC" ] || SHIM_SRC="$H/inputs/nonmetal_quartzcore/QuartzCore"
if [ ! -f "$SHIM_SRC" ]; then
  [ -x "$H/../build/make" ] || { echo "ERROR: staged nonmetal_quartzcore shim missing in $H/inputs" >&2; exit 1; }
  "$H/../build/make" "$W/QuartzCor2" "$W/QuartzCore"
  SHIM_SRC="$W/QuartzCore"
fi

HELLO_SRC=${NONMETAL_HELLO_FIX_SHIM:-$H/inputs/nonmetal_hello_fix}
[ -f "$HELLO_SRC" ] || HELLO_SRC="$H/inputs/nonmetal_hello_fix/libNonMetalHelloFix.dylib"
if [ ! -f "$HELLO_SRC" ]; then
  [ -x "$H/../build/make-hello-fix" ] || { echo "ERROR: staged nonmetal_hello_fix dylib missing in $H/inputs" >&2; exit 1; }
  "$H/../build/make-hello-fix" "$W/libNonMetalHelloFix.dylib"
  HELLO_SRC="$W/libNonMetalHelloFix.dylib"
fi

put() { chflags noschg,nouchg,norestricted "$3" 2>/dev/null || true; rm -f "$3"; install -o root -g wheel -m "$1" "$2" "$3"; chflags restricted "$3"; }
put 755 "$W/QuartzCor2" "$QC2_BIN"
put 755 "$SHIM_SRC" "$QC_BIN"
put 755 "$HELLO_SRC" "$HELLO_BIN"
shasum -a 256 "$QC2_BIN" "$QC_BIN" "$HELLO_BIN"
