; Poll the IMSAI SIO-2 transmitter; input returns all eight bits.
IM_CONST:
        IN A,(IM_SSTAT)
        AND 2
        RET
IM_CONIN:
        CALL IM_CONST
        JR Z,IM_CONIN
        IN A,(IM_SDATA)
        RET
IM_CONOUT:
        LD A,C
; Private display transport: preserves renderer registers and flags.
IM_TXA:
        PUSH AF
IM_TXWAIT:
        IN A,(IM_SSTAT)
        AND 1
        JR Z,IM_TXWAIT
        POP AF
        OUT (IM_SDATA),A
        RET
IM_STRING:
        LD A,(HL)
        INC HL
        OR A
        RET Z
        LD C,A
        CALL IM_CONOUT
        JR IM_STRING
