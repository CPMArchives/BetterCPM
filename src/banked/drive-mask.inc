; C is a validated zero-based drive. Advance to the second vector byte
; for I through P. Rotating an extra eight times leaves the same mask.
; Preserve BC and fit the original 15-byte UA_MASK/UB_LOMASK span.
UA_MASK:
        BIT 3,C
        JR Z,UB_BTLOW
        INC HL
UB_BTLOW:
        PUSH BC
        LD B,C
        INC B
        LD A,080H
UB_LOMLP:
        RLCA
        DJNZ UB_LOMLP
        POP BC
        RET
