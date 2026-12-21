#!/bin/sh
set -eu
PY=${OCLP_PYTHON:-python3}
"$PY" -I -B "$P/src/verify_t2_bootkc.py" "$SYS"
"$PY" -I -B "$P/src/mbp161_efi.py" "$ESP" "$P/inputs/oclp_source"
plutil -lint "$ESP/EFI/OC/config.plist"
