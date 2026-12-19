#!/bin/sh
# opencore-mbp82 (post, right before hao-opencore): MacBookPro8,2 early display/network kexts,
# exclusive iGPU/dGPU (no-mux) hardware lock, and Darwin 27.2 DMA / USB topcase kernel patches.
set -eu
PY=${OCLP_PYTHON:-python3}
"$PY" -I "$P/src/early_kexts.py" "$SYS" "$ESP" "$P/src/early-kexts.txt"
"$PY" -I "$P/src/mbp82_kernel_patches.py" "$ESP" "" "${DATA:-}"
plutil -lint "$ESP/EFI/OC/config.plist"
