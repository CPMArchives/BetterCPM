BetterCP/M (Standard) 1.4 System candidate for z80pack cpmsim

Use the included patched runtime. From host/BetterCPM, with Python 3, a
C compiler, make, Git and macOS codesign where applicable, run

    python3 -B tools/build_qualified_cpmsim.py --profile runtime \
      --source dependencies/z80pack-cpmsim-*.tar --output build/runtime

Return to the archive root. Use a new session directory and writable copies.
Copy the two matching cpmsim Utilities disks to driveb.dsk and drivec.dsk
in session/disks. The NOAH companion on C contains HELP.LBR.

    mkdir -p session/disks
    cp images/BetterCPM-Distribution-z80pack-332K.dsk session/disks/drivea.dsk
    cp images/BetterCPM-Work-332K.dsk session/disks/drived.dsk
    Z80="$PWD/host/BetterCPM/build/runtime/z80pack"
    PATH="$Z80/cpmsim/srctools:$PATH" "$Z80/cpmsim/cpmsim" -z -d "$PWD/session/disks"

Use VER and STAT MEM at the prompt. The default unloaded COM limit is
57,344 bytes. BYE /Y exits. Keep the original images for recovery.
