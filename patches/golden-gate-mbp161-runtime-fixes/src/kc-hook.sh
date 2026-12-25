#!/bin/sh
set -eu
S=${1:?System mount}
if [ "$S" = "/" ]; then echo "ERROR: refusing to patch /" >&2; exit 1; fi
H=$(cd "$(dirname "$0")" && pwd)
PY=${OCLP_PYTHON:-python3}
WSF="$S/usr/lib/windowserver_filter.dylib"
LIB="/usr/lib/m161_act.dylib"
MTL="$S/System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService"
STUBS="$S/usr/lib/hao/stub-identities"
ACT_SRC=${MBP161_ACTUATOR_SHIM:-$H/inputs/mbp161_actuator_shim}
[ -f "$ACT_SRC" ] || ACT_SRC="$H/inputs/mbp161_actuator_shim/m161_act.dylib"
MTL_SRC=${MBP161_MTLCOMPILER_SERVICE:-$H/inputs/mbp161_mtlcompiler_service}
[ -f "$MTL_SRC" ] || MTL_SRC="$H/inputs/mbp161_mtlcompiler_service/MTLCompilerService"
IOT_SRC=${MBP161_IO80211_TAHOE:-$H/inputs/mbp161_io80211_tahoe}
[ -f "$IOT_SRC" ] || IOT_SRC="$H/inputs/mbp161_io80211_tahoe/IO80211Tahoe.dylib"
IOC_SRC=${MBP161_IO80211_COMPAT:-$H/inputs/mbp161_io80211_compat}
[ -f "$IOC_SRC" ] || IOC_SRC="$H/inputs/mbp161_io80211_compat/IO80211"
W=$(mktemp -d /private/var/tmp/mbp161-runtime-fixes.XXXXXX)
trap 'rm -rf "$W"' EXIT
IDENTIFIER=$(codesign -dv "$WSF" 2>&1 | sed -n 's/^Identifier=//p')
"$PY" -I "$H/add_load_dylib.py" "$WSF" "$W/windowserver_filter.dylib" "$LIB"
if [ -n "$IDENTIFIER" ]; then
  codesign -f -s - -i "$IDENTIFIER" --preserve-metadata=entitlements,flags,runtime "$W/windowserver_filter.dylib"
else
  codesign -f -s - --preserve-metadata=entitlements,flags,runtime "$W/windowserver_filter.dylib"
fi
put() {
  chflags noschg,nouchg,norestricted "$3" 2>/dev/null || true
  rm -f "$3"
  install -o root -g wheel -m "$1" "$2" "$3"
  chflags restricted "$3"
}
install -d -m 755 "$S/usr/lib" "$S/System/Library/PrivateFrameworks/IO80211.framework/Versions/A"
put 755 "$ACT_SRC" "$S$LIB"
put 755 "$W/windowserver_filter.dylib" "$WSF"
put 755 "$MTL_SRC" "$MTL"
put 755 "$IOT_SRC" "$S/System/Library/PrivateFrameworks/IO80211.framework/Versions/A/IO80211Tahoe.dylib"
put 755 "$IOC_SRC" "$S/System/Library/PrivateFrameworks/IO80211.framework/Versions/A/IO80211"
IGC_SRC=${MBP161_IGC_PLUGIN:-$H/inputs/mbp161_igc_plugin}
[ -f "$IGC_SRC" ] || IGC_SRC="$H/inputs/mbp161_igc_plugin/libMTLIGCCompilerPlugin.dylib"
put 755 "$IGC_SRC" "$S/System/Library/Extensions/AppleIntelGraphicsShared.bundle/Contents/MacOS/libMTLIGCCompilerPlugin.dylib"
chflags noschg,nouchg,norestricted "$STUBS" 2>/dev/null || true
grep -v "System/Library/Frameworks/Metal.framework/Versions/A/XPCServices/MTLCompilerService.xpc/Contents/MacOS/MTLCompilerService" "$STUBS" > "$W/stub-identities" || true
cat "$W/stub-identities" > "$STUBS"
"$PY" -I "$H/stub_line.py" "$MTL" "$STUBS"
LC_ALL=C sort -u "$STUBS" -o "$STUBS"
chown root:wheel "$STUBS"
chmod 644 "$STUBS"
shasum -a 256 "$S$LIB" "$WSF" "$MTL" "$S/System/Library/PrivateFrameworks/IO80211.framework/Versions/A/IO80211Tahoe.dylib" "$S/System/Library/PrivateFrameworks/IO80211.framework/Versions/A/IO80211" "$STUBS"
