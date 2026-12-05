#!/bin/sh
# golden-gate-bk-touch-stub (kc-hook): install /usr/lib/libbk_touch_stub.dylib and chain it onto
# /usr/lib/dss_shim.dylib via LC_LOAD_DYLIB (preserving windowserver_filter.dylib).
#   kc-hook.sh SYSTEM_MOUNT     env OCLP_PYTHON
set -eu
S=${1:?System mount}
H=$(cd "$(dirname "$0")" && pwd)
P=$(cd "$H/.." && pwd)
DSS="$S/usr/lib/dss_shim.dylib"
LIB="/usr/lib/libbk_touch_stub.dylib"

[ -f "$DSS" ] || { echo "ERROR: $DSS missing" >&2; exit 1; }

W=$(mktemp -d /private/var/tmp/bk-touch-stub.XXXXXX)
trap 'rm -rf "$W"' EXIT

SHIM_SRC=${BK_TOUCH_STUB_DYLIB:-$H/inputs/bk_touch_stub/libbk_touch_stub.dylib}
if [ ! -f "$SHIM_SRC" ]; then
  "$P/build/make" "$W/libbk_touch_stub.dylib"
  SHIM_SRC="$W/libbk_touch_stub.dylib"
fi

# Chain via upstream edit-engine (macho.add-dylib)
"${OCLP_PYTHON:?}" -I "$P/../../tools/edit-engine/edit-engine" apply "$P/edits/dss-shim.json" "$DSS" "$W/dss_shim.dylib" --sign

put() { chflags noschg,nouchg,norestricted "$3" 2>/dev/null || true; rm -f "$3"; install -o root -g wheel -m "$1" "$2" "$3"; chflags restricted "$3"; }
install -d -m 755 "$S/usr/lib"
put 755 "$SHIM_SRC" "$S$LIB"
put 755 "$W/dss_shim.dylib" "$DSS"
shasum -a 256 "$S$LIB" "$DSS"
