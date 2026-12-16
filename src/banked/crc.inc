; HL running CRC, DE source, BC nonzero length. Returns DE just past the block.
CRC16:  LD A,(DE)
        INC DE
        XOR H
        LD H,A
        LD A,8
CBIT:   ADD HL,HL
        JR NC,CNEXT
        PUSH AF
        LD A,H
        XOR 10H
        LD H,A
        LD A,L
        XOR 21H
        LD L,A
        POP AF
CNEXT:  DEC A
        JR NZ,CBIT
        DEC BC
        LD A,B
        OR C
        JR NZ,CRC16
        RET
