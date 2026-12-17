; Fixed CCS qualification map. BIO_DRIVE is the logical slot. Unit 0
; stays on the raw reader. P and A use disjoint 80-track slices of unit 15.
        CP 80
        JP NC,Z_BADIX
        LD B,A
        LD A,(BIO_DRIVE)
        OR A
        LD A,B
        JR NZ,Z_FIRSTSLICE
        ADD A,80
Z_FIRSTSLICE:
        LD (ZP_TRACK),A
