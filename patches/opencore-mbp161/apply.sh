#!/bin/sh
# opencore-mbp161 (post, right before hao-opencore): verify T2 BootKC closure, inject CryptexFixup + AMFIPass
# for AVX2 Coffee Lake, and set T2 VT-d-safe Darwin 27 boot-args.
set -eu
PY=${OCLP_PYTHON:-python3}
"$PY" -I "$P/src/verify_t2_bootkc.py" "$SYS"
"$PY" -I "$P/src/mbp161_efi.py" "$ESP" "$P/inputs/oclp_source"
plutil -lint "$ESP/EFI/OC/config.plist"
