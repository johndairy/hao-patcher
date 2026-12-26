#!/bin/sh
set -eu
D="${DATA:-${1:-}}"
if [ -z "$D" ] || [ "$D" = "/" ]; then
    echo "ERROR: refusing invalid Data mount: $D" >&2
    exit 1
fi
case "${HAO_GPU_MODE:-dgpu}" in
    igpu) GPUSW="0" ;;
    dgpu|"") GPUSW="1" ;;
    *) echo "ERROR: unsupported HAO_GPU_MODE=${HAO_GPU_MODE:-}" >&2; exit 1 ;;
esac
H="${P:-$(cd "$(dirname "$0")" && pwd)}"
if [ -d "$H/src" ]; then
    SRC="$H/src"
else
    SRC="$H"
fi
install_root_644() {
    if [ "${HAO_TEST_NONROOT:-}" = "1" ]; then
        install -m 0644 "$1" "$2"
    else
        install -o root -g wheel -m 0644 "$1" "$2"
    fi
}
for DIR in \
    "$D/Library/LaunchDaemons" \
    "$D/Library/LaunchAgents" \
    "$D/Library/Preferences" \
    "$D/Library/Preferences/FeatureFlags/Domain" \
    "$D/private/var/root/Library/Preferences"; do
    if [ ! -d "$DIR" ]; then
        mkdir -p "$DIR"
        [ "${HAO_TEST_NONROOT:-}" = "1" ] || chown root:wheel "$DIR"
        chmod 0755 "$DIR"
    fi
done
install_root_644 "$SRC/local.hao.mbp161-gpuswitch.plist" "$D/Library/LaunchDaemons/local.hao.mbp161-gpuswitch.plist"
install_root_644 "$SRC/local.hao.about-mac-model.plist" "$D/Library/LaunchAgents/local.hao.about-mac-model.plist"
install_root_644 "$SRC/LoginUIKit.plist" "$D/Library/Preferences/FeatureFlags/Domain/LoginUIKit.plist"
for F in \
    "$D/Library/Preferences/com.apple.loginwindow.plist" \
    "$D/Library/Preferences/com.apple.SecurityAgent.plist" \
    "$D/private/var/root/Library/Preferences/com.apple.loginwindow.plist" \
    "$D/private/var/root/Library/Preferences/com.apple.SecurityAgent.plist"; do
    [ -f "$F" ] || plutil -create xml1 "$F"
    plutil -replace "_NSSolariumEnabled" -bool NO "$F"
    plutil -replace "NSSolariumEnabled" -bool NO "$F"
    plutil -replace "_NSGlassEnabled" -bool NO "$F"
    plutil -replace "NSGlassEnabled" -bool NO "$F"
    plutil -replace "SolariumEnabled" -bool NO "$F"
    [ "${HAO_TEST_NONROOT:-}" = "1" ] || chown root:wheel "$F"
    chmod 0644 "$F"
    plutil -lint "$F" >/dev/null
done
PMF="$D/Library/Preferences/com.apple.PowerManagement.plist"
cat <<'EOF' > "$PMF"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>AC Power</key>
	<dict>
		<key>Disk Sleep Timer</key>
		<integer>10</integer>
		<key>Display Sleep Timer</key>
		<integer>10</integer>
		<key>Display Sleep Uses Dim</key>
		<integer>1</integer>
		<key>GPUSwitch</key>
		<integer>1</integer>
		<key>System Sleep Timer</key>
		<integer>0</integer>
		<key>Wake On LAN</key>
		<integer>1</integer>
	</dict>
	<key>Battery Power</key>
	<dict>
		<key>Disk Sleep Timer</key>
		<integer>10</integer>
		<key>Display Sleep Timer</key>
		<integer>5</integer>
		<key>Display Sleep Uses Dim</key>
		<integer>1</integer>
		<key>GPUSwitch</key>
		<integer>1</integer>
		<key>ReduceBrightness</key>
		<integer>1</integer>
		<key>System Sleep Timer</key>
		<integer>0</integer>
		<key>Wake On LAN</key>
		<integer>0</integer>
	</dict>
	<key>SystemPowerSettings</key>
	<dict>
		<key>Update DarkWakeBG Setting</key>
		<true/>
	</dict>
</dict>
</plist>
EOF
plutil -replace "AC Power.GPUSwitch" -integer "$GPUSW" "$PMF"
plutil -replace "Battery Power.GPUSwitch" -integer "$GPUSW" "$PMF"
[ "${HAO_TEST_NONROOT:-}" = "1" ] || chown root:wheel "$PMF"
chmod 0644 "$PMF"
plutil -lint "$PMF" >/dev/null
