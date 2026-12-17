BetterCP/M (Standard) 1.4 Utilities candidate for {platform}

Use writable copies with the matching System disk in A. Mount the two
images from images/{platform} as follows.

    B   {primary}
    C   {companion}

Use a separate work disk. Keep NOAH.COM with NOAH.OVL. To check both
disks from A, run B0:XSUB /VER and C0:COMPARE /VER. For submitted
program input put B0:XSUB B0: at the start of the submitted job.
BATCHIO.RSX must match this platform. The cpmsim companion also supplies
HELP.LBR. The TRS-80 System disks carry their own HELP library.
