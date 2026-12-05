#!/bin/sh
# opencore-mbp82 (post, right before hao-opencore): MacBookPro8,2 early display/network kexts
# and Darwin 27.2 sub-4GB DMA / USB topcase kernel patches in OpenCore config.plist.
set -eu
PY=${OCLP_PYTHON:-python3}
"$PY" -I "$P/src/early_kexts.py" "$SYS" "$ESP" "$P/src/early-kexts.txt"
"$PY" -I "$P/src/mbp82_kernel_patches.py" "$ESP"
plutil -lint "$ESP/EFI/OC/config.plist"
