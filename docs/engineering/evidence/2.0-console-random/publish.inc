; UB_OPENCORE returned HL at the matching directory entry. Close of an
; earlier logical extent in the same EXM group must publish its block
; map without replacing the last extent's EX/RC. Preserve the caller FCB.
PUBSPAN:
        LD DE,12
        ADD HL,DE
        LD A,(IX+12)
        CP (HL)
        JR NC,PUBKEEP
        LD BC,01010H
PUBKEEP:
        LD E,C
        RET
