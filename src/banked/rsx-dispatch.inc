; Bank 0. S0 remains NDR. Each new binding consumes one of S1..S7
; until cold boot. Old entry addresses never acquire another meaning.
EXTCALL:
        SUB 128
        CALL XADDR
        CP (HL)
        JP NZ,REFUSE
        LD B,A
        LD A,4
        JP ROUTEX
XADDR:  LD HL,XGRANT-1
        LD C,A
        LD B,0
        ADD HL,BC
        RET

; Raw boot configuration contains either zeros or a cold-only carrier.
XCOLD:  CALL REVOKE
        LD A,(0117FH)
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

; Function F0h. B=9/10 stream a complete package in one request.
; Older single-record calls retain their original length and subcodes.
CHANGE: LD A,B
        CP 14
        JP NC,REFUSE
        CP 11
        JP NC,MONSWITCH
        CP 9
        JP NC,06D98H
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
XDO:    LD HL,XSELECT
        LD B,(HL)
        PUSH AF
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

REVOKE: LD HL,XSELECT
        LD B,8
XZERO:  LD (HL),0
        INC HL
        DJNZ XZERO
        RET

; Bank 2 has already checked each page and produced the resolver chain.
; Publish the new head only after copying the complete directory.
RELINK: CALL REVOKE
        LD A,5
        CALL ROUTEX
        LD HL,WINDOW
        LD DE,PROJECTION+18
        LD BC,126
        LDIR
        LD HL,(WINDOW+126)
        LD (PROJECTION),HL
        XOR A
        RET

ROUTEX: LD (KIND),A
        CALL LEAF
        CP 254
        JP Z,RECOVER
        OR A
        RET
