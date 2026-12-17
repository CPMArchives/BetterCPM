; Bank 0. S0 remains NDR. Each new binding consumes one of S1..S7
; until cold boot. Old entry addresses never acquire another meaning.
EXTCALL:
        LD HL,XGRANT
        CP (HL)
        JP NZ,REFUSE
        LD A,4
        CALL ROUTEX
        RET

; Raw boot configuration contains either zeros or a cold-only carrier.
XCOLD:  LD A,(0117FH)
        OR A
        RET NZ
        XOR A
        OUT (10),A
        LD DE,RSXPOS
        LD HL,WINDOW
        LD B,1
        CALL READ
        JP NZ,XBAD
        LD HL,WINDOW
        LD B,128
XEMPTY: OR (HL)
        INC HL
        DJNZ XEMPTY
        RET Z
        LD A,6
        CALL ROUTEX
        OR A
        JR Z,RELINK
XBAD:   LD HL,XWARN
XPRINT: LD A,(HL)
        OR A
        RET Z
        OUT (1),A
        INC HL
        JR XPRINT
XWARN:  DB 'RSX rejected',13,10,0

; Function F0h. Only the two file operations and the deferred copy
; may fetch a buffer. Never accept an arbitrary bank address.
CHANGE: LD A,B
        CP 9
        JP NC,REFUSE
        ADD A,7
        CP 7
        JR Z,XCOPY
        CP 9
        JR Z,XCOPY
        CP 14
        JR NZ,XDO
XCOPY:  PUSH AF
        EX DE,HL
        LD A,H
        OR A
        JP Z,XINVALID
        LD C,128
        CALL GET
        OR A
        JR NZ,XINVALID
        POP AF
XDO:    PUSH AF
        CALL ROUTEX
        OR A
        JR NZ,XINVALID
        POP AF
        CP 10
        JR C,RELINK
        XOR A
        RET
XINVALID:
        POP BC
        JP REFUSE

RELINK: XOR A
        LD (XGRANT),A
        LD (XVECTOR),A
        INC A
        LD (PROJECTION+4),A
        LD A,5
        CALL ROUTEX
        LD A,(WINDOW+6)
        OR A
        RET Z
        ADD A,128
        LD (XVECTOR),A
        LD HL,WINDOW
        LD DE,XDESC
        LD BC,6
        LDIR
        LD A,(WINDOW+6)
        LD B,A
        LD HL,S0
        LD DE,7
XADD:   ADD HL,DE
        DJNZ XADD
        LD DE,PROJECTION
        OR A
        SBC HL,DE
        LD (XDESC+6),HL
        LD A,2
        LD (PROJECTION+4),A
        XOR A
        RET

ROUTEX: LD (KIND),A
        CALL LEAF
        CP 254
        JP Z,RECOVER
        OR A
        RET
