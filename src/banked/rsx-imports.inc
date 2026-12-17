; A=page to omit for a proposed removal, zero for a live registry check.
; A new leaf can only depend on earlier admissions. Replacement requires
; an identical carrier, so it can neither create a cycle nor lose an export.
GRAPH:  LD (EXCLUDE),A
        CALL SCAN
        RET Z
GNEXT:  LD A,(IX+0)
        OR A
        JR Z,GSKIP
        LD H,A
        LD A,(EXCLUDE)
        CP H
        JR Z,GSKIP
        LD L,0
        PUSH IX
        PUSH BC
        CALL IMPORTS
        POP BC
        POP IX
        RET NZ
GSKIP:  CALL ADVANCE
        DJNZ GNEXT
        XOR A
        RET

; HL=carrier start. Resolve every import by ID. Each distinct provider
; contributes one bit, with bit 7 reserved for the fixed NDR service.
IMPORTS:
        LD DE,50
        ADD HL,DE
        LD A,(HL)
        OR A
        RET Z
        CP 6
        JP NC,ERROR
        LD B,A
        LD DE,26
        ADD HL,DE
        XOR A
        LD (SEEN),A
INEXT:  PUSH BC
        PUSH HL
        CALL REQUIRE
        LD A,C
        POP HL
        POP BC
        RET NZ
        LD DE,SEEN
        LD C,A
        LD A,(DE)
        AND C
        RET NZ
        LD A,(DE)
        OR C
        LD (DE),A
        LD DE,8
        ADD HL,DE
        DJNZ INEXT
        XOR A
        RET

; Return Z and a unique provider bit in C on success. Only declarative
; binding is granted. A leaf still cannot issue nested calls.
REQUIRE:
        EX DE,HL
        LD C,128
        LD HL,NDRDESC
        CALL FIT
        RET Z
        CALL SCAN
        JP Z,ERROR
        LD C,1
RNEXT:  LD A,(IX+0)
        OR A
        JR Z,RSKIP
        LD H,A
        LD A,(EXCLUDE)
        CP H
        JR Z,RSKIP
        LD L,66
        PUSH BC
        CALL FIT
        POP BC
        RET Z
RSKIP:  SLA C
        CALL ADVANCE
        DJNZ RNEXT
        JP ERROR
FIT:    PUSH DE
        CALL VERSION
        POP DE
        RET
VERSION:
        LD B,5
        CALL MATCH
        RET NZ
        LD A,(DE)
        CP (HL)
        JR C,CAPS
        RET NZ
CAPS:   INC DE
        INC HL
        INC HL
        INC HL
        LD B,2
MASK:   LD A,(DE)
        OR (HL)
        CP (HL)
        RET NZ
        INC DE
        INC HL
        DJNZ MASK
        RET
NDRDESC: DB 'NDR ',NDRABI,0,0,0,0,0
EXCLUDE: DB 0
SEEN:   DB 0
ENTRYOFF: DB 0
