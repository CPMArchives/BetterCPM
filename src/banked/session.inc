        ORG 04E80H
SESSION:
        LD A,B
        SUB 056H
        CP 2
        JP NC,05F40H
        LD B,A
        LD A,D
        OR A
        JR Z,SBAD
        PUSH DE
        LD HL,PD2-256
        LD A,B
        OR A
        JR Z,SFIRST
        LD HL,PD2-128
SFIRST: LD DE,WINDOW
        LD BC,128
        LDIR
        POP HL
        LD C,128
        CALL PUT
        JP PRINTRET
SBAD:   LD A,255
        JP PRINTRET
        ORG 04EC0H
PSTYLE:
        IF HASANSI EQ 1
        PUSH AF
        LD HL,(MP_MON)
        LD DE,D_ENTRY
        OR A
        SBC HL,DE
        JR NZ,PLAIN
        XOR A
        CALL D_TCAP
        JR NZ,PLAIN
        LD DE,6
        ADD HL,DE
        BIT 3,(HL)
        JR Z,PLAIN
        POP AF
        JP D_TCAP
PLAIN:  POP AF
        ENDIF
        RET
