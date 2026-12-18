; Export the original unmarked 128-byte ENV page in WINDOW. Walk whole
; records from the start of LIVE, even when the page starts inside a value.
; B is the offset of the next length byte relative to this page, modulo
; 256. Offsets >=128 belong to the other page. Never edit live records.
AL_VIEW:
        LD HL,PD2-253
        LD A,L
        SUB E
        LD B,A
        DEC HL
        LD A,(PD2-256)
        LD C,A
AL_RECORD:
        LD A,C
        CP 3
        RET C
        LD D,(HL)
        INC HL
        LD A,(HL)
        AND 127
        ADD A,D
        RET C
        ADD A,2
        RET C
        LD E,A
        LD A,C
        SUB E
        RET C
        LD C,A
        LD A,B
        CP 128
        JR NC,AL_STEP
        PUSH HL
        LD HL,WINDOW
        LD D,0
        PUSH DE
        LD E,A
        ADD HL,DE
        RES 7,(HL)
        POP DE
        POP HL
AL_STEP:
        ADD A,E
        LD B,A
        LD D,0
        DEC HL
        ADD HL,DE
        JR AL_RECORD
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
SFIRST: PUSH HL
        LD DE,WINDOW
        LD BC,128
        LDIR
        POP DE
        CALL AL_VIEW
        POP HL
        LD BC,128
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
