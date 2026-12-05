#!/bin/sh
# golden-gate-bk-touch-stub (kc-hook): install /usr/lib/libbk_touch_stub.dylib and chain it onto
# /usr/lib/dss_shim.dylib via LC_LOAD_DYLIB (preserving windowserver_filter.dylib).
#   kc-hook.sh SYSTEM_MOUNT     env OCLP_PYTHON
set -eu
S=${1:?System mount}
H=$(cd "$(dirname "$0")" && pwd)
PY=${OCLP_PYTHON:-python3}
DSS="$S/usr/lib/dss_shim.dylib"
LIB="/usr/lib/libbk_touch_stub.dylib"

[ -f "$DSS" ] || { echo "ERROR: $DSS missing" >&2; exit 1; }

W=$(mktemp -d /private/var/tmp/bk-touch-stub.XXXXXX)
trap 'rm -rf "$W"' EXIT

SHIM_SRC=${BK_TOUCH_STUB_DYLIB:-$H/inputs/bk_touch_stub}
[ -f "$SHIM_SRC" ] || SHIM_SRC="$H/inputs/bk_touch_stub/libbk_touch_stub.dylib"
if [ ! -f "$SHIM_SRC" ]; then
  [ -x "$H/../build/make" ] || { echo "ERROR: staged bk_touch_stub dylib missing in $H/inputs" >&2; exit 1; }
  "$H/../build/make" "$W/libbk_touch_stub.dylib"
  SHIM_SRC="$W/libbk_touch_stub.dylib"
fi

IDENTIFIER=$(codesign -dv "$DSS" 2>&1 | sed -n 's/^Identifier=//p')
"$PY" -I "$H/add_load_dylib.py" "$DSS" "$W/dss_shim.dylib" "$LIB"
codesign -f -s - ${IDENTIFIER:+-i "$IDENTIFIER"} --preserve-metadata=entitlements,flags,runtime "$W/dss_shim.dylib"

put() { chflags noschg,nouchg,norestricted "$3" 2>/dev/null || true; rm -f "$3"; install -o root -g wheel -m "$1" "$2" "$3"; chflags restricted "$3"; }
install -d -m 755 "$S/usr/lib"
put 755 "$SHIM_SRC" "$S$LIB"
put 755 "$W/dss_shim.dylib" "$DSS"
shasum -a 256 "$S$LIB" "$DSS"
