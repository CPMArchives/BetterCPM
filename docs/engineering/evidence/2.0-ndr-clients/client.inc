; Client-side Function 182 negotiation. Retry exactly once and only
; for ABI_MAJOR_UNAVAILABLE. Restore Z from status after the comparison.
CN_LOOK:
        LD A,2
        CALL CN_TRY
        CP 2
        JR NZ,CN_RETURN
        DEC A
CN_TRY:
        LD (CN_REQUEST+8),A
        LD DE,CN_REQUEST
        LD C,182
        CALL BDOS
        OR A
        JR Z,CN_SAVE
        LD HL,CN_MISS
CN_SAVE:
        LD (CN_CALL+1),HL
        RET
CN_CALL:
        JP CN_MISS
CN_MISS:
        LD A,255
CN_RETURN:
        OR A
        RET
