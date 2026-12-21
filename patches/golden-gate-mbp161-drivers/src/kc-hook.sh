#!/bin/sh
set -eu
SYS=$1
H=$(cd "$(dirname "$0")" && pwd)
SRC=$H/inputs/tahoe_mbp161_drivers/payload
PY=${OCLP_PYTHON:-python3}
[ -d "$SRC" ] || { echo "golden-gate-mbp161-drivers: missing $SRC" >&2; exit 1; }
if [ -f "$H/install_drivers.py" ]; then HELPER="$H/install_drivers.py"; else HELPER="$H/src/install_drivers.py"; fi
"$PY" -I -B "$HELPER" "$SRC" "$SYS"
