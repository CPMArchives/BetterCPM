; Fixed CCS qualification map. BIO_DRIVE is the logical slot. Unit 0
; stays on the raw reader. P and A use disjoint 80-track slices of unit 15.
; @saved@
        ; The installed 512-byte format has 160 tracks. The two 256-byte
        ; formats have 80. Reject before adding the upper slice offset.
        CP 80
        JR C,Z_SLICE
        CP 160
        JP NC,Z_BADIX
        BIT 1,(IX+18)
        JP Z,Z_BADIX
Z_SLICE:
; @fixed@
        CP 80
        JP NC,Z_BADIX
; @end-saved@
        LD B,A
        LD A,(BIO_DRIVE)
        OR A
        LD A,B
        JR NZ,Z_FIRSTSLICE
        ADD A,80
Z_FIRSTSLICE:
        LD (ZP_TRACK),A
