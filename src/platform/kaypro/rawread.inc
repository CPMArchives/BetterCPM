; Read one reserved absolute record DE=0..159 to HL, advancing destination.
; Read through the physical staging buffer before touching the destination.
KP_RECORD:
        LD A,D
        OR A
        JP NZ,KP_IOBAD
        LD A,E
        CP 160
        JP NC,KP_IOBAD
        PUSH HL
        AND 3
        LD (KP_RQ),A
        LD A,E
        LD D,0
KP_RDIV:
        CP KP_SPT
        JR C,KP_RDIVD
        SUB KP_SPT
        INC D
        JR KP_RDIV
KP_RDIVD:
        LD B,0
        CP 40
        JR C,KP_RSIDE
        SUB 40
        INC B
KP_RSIDE:
        LD E,A
        LD A,B
        LD (KP_SIDE),A
        SRL E
        SRL E
        LD HL,KP_BUF
        XOR A
        CALL KP_READ
        POP DE
        RET NZ
        LD A,(KP_RQ)
        CALL KP_QADR
        LD BC,128
        LDIR
        EX DE,HL
        XOR A
        RET
KP_QADR:
        LD HL,KP_BUF
        OR A
        RET Z
        LD BC,128
KP_QADD:
        ADD HL,BC
        DEC A
        JR NZ,KP_QADD
        RET
KP_RQ: DB 0
